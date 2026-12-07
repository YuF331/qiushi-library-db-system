"""
用户管理与认证安全服务模块
实现任务书「1. 用户管理模块」全部要求：
- 角色权限：超级管理员 / 普通管理员 / 读者
- 密码安全：PBKDF2-SHA256 加盐加密存储；修改密码前必须校验原密码
- 登录防爆破：连续登录失败 5 次自动锁定账户 30 分钟
"""
from __future__ import annotations

import datetime as dt
from typing import Any

from fastapi import HTTPException, status

from app.cache import read_cache
from app.config import settings
from app.db import db
from app.security import create_access_token, hash_password, invalidate_user_cache, verify_password


def _parse_dt(value: Any) -> dt.datetime | None:
    if value is None:
        return None
    if isinstance(value, dt.datetime):
        return value
    text = str(value).strip().replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f"):
        try:
            return dt.datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def login_user(username: str, password: str) -> dict[str, Any]:
    """校验用户名与密码，包含连续失败 5 次锁定 30 分钟的安全防护机制。"""
    user = db.fetch_one(
        """
        SELECT u.user_id, u.username, u.password_hash, u.real_name, u.gender,
               u.phone, u.email, u.card_no, u.department, u.max_borrow_count,
               u.failed_login_attempts, u.locked_until, u.status,
               r.role_id, r.role_code, r.role_name
        FROM users u
        INNER JOIN roles r ON u.role_id = r.role_id
        WHERE u.username = %s
        """,
        (username.strip(),),
    )
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="账号或密码错误")

    if user["status"] != "ACTIVE":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="该账号已被管理员禁用")

    now = dt.datetime.now()
    locked_until = _parse_dt(user.get("locked_until"))
    if locked_until and locked_until > now:
        remain_minutes = max(1, int((locked_until - now).total_seconds() // 60) + 1)
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail=f"账户因连续登录失败已锁定，请于约 {remain_minutes} 分钟后重试（解锁时间：{locked_until.strftime('%H:%M:%S')}）",
        )

    if not verify_password(password, user["password_hash"]):
        new_attempts = int(user["failed_login_attempts"]) + 1
        if new_attempts >= settings.login_max_failures:
            lock_time = now + dt.timedelta(minutes=settings.login_lock_minutes)
            db.execute(
                """
                UPDATE users
                SET failed_login_attempts = %s, locked_until = %s
                WHERE user_id = %s
                """,
                (new_attempts, lock_time.strftime("%Y-%m-%d %H:%M:%S"), user["user_id"]),
            )
            raise HTTPException(
                status_code=status.HTTP_423_LOCKED,
                detail=f"连续登录失败已达 {settings.login_max_failures} 次，账户已自动锁定 {settings.login_lock_minutes} 分钟",
            )
        db.execute(
            "UPDATE users SET failed_login_attempts = %s WHERE user_id = %s",
            (new_attempts, user["user_id"]),
        )
        left = settings.login_max_failures - new_attempts
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"账号或密码错误，连续输错 {left} 次后账户将自动锁定 {settings.login_lock_minutes} 分钟",
        )

    # 登录成功：清零失败次数并解除过期的锁定标记
    if user["failed_login_attempts"] != 0 or user.get("locked_until") is not None:
        db.execute(
            "UPDATE users SET failed_login_attempts = 0, locked_until = NULL WHERE user_id = %s",
            (user["user_id"],),
        )

    token = create_access_token(
        {
            "user_id": user["user_id"],
            "username": user["username"],
            "role_code": user["role_code"],
        }
    )
    user.pop("password_hash", None)
    user["failed_login_attempts"] = 0
    user["locked_until"] = None
    return {"access_token": token, "token_type": "bearer", "user": user}


def change_own_password(user_id: int, old_password: str, new_password: str) -> dict[str, Any]:
    """修改本人密码：严格要求先校验原密码。"""
    if len(new_password) < 6:
        raise HTTPException(status_code=400, detail="新密码长度不得少于 6 位")
    if old_password == new_password:
        raise HTTPException(status_code=400, detail="新密码不能与原密码相同")

    row = db.fetch_one("SELECT password_hash FROM users WHERE user_id = %s", (user_id,))
    if not row:
        raise HTTPException(status_code=404, detail="用户不存在")
    if not verify_password(old_password, row["password_hash"]):
        raise HTTPException(status_code=400, detail="原密码验证失败，请重新输入")

    db.execute(
        "UPDATE users SET password_hash = %s WHERE user_id = %s",
        (hash_password(new_password), user_id),
    )
    invalidate_user_cache(user_id)
    return {"message": "密码修改成功"}


