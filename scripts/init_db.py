"""
数据库一键初始化脚本
支持：
1. DB_BACKEND=tidb   -> 按顺序执行 sql/01_schema.sql、sql/02_indexes.sql，并写入真实加盐密文演示数据
2. DB_BACKEND=sqlite -> 创建等效 3NF 表结构、外键与检查约束、索引，并写入完全一致的演示数据

用法：
  python scripts/init_db.py                   # 全量初始化（重建表与演示数据）
  python scripts/init_db.py --reset-passwords # 仅重置演示账号密码哈希（适用于 Navicat 手动跑完 SQL 后）
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.config import settings
from app.db import DatabaseManager, db
from app.security import hash_password

DEMO_PASSWORDS = {
    "superadmin": "Admin@2026",
    "librarian": "Lib@2026",
    "admin_chen": "Lib@2026",
    "reader01": "Reader@2026",
    "reader02": "Reader@2026",
    "reader03": "Reader@2026",
    "reader04": "Reader@2026",
    "reader05": "Reader@2026",
    "reader06": "Reader@2026",
    "reader07": "Reader@2026",
    "reader08": "Reader@2026",
}

SQLITE_SCHEMA_SQL = """
PRAGMA foreign_keys = OFF;
DROP TABLE IF EXISTS overdue_reminders;
DROP TABLE IF EXISTS inventory_logs;
DROP TABLE IF EXISTS borrow_records;
DROP TABLE IF EXISTS books;
DROP TABLE IF EXISTS book_categories;
DROP TABLE IF EXISTS users;
DROP TABLE IF EXISTS roles;
PRAGMA foreign_keys = ON;

CREATE TABLE roles (
    role_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    role_code   TEXT NOT NULL UNIQUE CHECK (role_code IN ('SUPER_ADMIN', 'ADMIN', 'READER')),
    role_name   TEXT NOT NULL,
    description TEXT DEFAULT '',
    created_at  TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE users (
    user_id               INTEGER PRIMARY KEY AUTOINCREMENT,
    username              TEXT NOT NULL UNIQUE,
    password_hash         TEXT NOT NULL,
    role_id               INTEGER NOT NULL,
    real_name             TEXT NOT NULL,
    gender                TEXT NOT NULL DEFAULT '保密' CHECK (gender IN ('男', '女', '保密')),
    phone                 TEXT DEFAULT NULL,
    email                 TEXT DEFAULT NULL,
    card_no               TEXT UNIQUE DEFAULT NULL,
    department            TEXT DEFAULT '',
    max_borrow_count      INTEGER NOT NULL DEFAULT 8 CHECK (max_borrow_count BETWEEN 1 AND 30),
    failed_login_attempts INTEGER NOT NULL DEFAULT 0 CHECK (failed_login_attempts >= 0),
    locked_until          TEXT DEFAULT NULL,
    status                TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'DISABLED')),
    created_at            TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at            TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (role_id) REFERENCES roles (role_id) ON DELETE RESTRICT ON UPDATE CASCADE
);

