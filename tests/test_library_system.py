"""
图书管理系统全流程自动化测试（Pytest + FastAPI TestClient）
覆盖任务书全部核心功能、安全要求、数据库约束与事务一致性验证。
"""
from __future__ import annotations

import datetime as dt
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import load_settings
from app.db import db
from app.main import app
from app.services import borrow_service, scheduler_service
from scripts.init_db import init_database


@pytest.fixture()
def client(tmp_path: Path):
    """为每个测试函数构造独立的临时数据库并初始化完整演示数据。"""
    base_cfg = load_settings()
    test_cfg = replace(base_cfg, db_backend="sqlite", sqlite_path=tmp_path / "test_library.db")
    db.reconfigure(test_cfg)
    init_database(db)
    with TestClient(app) as tc:
        yield tc


def _login(client: TestClient, username: str, password: str) -> str:
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_password_encryption_and_change_password_verification(client: TestClient):
    """验证密码加密存储（严禁明文）及改密前原密码强校验。"""
    row = db.fetch_one("SELECT password_hash FROM users WHERE username = %s", ("reader01",))
    assert row is not None
    assert row["password_hash"].startswith("pbkdf2_sha256$")
    assert "Reader@2026" not in row["password_hash"]

    token = _login(client, "reader01", "Reader@2026")

    # 错误原密码应被拒绝
    bad = client.post(
        "/api/auth/change-password",
        headers=_auth_header(token),
        json={"old_password": "WrongPassword", "new_password": "NewPass@2026"},
    )
    assert bad.status_code == 400

    # 正确原密码应修改成功，且新密码可正常登录
    ok = client.post(
        "/api/auth/change-password",
        headers=_auth_header(token),
        json={"old_password": "Reader@2026", "new_password": "NewPass@2026"},
    )
    assert ok.status_code == 200
    assert _login(client, "reader01", "NewPass@2026")


def test_login_lockout_after_five_failures_and_superadmin_unlock(client: TestClient):
    """验证连续登录失败 5 次自动锁定 30 分钟，且超级管理员可解锁。"""
    for attempt in range(4):
        r = client.post("/api/auth/login", json={"username": "reader02", "password": "BadPassword"})
        assert r.status_code == 401, f"第 {attempt + 1} 次应返回 401"

    # 第 5 次触发 423 锁定
    locked = client.post("/api/auth/login", json={"username": "reader02", "password": "BadPassword"})
    assert locked.status_code == 423

    # 锁定期间即使输入正确密码也禁止登录
    blocked = client.post("/api/auth/login", json={"username": "reader02", "password": "Reader@2026"})
    assert blocked.status_code == 423

    # 超级管理员解锁后可恢复登录
    super_token = _login(client, "superadmin", "Admin@2026")
    user_row = db.fetch_one("SELECT user_id FROM users WHERE username = %s", ("reader02",))
    unlock_resp = client.put(
        f"/api/users/{user_row['user_id']}",
        headers=_auth_header(super_token),
        json={"unlock": True},
    )
    assert unlock_resp.status_code == 200
    assert _login(client, "reader02", "Reader@2026")


def test_rbac_permissions_strict_isolation(client: TestClient):
    """验证三类角色权限边界：读者无管理权、普通管理员无角色分配权、超级管理员拥有全部权限。"""
    reader_token = _login(client, "reader01", "Reader@2026")
    admin_token = _login(client, "librarian", "Lib@2026")
    super_token = _login(client, "superadmin", "Admin@2026")

    # 读者访问统计与新增图书均被 403 拒绝
    assert client.get("/api/stats/dashboard", headers=_auth_header(reader_token)).status_code == 403
    assert client.post(
        "/api/books",
        headers=_auth_header(reader_token),
        json={
            "book_code": "BK-TEST-99",
            "title": "未授权图书",
            "isbn": "978-7-000-00001-1",
            "author": "测试",
            "publisher": "测试社",
            "publish_date": "2026-01-01",
            "category_id": 1,
            "price": 50.0,
            "total_stock": 2,
        },
    ).status_code == 403

    # 读者仅能查到本人借阅记录
    my_borrows = client.get("/api/borrows", headers=_auth_header(reader_token)).json()
    assert my_borrows["total"] > 0
    assert all(item["card_no"] == "R2024001" for item in my_borrows["items"])

    # 普通管理员尝试创建管理员角色应被 403 拒绝
    deny_admin = client.post(
        "/api/users",
        headers=_auth_header(admin_token),
        json={
            "username": "new_admin_fail",
            "password": "Password@123",
            "role_code": "ADMIN",
            "real_name": "越权测试",
        },
    )
    assert deny_admin.status_code == 403

    # 超级管理员可以创建普通管理员
    ok_admin = client.post(
        "/api/users",
        headers=_auth_header(super_token),
        json={
            "username": "new_admin_ok",
            "password": "Password@123",
            "role_code": "ADMIN",
            "real_name": "新管理员",
        },
    )
    assert ok_admin.status_code == 200
    assert ok_admin.json()["role_code"] == "ADMIN"