def update_own_profile(
    user_id: int,
    real_name: str,
    gender: str,
    phone: str | None,
    email: str | None,
    department: str | None,
) -> dict[str, Any]:
    """允许读者及管理员修改本人基本信息及联系方式。"""
    if gender not in {"男", "女", "保密"}:
        raise HTTPException(status_code=400, detail="性别仅支持：男、女、保密")
    db.execute(
        """
        UPDATE users
        SET real_name = %s, gender = %s, phone = %s, email = %s, department = %s
        WHERE user_id = %s
        """,
        (real_name.strip(), gender, (phone or "").strip() or None, (email or "").strip() or None, (department or "").strip(), user_id),
    )
    invalidate_user_cache(user_id)
    return get_user_by_id(user_id)


def list_roles() -> list[dict[str, Any]]:
    return db.fetch_all("SELECT role_id, role_code, role_name, description FROM roles ORDER BY role_id")


def get_user_by_id(user_id: int) -> dict[str, Any]:
    user = db.fetch_one(
        """
        SELECT u.user_id, u.username, u.real_name, u.gender, u.phone, u.email,
               u.card_no, u.department, u.max_borrow_count, u.failed_login_attempts,
               u.locked_until, u.status, u.created_at,
               r.role_id, r.role_code, r.role_name
        FROM users u
        INNER JOIN roles r ON u.role_id = r.role_id
        WHERE u.user_id = %s
        """,
        (user_id,),
    )
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    return user


def list_users(
    current_user: dict[str, Any],
    role_code: str | None = None,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 15,
) -> dict[str, Any]:
    """查询用户列表：普通管理员仅能查看读者，超级管理员可查看全部角色。"""
    conditions = ["1 = 1"]
    params: list[Any] = []

    if current_user["role_code"] == "ADMIN":
        conditions.append("r.role_code = 'READER'")
    elif role_code:
        conditions.append("r.role_code = %s")
        params.append(role_code)

    if keyword and keyword.strip():
        kw = f"%{keyword.strip()}%"
        conditions.append("(u.username LIKE %s OR u.real_name LIKE %s OR u.card_no LIKE %s OR u.phone LIKE %s)")
        params.extend([kw, kw, kw, kw])

    cache_key = (
        current_user["role_code"],
        role_code or "",
        (keyword or "").strip(),
        page,
        page_size,
    )

    def _load() -> dict[str, Any]:
        where_clause = " AND ".join(conditions)
        offset = (max(1, page) - 1) * page_size

        items = db.fetch_all(
            f"""
            SELECT u.user_id, u.username, u.real_name, u.gender, u.phone, u.email,
                   u.card_no, u.department, u.max_borrow_count, u.failed_login_attempts,
                   u.locked_until, u.status, u.created_at,
                   r.role_id, r.role_code, r.role_name,
                   (SELECT COUNT(*) FROM borrow_records br WHERE br.user_id = u.user_id AND br.return_date IS NULL) AS active_borrows,
                   COUNT(*) OVER() AS _total_count
            FROM users u
            INNER JOIN roles r ON u.role_id = r.role_id
            WHERE {where_clause}
            ORDER BY u.user_id DESC
            LIMIT %s OFFSET %s
            """,
            [*params, page_size, offset],
        )
        if items:
            total = int(items[0].get("_total_count") or 0)
            for it in items:
                it.pop("_total_count", None)
        elif offset > 0:
            total_row = db.fetch_one(
                f"""
                SELECT COUNT(*) AS cnt
                FROM users u
                INNER JOIN roles r ON u.role_id = r.role_id
                WHERE {where_clause}
                """,
                params,
            )
            total = int(total_row["cnt"]) if total_row else 0
        else:
            total = 0
        return {"total": total, "page": page, "page_size": page_size, "items": items}

    return read_cache.get_or_load("users", cache_key, _load)