CREATE TABLE book_categories (
    category_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    category_code TEXT NOT NULL UNIQUE,
    category_name TEXT NOT NULL UNIQUE,
    description   TEXT DEFAULT '',
    created_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE books (
    book_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    book_code       TEXT NOT NULL UNIQUE,
    title           TEXT NOT NULL,
    isbn            TEXT NOT NULL UNIQUE,
    author          TEXT NOT NULL,
    publisher       TEXT NOT NULL,
    publish_date    TEXT NOT NULL,
    category_id     INTEGER NOT NULL,
    price           REAL NOT NULL CHECK (price >= 0),
    total_stock     INTEGER NOT NULL DEFAULT 1 CHECK (total_stock >= 0),
    available_stock INTEGER NOT NULL DEFAULT 1 CHECK (available_stock >= 0 AND available_stock <= total_stock),
    location        TEXT DEFAULT '',
    description     TEXT DEFAULT '',
    created_at      TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at      TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (category_id) REFERENCES book_categories (category_id) ON DELETE RESTRICT ON UPDATE CASCADE
);

CREATE TABLE borrow_records (
    record_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER NOT NULL,
    book_id       INTEGER NOT NULL,
    operator_id   INTEGER DEFAULT NULL,
    borrow_date   TEXT NOT NULL,
    due_date      TEXT NOT NULL CHECK (due_date >= borrow_date),
    return_date   TEXT DEFAULT NULL,
    status        TEXT NOT NULL DEFAULT 'UNRETURNED' CHECK (status IN ('UNRETURNED', 'RETURNED', 'OVERDUE')),
    overdue_days  INTEGER NOT NULL DEFAULT 0 CHECK (overdue_days >= 0),
    remark        TEXT DEFAULT '',
    created_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY (book_id) REFERENCES books (book_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    FOREIGN KEY (operator_id) REFERENCES users (user_id) ON DELETE SET NULL ON UPDATE CASCADE
);

CREATE TABLE inventory_logs (
    log_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    book_id       INTEGER NOT NULL,
    change_type   TEXT NOT NULL CHECK (change_type IN ('STOCK_IN', 'BORROW', 'RETURN', 'ADJUST')),
    change_delta  INTEGER NOT NULL,
    before_stock  INTEGER NOT NULL CHECK (before_stock >= 0),
    after_stock   INTEGER NOT NULL CHECK (after_stock >= 0),
    ref_record_id INTEGER DEFAULT NULL,
    operator_id   INTEGER DEFAULT NULL,
    note          TEXT DEFAULT '',
    created_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (book_id) REFERENCES books (book_id) ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (ref_record_id) REFERENCES borrow_records (record_id) ON DELETE SET NULL ON UPDATE CASCADE,
    FOREIGN KEY (operator_id) REFERENCES users (user_id) ON DELETE SET NULL ON UPDATE CASCADE
);

CREATE TABLE overdue_reminders (
    reminder_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    record_id     INTEGER NOT NULL,
    user_id       INTEGER NOT NULL,
    reminder_type TEXT NOT NULL CHECK (reminder_type IN ('DUE_SOON', 'OVERDUE')),
    message       TEXT NOT NULL,
    is_read       INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (0, 1)),
    created_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (record_id) REFERENCES borrow_records (record_id) ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE ON UPDATE CASCADE
);

CREATE INDEX idx_users_role_status ON users (role_id, status);
CREATE INDEX idx_users_real_name ON users (real_name);
CREATE INDEX idx_books_title ON books (title);
CREATE INDEX idx_books_author ON books (author);
CREATE INDEX idx_books_category_avail ON books (category_id, available_stock);
CREATE INDEX idx_books_publisher ON books (publisher);
CREATE INDEX idx_borrow_user_status ON borrow_records (user_id, status);
CREATE INDEX idx_borrow_book_status ON borrow_records (book_id, status);
CREATE INDEX idx_borrow_status_due ON borrow_records (status, due_date);
CREATE INDEX idx_borrow_date ON borrow_records (borrow_date);
CREATE INDEX idx_invlog_book_time ON inventory_logs (book_id, created_at);
CREATE INDEX idx_reminders_user_read ON overdue_reminders (user_id, is_read);
"""


def _split_sql_statements(sql_text: str) -> list[str]:
    """按分号拆分 SQL 脚本，忽略单行注释与空语句。"""
    cleaned_lines: list[str] = []
    for line in sql_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("--") or not stripped:
            continue
        cleaned_lines.append(line)
    joined = "\n".join(cleaned_lines)
    return [stmt.strip() for stmt in joined.split(";") if stmt.strip()]


def seed_demo_data(manager: DatabaseManager) -> None:
    """向已建好的表结构中写入完整演示数据及真实 PBKDF2-SHA256 密码哈希。"""
    seed_sql_path = PROJECT_ROOT / "sql" / "03_seed_data.sql"
    statements = _split_sql_statements(seed_sql_path.read_text(encoding="utf-8"))

    with manager.transaction() as tx:
        for stmt in statements:
            if stmt.upper().startswith("USE "):
                continue
            tx.execute(stmt)

        # 用真实的随机盐 PBKDF2-SHA256 哈希替换演示账号密码
        for username, plain_pw in DEMO_PASSWORDS.items():
            tx.execute(
                "UPDATE users SET password_hash = %s WHERE username = %s",
                (hash_password(plain_pw), username),
            )

        # 为初始化入库生成首批库存审计日志
        books = tx.fetch_all("SELECT book_id, total_stock, available_stock, title FROM books")
        for b in books:
            tx.execute(
                """
                INSERT INTO inventory_logs (book_id, change_type, change_delta, before_stock, after_stock, operator_id, note)
                VALUES (%s, 'STOCK_IN', %s, 0, %s, 1, %s)
                """,
                (b["book_id"], b["total_stock"], b["total_stock"], f"初始化馆藏入库：《{b['title']}》"),
            )


def reset_demo_passwords(manager: DatabaseManager) -> None:
    with manager.transaction() as tx:
        for username, plain_pw in DEMO_PASSWORDS.items():
            tx.execute(
                "UPDATE users SET password_hash = %s, failed_login_attempts = 0, locked_until = NULL WHERE username = %s",
                (hash_password(plain_pw), username),
            )


def init_database(manager: DatabaseManager | None = None) -> None:
    mgr = manager or db
    if mgr.backend == "tidb":
        schema_sql = (PROJECT_ROOT / "sql" / "01_schema.sql").read_text(encoding="utf-8")
        index_sql = (PROJECT_ROOT / "sql" / "02_indexes.sql").read_text(encoding="utf-8")

        # 1. 先在不指定数据库的情况下建库与建表
        conn = mgr._connect(use_database=False)
        try:
            with conn.cursor() as cur:
                for stmt in _split_sql_statements(schema_sql):
                    cur.execute(stmt)
                for stmt in _split_sql_statements(index_sql):
                    cur.execute(stmt)
            conn.commit()
        finally:
            conn.close()

        # 2. 写入带真实密文的演示数据
        seed_demo_data(mgr)
    else:
        conn = mgr._connect(use_database=True)
        try:
            conn.executescript(SQLITE_SCHEMA_SQL)
            conn.commit()
        finally:
            conn.close()
        seed_demo_data(mgr)

    # 3. 立即执行一次定时提醒扫描，生成初始即将到期/逾期提醒
    from app.services.scheduler_service import run_overdue_scan

    run_overdue_scan(mgr)


def main() -> None:
    parser = argparse.ArgumentParser(description="初始化图书管理系统数据库")
    parser.add_argument(
        "--reset-passwords",
        action="store_true",
        help="仅重置演示账号的 PBKDF2-SHA256 加密密码",
    )
    args = parser.parse_args()

    if args.reset_passwords:
        reset_demo_passwords(db)
        print(f"[OK] 已重置演示账号密码（后端：{settings.db_backend}）")
    else:
        init_database(db)
        print(f"[OK] 数据库初始化与测试数据灌入完成！（后端：{settings.db_backend}）")
        print("默认演示账号：")
        print("  超级管理员: superadmin / Admin@2026")
        print("  普通管理员: librarian  / Lib@2026")
        print("  读者账号:   reader01   / Reader@2026  (借书证号 R2024001)")


if __name__ == "__main__":
    main()