def test_book_search_and_delete_unreturned_guard(client: TestClient):
    """验证组合模糊查询与未归还图书禁止删除拦截机制。"""
    admin_token = _login(client, "librarian", "Lib@2026")

    # 模糊查询书名与作者
    res = client.get("/api/books?title=数据库&author=王珊", headers=_auth_header(admin_token))
    assert res.status_code == 200
    assert res.json()["total"] == 1
    assert res.json()["items"][0]["book_code"] == "BK-TP-001"

    # BK-TP-001 (book_id=1) 存在未归还记录，禁止删除
    del_blocked = client.delete("/api/books/1", headers=_auth_header(admin_token))
    assert del_blocked.status_code == 409
    assert "未归还" in del_blocked.json()["detail"]

    # 新增一本无借阅记录的测试图书，允许正常删除
    created = client.post(
        "/api/books",
        headers=_auth_header(admin_token),
        json={
            "book_code": "BK-TMP-001",
            "title": "临时测试图书",
            "isbn": "978-7-999-88888-1",
            "author": "测试作者",
            "publisher": "测试出版社",
            "publish_date": "2026-05-01",
            "category_id": 1,
            "price": 45.0,
            "total_stock": 3,
        },
    )
    assert created.status_code == 200
    new_book_id = created.json()["book_id"]

    del_ok = client.delete(f"/api/books/{new_book_id}", headers=_auth_header(admin_token))
    assert del_ok.status_code == 200


def test_borrow_return_transaction_and_business_rules(client: TestClient):
    """验证借阅资格（无逾期、8本上限、库存>0）、60天期限、库存原子联动及归还逾期天数计算。"""
    admin_token = _login(client, "librarian", "Lib@2026")

    # 1. R2024003 存在逾期未还图书，必须拒绝借阅且库存不变
    book_before = db.fetch_one("SELECT available_stock FROM books WHERE book_id = 13")
    deny_overdue = client.post(
        "/api/borrows",
        headers=_auth_header(admin_token),
        json={"card_no": "R2024003", "book_id": 13},
    )
    assert deny_overdue.status_code == 400
    assert "逾期" in deny_overdue.json()["detail"]
    book_after_deny = db.fetch_one("SELECT available_stock FROM books WHERE book_id = 13")
    assert book_after_deny["available_stock"] == book_before["available_stock"]

    # 2. R2024001 资格正常，办理借阅 book_id=13，校验库存 -1、应还日 +60 天、写入库存日志
    ok_borrow = client.post(
        "/api/borrows",
        headers=_auth_header(admin_token),
        json={"card_no": "R2024001", "book_id": 13, "remark": "单元测试借阅"},
    )
    assert ok_borrow.status_code == 200
    bdata = ok_borrow.json()
    expected_due = (dt.date.today() + dt.timedelta(days=60)).isoformat()
    assert bdata["due_date"] == expected_due
    assert bdata["available_stock_after"] == book_before["available_stock"] - 1

    inv_log = db.fetch_one(
        "SELECT * FROM inventory_logs WHERE ref_record_id = %s AND change_type = 'BORROW'",
        (bdata["record_id"],),
    )
    assert inv_log is not None and inv_log["change_delta"] == -1

    # 3. 测试逾期归还自动计算逾期天数并恢复库存（模拟晚还 5 天）
    late_date = dt.date.fromisoformat(expected_due) + dt.timedelta(days=5)
    ret_res = borrow_service.return_book(record_id=bdata["record_id"], operator_id=2, return_date_override=late_date)
    assert ret_res["is_overdue"] is True
    assert ret_res["overdue_days"] == 5
    assert ret_res["available_stock_after"] == book_before["available_stock"]

    # 4. 新建读者验证无待归还图书提示与 8 本上限拦截
    client.post(
        "/api/users",
        headers=_auth_header(admin_token),
        json={
            "username": "reader_quota",
            "password": "Reader@2026",
            "role_code": "READER",
            "real_name": "限额测试读者",
            "card_no": "R2024999",
            "max_borrow_count": 8,
        },
    )
    lookup_empty = client.get("/api/borrows/reader-lookup?card_no=R2024999", headers=_auth_header(admin_token)).json()
    assert lookup_empty["return_hint"] == "该读者无待归还图书"

    # 连续借满 8 本不同图书
    for bid in [1, 2, 3, 4, 5, 6, 7, 8]:
        r = client.post("/api/borrows", headers=_auth_header(admin_token), json={"card_no": "R2024999", "book_id": bid})
        assert r.status_code == 200, r.text

    # 第 9 本应被拦截
    ninth = client.post("/api/borrows", headers=_auth_header(admin_token), json={"card_no": "R2024999", "book_id": 9})
    assert ninth.status_code == 400
    assert "上限" in ninth.json()["detail"]


def test_scheduler_reminders_and_dashboard_stats(client: TestClient):
    """验证 APScheduler 定时巡检幂等性与查询统计模块完整指标。"""
    admin_token = _login(client, "librarian", "Lib@2026")

    # 连续执行两次巡检不应重复生成提醒
    scan1 = scheduler_service.run_overdue_scan(db)
    scan2 = scheduler_service.run_overdue_scan(db)
    assert scan1["updated_overdue_records"] >= 2
    assert scan2["new_reminders_created"] == 0

    stats = client.get("/api/stats/dashboard", headers=_auth_header(admin_token))
    assert stats.status_code == 200
    payload = stats.json()
    assert payload["overview"]["book_species_count"] == 20
    assert payload["overview"]["overdue_unreturned_count"] >= 2
    assert len(payload["category_stats"]) == 8
    assert len(payload["hot_books"]) > 0
    assert len(payload["reader_rankings"]) == 8
    assert len(payload["overdue_details"]) >= 2
