"""
图书借阅、归还与借阅记录查询服务模块
实现任务书「3. 借阅管理模块」与「(6) 事务处理」全部要求：
- 借阅资格全面校验：读者状态、是否存在逾期未还、当前借阅量是否达上限（8本）、目标图书库存>0
- 最长借阅期限 60 天，自动计算应还日期
- 借阅与归还均在显式数据库事务中配合行级排他锁（FOR UPDATE）原子完成：
  借阅记录写入/更新 + 图书库存扣减/恢复 + inventory_logs 审计日志
- 归还自动判断是否逾期并精确计算逾期天数；无待归还记录时提示“该读者无待归还图书”
"""
from __future__ import annotations

import datetime as dt
from typing import Any

from fastapi import HTTPException

from app.cache import read_cache
from app.config import settings
from app.db import db


def _compute_live_overdue(due_date_str: str, return_date_str: str | None, stored_overdue: int) -> tuple[str, int]:
    today = dt.date.today()
    due_date = dt.date.fromisoformat(str(due_date_str)[:10])
    if return_date_str:
        ret_date = dt.date.fromisoformat(str(return_date_str)[:10])
        overdue_days = max(0, (ret_date - due_date).days)
        return "RETURNED", max(overdue_days, int(stored_overdue))
    overdue_days = max(0, (today - due_date).days)
    if overdue_days > 0:
        return "OVERDUE", overdue_days
    return "UNRETURNED", 0


def lookup_reader_by_card(card_no: str) -> dict[str, Any]:
    """根据借书证号查询读者基本信息、借阅资格及全部未归还图书。"""
    clean_card = card_no.strip()

    def _load() -> dict[str, Any]:
        reader = db.fetch_one(
            """
            SELECT u.user_id, u.username, u.real_name, u.gender, u.phone, u.email,
                   u.card_no, u.department, u.max_borrow_count, u.status, r.role_code
            FROM users u
            INNER JOIN roles r ON u.role_id = r.role_id
            WHERE u.card_no = %s
            """,
            (clean_card,),
        )
        if not reader or reader["role_code"] != "READER":
            raise HTTPException(status_code=404, detail=f"未找到借书证号为 {card_no} 的读者")

        unreturned_rows = db.fetch_all(
            """
            SELECT br.record_id, br.book_id, b.book_code, b.title, b.isbn, b.author,
                   br.borrow_date, br.due_date, br.return_date, br.status, br.overdue_days, br.remark
            FROM borrow_records br
            INNER JOIN books b ON br.book_id = b.book_id
            WHERE br.user_id = %s AND br.return_date IS NULL
            ORDER BY br.due_date ASC
            """,
            (reader["user_id"],),
        )

        overdue_count = 0
        for row in unreturned_rows:
            live_status, live_overdue = _compute_live_overdue(row["due_date"], row["return_date"], row["overdue_days"])
            row["status"] = live_status
            row["overdue_days"] = live_overdue
            if live_status == "OVERDUE":
                overdue_count += 1

        active_count = len(unreturned_rows)
        max_limit = int(reader["max_borrow_count"])
        reasons: list[str] = []
        if reader["status"] != "ACTIVE":
            reasons.append("该读者账号已被禁用")
        if overdue_count > 0:
            reasons.append(f"存在 {overdue_count} 本逾期未还图书，请先归还后再借")
        if active_count >= max_limit:
            reasons.append(f"当前在借数量已达上限（{active_count}/{max_limit} 本）")

        return {
            "reader": reader,
            "active_borrow_count": active_count,
            "max_borrow_count": max_limit,
            "remaining_quota": max(0, max_limit - active_count),
            "overdue_count": overdue_count,
            "eligible": len(reasons) == 0,
            "ineligible_reasons": reasons,
            "unreturned_books": unreturned_rows,
            "return_hint": "" if active_count > 0 else "该读者无待归还图书",
        }

    return read_cache.get_or_load("reader_lookup", clean_card, _load)


