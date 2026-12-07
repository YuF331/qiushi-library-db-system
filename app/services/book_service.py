"""
图书管理与库存联动服务模块
实现任务书「2. 图书管理模块」全部要求：
- 图书 CRUD（含书号、书名、ISBN、作者、出版社、出版日期、分类、价格、库存等全部字段）
- 单条件与组合条件查询（书名、作者、出版社支持模糊查询）
- 删除前强制校验是否存在未归还记录，存在则禁止删除并提示
- 入库与库存变更采用显式事务，并同步写入 inventory_logs 审计流水（替代 TiDB 触发器）
"""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from app.cache import read_cache
from app.db import db


def list_categories() -> list[dict[str, Any]]:
    return read_cache.get_or_load(
        "categories",
        "all",
        lambda: db.fetch_all(
            """
            SELECT c.category_id, c.category_code, c.category_name, c.description,
                   COUNT(b.book_id) AS book_count
            FROM book_categories c
            LEFT JOIN books b ON b.category_id = c.category_id
            GROUP BY c.category_id, c.category_code, c.category_name, c.description
            ORDER BY c.category_code ASC
            """
        ),
        ttl=60.0,
    )


def create_category(category_code: str, category_name: str, description: str = "") -> dict[str, Any]:
    code = category_code.strip()
    name = category_name.strip()
    if db.fetch_one(
        "SELECT category_id FROM book_categories WHERE category_code = %s OR category_name = %s",
        (code, name),
    ):
        raise HTTPException(status_code=409, detail="分类编号或分类名称已存在")
    cat_id = db.insert_and_get_id(
        "INSERT INTO book_categories (category_code, category_name, description) VALUES (%s, %s, %s)",
        (code, name, description.strip()),
    )
    return db.fetch_one("SELECT * FROM book_categories WHERE category_id = %s", (cat_id,)) or {}


def get_book_by_id(book_id: int) -> dict[str, Any]:
    book = db.fetch_one(
        """
        SELECT b.*, c.category_code, c.category_name,
               (SELECT COUNT(*) FROM borrow_records br WHERE br.book_id = b.book_id AND br.return_date IS NULL) AS unreturned_count
        FROM books b
        INNER JOIN book_categories c ON b.category_id = c.category_id
        WHERE b.book_id = %s
        """,
        (book_id,),
    )
    if not book:
        raise HTTPException(status_code=404, detail="图书不存在")
    return book


def search_books(
    book_code: str | None = None,
    title: str | None = None,
    isbn: str | None = None,
    author: str | None = None,
    publisher: str | None = None,
    category_id: int | None = None,
    only_available: bool = False,
    page: int = 1,
    page_size: int = 12,
) -> dict[str, Any]:
    """支持单条件/组合条件查询，书名、作者、出版社支持模糊匹配。"""
    conditions = ["1 = 1"]
    params: list[Any] = []

    if book_code and book_code.strip():
        conditions.append("b.book_code LIKE %s")
        params.append(f"%{book_code.strip()}%")
    if title and title.strip():
        conditions.append("b.title LIKE %s")
        params.append(f"%{title.strip()}%")
    if isbn and isbn.strip():
        conditions.append("b.isbn LIKE %s")
        params.append(f"%{isbn.strip()}%")
    if author and author.strip():
        conditions.append("b.author LIKE %s")
        params.append(f"%{author.strip()}%")
    if publisher and publisher.strip():
        conditions.append("b.publisher LIKE %s")
        params.append(f"%{publisher.strip()}%")
    if category_id is not None:
        conditions.append("b.category_id = %s")
        params.append(category_id)
    if only_available:
        conditions.append("b.available_stock > 0")

    cache_key = (
        (book_code or "").strip(),
        (title or "").strip(),
        (isbn or "").strip(),
        (author or "").strip(),
        (publisher or "").strip(),
        category_id,
        bool(only_available),
        page,
        page_size,
    )

    def _load() -> dict[str, Any]:
        where_clause = " AND ".join(conditions)
        offset = (max(1, page) - 1) * page_size

        # 单条 SQL 使用窗口函数 COUNT(*) OVER() 同步获取总条数，减少 1 次跨国网络往返
        items = db.fetch_all(
            f"""
            SELECT b.book_id, b.book_code, b.title, b.isbn, b.author, b.publisher,
                   b.publish_date, b.category_id, c.category_code, c.category_name,
                   b.price, b.total_stock, b.available_stock, b.location, b.description,
                   (b.total_stock - b.available_stock) AS unreturned_count,
                   COUNT(*) OVER() AS _total_count
            FROM books b
            INNER JOIN book_categories c ON b.category_id = c.category_id
            WHERE {where_clause}
            ORDER BY b.book_id DESC
            LIMIT %s OFFSET %s
            """,
            [*params, page_size, offset],
        )
        if items:
            total = int(items[0].get("_total_count") or 0)
            for it in items:
                it.pop("_total_count", None)
        elif offset > 0:
            total_row = db.fetch_one(f"SELECT COUNT(*) AS cnt FROM books b WHERE {where_clause}", params)
            total = int(total_row["cnt"]) if total_row else 0
        else:
            total = 0
        return {"total": total, "page": page, "page_size": page_size, "items": items}

    return read_cache.get_or_load("books", cache_key, _load)