def create_user(current_user: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    """新增用户或读者：普通管理员仅允许新增读者，超级管理员可分配任意角色。"""
    target_role_code = payload.get("role_code", "READER")
    if current_user["role_code"] == "ADMIN" and target_role_code != "READER":
        raise HTTPException(status_code=403, detail="普通管理员仅可新增读者，无权分配管理员角色")

    role = db.fetch_one("SELECT role_id, role_code FROM roles WHERE role_code = %s", (target_role_code,))
    if not role:
        raise HTTPException(status_code=400, detail="无效的角色类型")

    username = payload["username"].strip()
    if db.fetch_one("SELECT user_id FROM users WHERE username = %s", (username,)):
        raise HTTPException(status_code=409, detail=f"登录账号 {username} 已存在")

    card_no = (payload.get("card_no") or "").strip() or None
    if target_role_code == "READER" and not card_no:
        raise HTTPException(status_code=400, detail="读者角色必须填写唯一的借书证号")
    if card_no and db.fetch_one("SELECT user_id FROM users WHERE card_no = %s", (card_no,)):
        raise HTTPException(status_code=409, detail=f"借书证号 {card_no} 已被占用")

    pw_hash = hash_password(payload["password"])
    max_borrow = int(payload.get("max_borrow_count") or settings.max_borrow_limit)
    new_id = db.insert_and_get_id(
        """
        INSERT INTO users (username, password_hash, role_id, real_name, gender, phone, email, card_no, department, max_borrow_count, status)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'ACTIVE')
        """,
        (
            username,
            pw_hash,
            role["role_id"],
            payload["real_name"].strip(),
            payload.get("gender", "保密"),
            (payload.get("phone") or "").strip() or None,
            (payload.get("email") or "").strip() or None,
            card_no,
            (payload.get("department") or "").strip(),
            max_borrow,
        ),
    )
    return get_user_by_id(new_id)


def update_user(current_user: dict[str, Any], target_user_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    """修改用户信息/角色/状态（含超级管理员权限控制与解锁）。"""
    target = get_user_by_id(target_user_id)
    if current_user["role_code"] == "ADMIN":
        if target["role_code"] != "READER":
            raise HTTPException(status_code=403, detail="普通管理员无权修改管理员账号")
        if payload.get("role_code") and payload["role_code"] != "READER":
            raise HTTPException(status_code=403, detail="普通管理员不具有角色权限分配功能")

    new_role_id = target["role_id"]
    if payload.get("role_code") and current_user["role_code"] == "SUPER_ADMIN":
        role = db.fetch_one("SELECT role_id FROM roles WHERE role_code = %s", (payload["role_code"],))
        if not role:
            raise HTTPException(status_code=400, detail="无效的角色编码")
        if target_user_id == current_user["user_id"] and payload["role_code"] != "SUPER_ADMIN":
            raise HTTPException(status_code=400, detail="不允许降级当前登录的超级管理员账号")
        new_role_id = role["role_id"]

    new_card_no = (payload["card_no"].strip() or None) if "card_no" in payload and payload["card_no"] is not None else target["card_no"]
    if new_card_no and new_card_no != target["card_no"]:
        if db.fetch_one("SELECT user_id FROM users WHERE card_no = %s AND user_id != %s", (new_card_no, target_user_id)):
            raise HTTPException(status_code=409, detail=f"借书证号 {new_card_no} 已被占用")

    new_status = payload.get("status") or target["status"]
    if target_user_id == current_user["user_id"] and new_status != "ACTIVE":
        raise HTTPException(status_code=400, detail="不能禁用当前正在登录的管理员账号")

    unlock = bool(payload.get("unlock", False))
    reset_pw = payload.get("new_password")

    with db.transaction() as tx:
        tx.execute(
            """
            UPDATE users
            SET role_id = %s,
                real_name = %s,
                gender = %s,
                phone = %s,
                email = %s,
                card_no = %s,
                department = %s,
                max_borrow_count = %s,
                status = %s
            WHERE user_id = %s
            """,
            (
                new_role_id,
                (payload.get("real_name") or target["real_name"]).strip(),
                payload.get("gender") or target["gender"],
                payload["phone"].strip() if payload.get("phone") is not None else target["phone"],
                payload["email"].strip() if payload.get("email") is not None else target["email"],
                new_card_no,
                payload["department"].strip() if payload.get("department") is not None else target["department"],
                int(payload.get("max_borrow_count") or target["max_borrow_count"]),
                new_status,
                target_user_id,
            ),
        )
        if unlock:
            tx.execute(
                "UPDATE users SET failed_login_attempts = 0, locked_until = NULL WHERE user_id = %s",
                (target_user_id,),
            )
        if reset_pw:
            tx.execute(
                "UPDATE users SET password_hash = %s WHERE user_id = %s",
                (hash_password(reset_pw), target_user_id),
            )
    invalidate_user_cache(target_user_id)
    return get_user_by_id(target_user_id)


def delete_user(current_user: dict[str, Any], target_user_id: int) -> dict[str, Any]:
    """删除用户/读者：检查是否存在未归还图书及历史借阅外键引用。"""
    if target_user_id == current_user["user_id"]:
        raise HTTPException(status_code=400, detail="不允许删除当前正在登录的账号")
    target = get_user_by_id(target_user_id)
    if current_user["role_code"] == "ADMIN" and target["role_code"] != "READER":
        raise HTTPException(status_code=403, detail="普通管理员无权删除管理员账号")

    unreturned = db.fetch_one(
        "SELECT COUNT(*) AS cnt FROM borrow_records WHERE user_id = %s AND return_date IS NULL",
        (target_user_id,),
    )
    if unreturned and int(unreturned["cnt"]) > 0:
        raise HTTPException(
            status_code=409,
            detail=f"该读者尚有 {unreturned['cnt']} 本未归还图书，禁止删除！",
        )

    history = db.fetch_one("SELECT COUNT(*) AS cnt FROM borrow_records WHERE user_id = %s", (target_user_id,))
    if history and int(history["cnt"]) > 0:
        raise HTTPException(
            status_code=409,
            detail="该用户存在历史借阅归档记录，为保障审计完整性禁止物理删除，请改为“禁用”状态",
        )

    db.execute("DELETE FROM users WHERE user_id = %s", (target_user_id,))
    invalidate_user_cache(target_user_id)
    return {"message": f"用户 {target['real_name']}（{target['username']}）已删除"}