def create_borrow(card_no: str, book_id: int, operator_id: int, remark: str = "") -> dict[str, Any]:
    """
    办理图书借阅（原子事务：等效替代传统数据库存储过程 + 触发器）。
    任意校验失败或数据库异常均自动回滚，保证借阅记录与库存强一致。
    """
    today = dt.date.today()
    due_date = today + dt.timedelta(days=settings.max_borrow_days)

    with db.transaction() as tx:
        reader = tx.fetch_one(
            """
            SELECT u.user_id, u.real_name, u.card_no, u.max_borrow_count, u.status, r.role_code
            FROM users u
            INNER JOIN roles r ON u.role_id = r.role_id
            WHERE u.card_no = %s
            """,
            (card_no.strip(),),
        )
        if not reader or reader["role_code"] != "READER":
            raise HTTPException(status_code=404, detail=f"借书证号 {card_no} 不存在")
        if reader["status"] != "ACTIVE":
            raise HTTPException(status_code=400, detail="该读者账号已被禁用，禁止借阅")

        # 1~3. 单条聚合 SQL 一次性校验逾期未还、在借上限与重复借阅（减少 2 次网络往返）
        elig = tx.fetch_one(
            """
            SELECT
                COUNT(*) AS active_cnt,
                COALESCE(SUM(CASE WHEN status = 'OVERDUE' OR due_date < %s THEN 1 ELSE 0 END), 0) AS overdue_cnt,
                COALESCE(SUM(CASE WHEN book_id = %s THEN 1 ELSE 0 END), 0) AS dup_cnt
            FROM borrow_records
            WHERE user_id = %s AND return_date IS NULL
            """,
            (today.isoformat(), book_id, reader["user_id"]),
        ) or {}
        overdue_cnt = int(elig.get("overdue_cnt") or 0)
        active_cnt = int(elig.get("active_cnt") or 0)
        dup_cnt = int(elig.get("dup_cnt") or 0)

        if overdue_cnt > 0:
            raise HTTPException(
                status_code=400,
                detail=f"借阅被拒绝：读者 {reader['real_name']} 存在 {overdue_cnt} 本逾期未还图书，请先归还",
            )
        max_limit = int(reader["max_borrow_count"])
        if active_cnt >= max_limit:
            raise HTTPException(
                status_code=400,
                detail=f"借阅被拒绝：读者当前已借阅 {active_cnt} 本，达到最大上限 {max_limit} 本",
            )
        if dup_cnt > 0:
            raise HTTPException(status_code=400, detail="该读者已借阅此图书且尚未归还，请勿重复借阅")

        # 4. 悲观行锁锁定目标图书记录，防止高并发超借
        book = tx.fetch_one(
            "SELECT book_id, book_code, title, total_stock, available_stock FROM books WHERE book_id = %s FOR UPDATE",
            (book_id,),
        )
        if not book:
            raise HTTPException(status_code=404, detail="目标图书不存在")
        before_stock = int(book["available_stock"])
        if before_stock <= 0:
            raise HTTPException(status_code=400, detail=f"借阅被拒绝：图书《{book['title']}》当前可借库存为 0")

        # 5. 生成借阅记录
        record_id = tx.insert_and_get_id(
            """
            INSERT INTO borrow_records (user_id, book_id, operator_id, borrow_date, due_date, return_date, status, overdue_days, remark)
            VALUES (%s, %s, %s, %s, %s, NULL, 'UNRETURNED', 0, %s)
            """,
            (
                reader["user_id"],
                book_id,
                operator_id,
                today.isoformat(),
                due_date.isoformat(),
                remark.strip(),
            ),
        )

        # 6. 原子扣减可借库存
        affected = tx.execute(
            "UPDATE books SET available_stock = available_stock - 1 WHERE book_id = %s AND available_stock > 0",
            (book_id,),
        )
        if affected != 1:
            raise HTTPException(status_code=409, detail="库存扣减冲突，事务已自动回滚，请重试")

        # 7. 同步写入库存审计日志
        tx.execute(
            """
            INSERT INTO inventory_logs (book_id, change_type, change_delta, before_stock, after_stock, ref_record_id, operator_id, note)
            VALUES (%s, 'BORROW', -1, %s, %s, %s, %s, %s)
            """,
            (
                book_id,
                before_stock,
                before_stock - 1,
                record_id,
                operator_id,
                f"借书办理：读者 {reader['real_name']}({reader['card_no']}) 借阅《{book['title']}》",
            ),
        )

    return {
        "record_id": record_id,
        "reader_name": reader["real_name"],
        "card_no": reader["card_no"],
        "book_code": book["book_code"],
        "book_title": book["title"],
        "borrow_date": today.isoformat(),
        "due_date": due_date.isoformat(),
        "available_stock_after": before_stock - 1,
        "message": f"借阅办理成功！应还日期：{due_date.isoformat()}",
    }