def create_book(payload: dict[str, Any], operator_id: int) -> dict[str, Any]:
    """新增图书并写入初始入库库存日志（原子事务）。"""
    book_code = payload["book_code"].strip()
    isbn = payload["isbn"].strip()
    total_stock = int(payload["total_stock"])
    if total_stock < 0:
        raise HTTPException(status_code=400, detail="入库数量不能为负数")
    if float(payload["price"]) < 0:
        raise HTTPException(status_code=400, detail="图书价格不能为负数")

    with db.transaction() as tx:
        if tx.fetch_one("SELECT book_id FROM books WHERE book_code = %s", (book_code,)):
            raise HTTPException(status_code=409, detail=f"书号 {book_code} 已存在")
        if tx.fetch_one("SELECT book_id FROM books WHERE isbn = %s", (isbn,)):
            raise HTTPException(status_code=409, detail=f"ISBN {isbn} 已存在")
        if not tx.fetch_one("SELECT category_id FROM book_categories WHERE category_id = %s", (payload["category_id"],)):
            raise HTTPException(status_code=400, detail="指定的图书分类不存在")

        book_id = tx.insert_and_get_id(
            """
            INSERT INTO books (book_code, title, isbn, author, publisher, publish_date,
                               category_id, price, total_stock, available_stock, location, description)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                book_code,
                payload["title"].strip(),
                isbn,
                payload["author"].strip(),
                payload["publisher"].strip(),
                payload["publish_date"],
                int(payload["category_id"]),
                round(float(payload["price"]), 2),
                total_stock,
                total_stock,
                (payload.get("location") or "").strip(),
                (payload.get("description") or "").strip(),
            ),
        )
        tx.execute(
            """
            INSERT INTO inventory_logs (book_id, change_type, change_delta, before_stock, after_stock, operator_id, note)
            VALUES (%s, 'STOCK_IN', %s, 0, %s, %s, %s)
            """,
            (book_id, total_stock, total_stock, operator_id, f"新书入库：《{payload['title'].strip()}》"),
        )
    return get_book_by_id(book_id)


def update_book(book_id: int, payload: dict[str, Any], operator_id: int) -> dict[str, Any]:
    """修改图书信息，如调整馆藏总册数则保持与在借册数一致并记录库存变更日志。"""
    with db.transaction() as tx:
        existing = tx.fetch_one("SELECT * FROM books WHERE book_id = %s FOR UPDATE", (book_id,))
        if not existing:
            raise HTTPException(status_code=404, detail="图书不存在")

        book_code = payload["book_code"].strip()
        isbn = payload["isbn"].strip()
        if book_code != existing["book_code"] and tx.fetch_one(
            "SELECT book_id FROM books WHERE book_code = %s AND book_id != %s", (book_code, book_id)
        ):
            raise HTTPException(status_code=409, detail=f"书号 {book_code} 已被其他图书使用")
        if isbn != existing["isbn"] and tx.fetch_one(
            "SELECT book_id FROM books WHERE isbn = %s AND book_id != %s", (isbn, book_id)
        ):
            raise HTTPException(status_code=409, detail=f"ISBN {isbn} 已被其他图书使用")

        borrowed_count = int(existing["total_stock"]) - int(existing["available_stock"])
        new_total_stock = int(payload["total_stock"])
        if new_total_stock < borrowed_count:
            raise HTTPException(
                status_code=400,
                detail=f"馆藏总册数不能小于当前在借册数（当前在借 {borrowed_count} 本）",
            )
        new_available = new_total_stock - borrowed_count
        delta = new_available - int(existing["available_stock"])

        tx.execute(
            """
            UPDATE books
            SET book_code = %s, title = %s, isbn = %s, author = %s, publisher = %s,
                publish_date = %s, category_id = %s, price = %s,
                total_stock = %s, available_stock = %s, location = %s, description = %s
            WHERE book_id = %s
            """,
            (
                book_code,
                payload["title"].strip(),
                isbn,
                payload["author"].strip(),
                payload["publisher"].strip(),
                payload["publish_date"],
                int(payload["category_id"]),
                round(float(payload["price"]), 2),
                new_total_stock,
                new_available,
                (payload.get("location") or "").strip(),
                (payload.get("description") or "").strip(),
                book_id,
            ),
        )
        if delta != 0:
            tx.execute(
                """
                INSERT INTO inventory_logs (book_id, change_type, change_delta, before_stock, after_stock, operator_id, note)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    book_id,
                    "STOCK_IN" if delta > 0 else "ADJUST",
                    delta,
                    existing["available_stock"],
                    new_available,
                    operator_id,
                    f"图书信息维护调整馆藏总量（{existing['total_stock']} -> {new_total_stock}）",
                ),
            )
    return get_book_by_id(book_id)