def return_book(record_id: int, operator_id: int, return_date_override: dt.date | None = None) -> dict[str, Any]:
    """
    办理图书归还（原子事务）：
    登记实际归还日期 -> 自动计算是否逾期及逾期天数 -> 恢复图书库存 -> 写入库存变更日志。
    """
    actual_return = return_date_override or dt.date.today()

    with db.transaction() as tx:
        record = tx.fetch_one(
            """
            SELECT br.*, u.real_name, u.card_no, b.book_code, b.title
            FROM borrow_records br
            INNER JOIN users u ON br.user_id = u.user_id
            INNER JOIN books b ON br.book_id = b.book_id
            WHERE br.record_id = %s
            """,
            (record_id,),
        )
        if not record:
            raise HTTPException(status_code=404, detail="借阅记录不存在")
        if record["return_date"] is not None:
            raise HTTPException(status_code=400, detail="该条借阅记录已归还，请勿重复操作")

        due_date = dt.date.fromisoformat(str(record["due_date"])[:10])
        overdue_days = max(0, (actual_return - due_date).days)

        # 行锁锁定图书记录并恢复库存
        book = tx.fetch_one(
            "SELECT book_id, total_stock, available_stock FROM books WHERE book_id = %s FOR UPDATE",
            (record["book_id"],),
        )
        if not book:
            raise HTTPException(status_code=404, detail="关联图书不存在")
        before_stock = int(book["available_stock"])
        after_stock = min(int(book["total_stock"]), before_stock + 1)

        tx.execute(
            """
            UPDATE borrow_records
            SET return_date = %s,
                status = 'RETURNED',
                overdue_days = %s
            WHERE record_id = %s
            """,
            (actual_return.isoformat(), overdue_days, record_id),
        )

        tx.execute(
            "UPDATE books SET available_stock = %s WHERE book_id = %s",
            (after_stock, record["book_id"]),
        )

        tx.execute(
            """
            INSERT INTO inventory_logs (book_id, change_type, change_delta, before_stock, after_stock, ref_record_id, operator_id, note)
            VALUES (%s, 'RETURN', 1, %s, %s, %s, %s, %s)
            """,
            (
                record["book_id"],
                before_stock,
                after_stock,
                record_id,
                operator_id,
                f"还书办理：读者 {record['real_name']}({record['card_no']}) 归还《{record['title']}》"
                + (f"（逾期 {overdue_days} 天）" if overdue_days > 0 else "（按期归还）"),
            ),
        )

        # 将关联的未读逾期提醒标记为已读
        tx.execute("UPDATE overdue_reminders SET is_read = 1 WHERE record_id = %s", (record_id,))

    return {
        "record_id": record_id,
        "reader_name": record["real_name"],
        "card_no": record["card_no"],
        "book_title": record["title"],
        "due_date": str(record["due_date"])[:10],
        "return_date": actual_return.isoformat(),
        "is_overdue": overdue_days > 0,
        "overdue_days": overdue_days,
        "available_stock_after": after_stock,
        "message": f"归还成功！本次逾期 {overdue_days} 天，图书库存已自动恢复"
        if overdue_days > 0
        else "归还成功（按期归还），图书库存已自动恢复",
    }


def query_borrow_records(
    current_user: dict[str, Any],
    card_no: str | None = None,
    reader_name: str | None = None,
    book_code: str | None = None,
    book_title: str | None = None,
    status_filter: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    page: int = 1,
    page_size: int = 15,
) -> dict[str, Any]:
    """查询借阅记录：读者仅可查本人，管理员可按多条件组合检索全部记录。"""
    today_iso = dt.date.today().isoformat()
    conditions = ["1 = 1"]
    params: list[Any] = []

    if current_user["role_code"] == "READER":
        conditions.append("br.user_id = %s")
        params.append(current_user["user_id"])
    else:
        if card_no and card_no.strip():
            conditions.append("u.card_no LIKE %s")
            params.append(f"%{card_no.strip()}%")
        if reader_name and reader_name.strip():
            conditions.append("u.real_name LIKE %s")
            params.append(f"%{reader_name.strip()}%")

    if book_code and book_code.strip():
        conditions.append("b.book_code LIKE %s")
        params.append(f"%{book_code.strip()}%")
    if book_title and book_title.strip():
        conditions.append("b.title LIKE %s")
        params.append(f"%{book_title.strip()}%")
    if date_from and date_from.strip():
        conditions.append("br.borrow_date >= %s")
        params.append(date_from.strip())
    if date_to and date_to.strip():
        conditions.append("br.borrow_date <= %s")
        params.append(date_to.strip())

    if status_filter and status_filter.strip():
        sf = status_filter.strip().upper()
        if sf == "OVERDUE":
            conditions.append("br.return_date IS NULL AND (br.status = 'OVERDUE' OR br.due_date < %s)")
            params.append(today_iso)
        elif sf == "UNRETURNED":
            conditions.append("br.return_date IS NULL AND br.status != 'OVERDUE' AND br.due_date >= %s")
            params.append(today_iso)
        elif sf == "RETURNED":
            conditions.append("br.return_date IS NOT NULL")

    cache_key = (
        current_user["role_code"],
        current_user["user_id"] if current_user["role_code"] == "READER" else None,
        (card_no or "").strip(),
        (reader_name or "").strip(),
        (book_code or "").strip(),
        (book_title or "").strip(),
        (status_filter or "").strip().upper(),
        (date_from or "").strip(),
        (date_to or "").strip(),
        page,
        page_size,
        today_iso,
    )

    def _load() -> dict[str, Any]:
        where_clause = " AND ".join(conditions)
        offset = (max(1, page) - 1) * page_size

        rows = db.fetch_all(
            f"""
            SELECT br.record_id, br.user_id, u.card_no, u.real_name AS reader_name, u.phone AS reader_phone,
                   br.book_id, b.book_code, b.title AS book_title, b.isbn,
                   br.borrow_date, br.due_date, br.return_date, br.status, br.overdue_days, br.remark,
                   op.real_name AS operator_name,
                   COUNT(*) OVER() AS _total_count
            FROM borrow_records br
            INNER JOIN users u ON br.user_id = u.user_id
            INNER JOIN books b ON br.book_id = b.book_id
            LEFT JOIN users op ON br.operator_id = op.user_id
            WHERE {where_clause}
            ORDER BY br.record_id DESC
            LIMIT %s OFFSET %s
            """,
            [*params, page_size, offset],
        )
        if rows:
            total = int(rows[0].get("_total_count") or 0)
            for row in rows:
                row.pop("_total_count", None)
                live_status, live_overdue = _compute_live_overdue(row["due_date"], row["return_date"], row["overdue_days"])
                row["status"] = live_status
                row["overdue_days"] = live_overdue
        elif offset > 0:
            total_row = db.fetch_one(
                f"""
                SELECT COUNT(*) AS cnt
                FROM borrow_records br
                INNER JOIN users u ON br.user_id = u.user_id
                INNER JOIN books b ON br.book_id = b.book_id
                WHERE {where_clause}
                """,
                params,
            )
            total = int(total_row["cnt"]) if total_row else 0
        else:
            total = 0

        return {"total": total, "page": page, "page_size": page_size, "items": rows}

    return read_cache.get_or_load("borrows", cache_key, _load)


def list_reminders(current_user: dict[str, Any], only_unread: bool = False) -> list[dict[str, Any]]:
    cache_key = (
        current_user["role_code"],
        current_user["user_id"] if current_user["role_code"] == "READER" else None,
        bool(only_unread),
    )

    def _load() -> list[dict[str, Any]]:
        conditions = ["1 = 1"]
        params: list[Any] = []
        if current_user["role_code"] == "READER":
            conditions.append("r.user_id = %s")
            params.append(current_user["user_id"])
        if only_unread:
            conditions.append("r.is_read = 0")
        where_clause = " AND ".join(conditions)
        return db.fetch_all(
            f"""
            SELECT r.reminder_id, r.record_id, r.user_id, u.card_no, u.real_name AS reader_name,
                   b.book_code, b.title AS book_title, br.due_date,
                   r.reminder_type, r.message, r.is_read, r.created_at
            FROM overdue_reminders r
            INNER JOIN users u ON r.user_id = u.user_id
            INNER JOIN borrow_records br ON r.record_id = br.record_id
            INNER JOIN books b ON br.book_id = b.book_id
            WHERE {where_clause}
            ORDER BY r.is_read ASC, r.reminder_id DESC
            LIMIT 50
            """,
            params,
        )

    return read_cache.get_or_load("reminders", cache_key, _load)


def mark_reminder_read(current_user: dict[str, Any], reminder_id: int) -> dict[str, Any]:
    row = db.fetch_one("SELECT user_id FROM overdue_reminders WHERE reminder_id = %s", (reminder_id,))
    if not row:
        raise HTTPException(status_code=404, detail="提醒记录不存在")
    if current_user["role_code"] == "READER" and row["user_id"] != current_user["user_id"]:
        raise HTTPException(status_code=403, detail="无权操作他人提醒")
    db.execute("UPDATE overdue_reminders SET is_read = 1 WHERE reminder_id = %s", (reminder_id,))
    return {"message": "已标记为已读"}