def restock_book(book_id: int, quantity: int, operator_id: int, note: str = "") -> dict[str, Any]:
    """图书追加采购入库（显式事务 + 行锁 + 库存日志）。"""
    if quantity <= 0:
        raise HTTPException(status_code=400, detail="入库数量必须大于 0")
    with db.transaction() as tx:
        book = tx.fetch_one("SELECT * FROM books WHERE book_id = %s FOR UPDATE", (book_id,))
        if not book:
            raise HTTPException(status_code=404, detail="图书不存在")
        before_avail = int(book["available_stock"])
        after_avail = before_avail + quantity
        tx.execute(
            "UPDATE books SET total_stock = total_stock + %s, available_stock = available_stock + %s WHERE book_id = %s",
            (quantity, quantity, book_id),
        )
        tx.execute(
            """
            INSERT INTO inventory_logs (book_id, change_type, change_delta, before_stock, after_stock, operator_id, note)
            VALUES (%s, 'STOCK_IN', %s, %s, %s, %s, %s)
            """,
            (book_id, quantity, before_avail, after_avail, operator_id, note.strip() or f"追加采购入库 +{quantity} 册"),
        )
    return get_book_by_id(book_id)


def delete_book(book_id: int) -> dict[str, Any]:
    """
    删除图书：
    严格按任务书要求，删除前检查是否存在未归还记录；如存在，则禁止删除并给出明确提示。
    """
    with db.transaction() as tx:
        book = tx.fetch_one("SELECT book_id, title, book_code FROM books WHERE book_id = %s FOR UPDATE", (book_id,))
        if not book:
            raise HTTPException(status_code=404, detail="图书不存在")

        unreturned = tx.fetch_one(
            "SELECT COUNT(*) AS cnt FROM borrow_records WHERE book_id = %s AND return_date IS NULL",
            (book_id,),
        )
        if unreturned and int(unreturned["cnt"]) > 0:
            raise HTTPException(
                status_code=409,
                detail=f"禁止删除：图书《{book['title']}》当前存在 {unreturned['cnt']} 条未归还借阅记录！",
            )

        # 若仅有历史已归还记录，先清理关联历史记录再删除图书（或外键限制）
        history = tx.fetch_one("SELECT COUNT(*) AS cnt FROM borrow_records WHERE book_id = %s", (book_id,))
        if history and int(history["cnt"]) > 0:
            raise HTTPException(
                status_code=409,
                detail=f"图书《{book['title']}》存在 {history['cnt']} 条历史归还记录，为保证借阅账目完整禁止删除，可将库存调整为 0 下架",
            )

        tx.execute("DELETE FROM books WHERE book_id = %s", (book_id,))
    return {"message": f"图书《{book['title']}》（{book['book_code']}）已成功删除"}


def list_inventory_logs(book_id: int | None = None, limit: int = 30) -> list[dict[str, Any]]:
    def _load() -> list[dict[str, Any]]:
        if book_id is not None:
            return db.fetch_all(
                """
                SELECT l.*, b.book_code, b.title, u.real_name AS operator_name
                FROM inventory_logs l
                INNER JOIN books b ON l.book_id = b.book_id
                LEFT JOIN users u ON l.operator_id = u.user_id
                WHERE l.book_id = %s
                ORDER BY l.log_id DESC
                LIMIT %s
                """,
                (book_id, limit),
            )
        return db.fetch_all(
            """
            SELECT l.*, b.book_code, b.title, u.real_name AS operator_name
            FROM inventory_logs l
            INNER JOIN books b ON l.book_id = b.book_id
            LEFT JOIN users u ON l.operator_id = u.user_id
            ORDER BY l.log_id DESC
            LIMIT %s
            """,
            (limit,),
        )

    return read_cache.get_or_load("inventory_logs", (book_id, limit), _load)
