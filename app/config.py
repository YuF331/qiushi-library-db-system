"""
系统配置管理模块
支持从 .env 加载环境变量，并可在 TiDB 国产分布式数据库与本地 SQLite 预览库之间无缝切换。
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env", override=False)


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    db_backend: str
    tidb_host: str
    tidb_port: int
    tidb_user: str
    tidb_password: str
    tidb_database: str
    tidb_use_tls: bool
    tidb_ca_path: str
    sqlite_path: Path
    app_secret_key: str
    token_expire_hours: int
    max_borrow_limit: int
    max_borrow_days: int
    login_max_failures: int
    login_lock_minutes: int
    reminder_advance_days: int
    scheduler_interval_minutes: int


def load_settings() -> Settings:
    raw_sqlite = os.getenv("SQLITE_PATH", "data/library_demo.db")
    sqlite_path = Path(raw_sqlite)
    if not sqlite_path.is_absolute():
        sqlite_path = PROJECT_ROOT / sqlite_path

    return Settings(
        db_backend=os.getenv("DB_BACKEND", "sqlite").strip().lower(),
        tidb_host=os.getenv("TIDB_HOST", "127.0.0.1").strip(),
        tidb_port=int(os.getenv("TIDB_PORT", "4000")),
        tidb_user=os.getenv("TIDB_USER", "root").strip(),
        tidb_password=os.getenv("TIDB_PASSWORD", ""),
        tidb_database=os.getenv("TIDB_DATABASE", "library_db").strip(),
        tidb_use_tls=_as_bool(os.getenv("TIDB_USE_TLS"), default=True),
        tidb_ca_path=os.getenv("TIDB_CA_PATH", "").strip(),
        sqlite_path=sqlite_path,
        app_secret_key=os.getenv(
            "APP_SECRET_KEY",
            "library-db-course-design-dev-secret-key-2026",
        ),
        token_expire_hours=int(os.getenv("TOKEN_EXPIRE_HOURS", "12")),
        max_borrow_limit=int(os.getenv("MAX_BORROW_LIMIT", "8")),
        max_borrow_days=int(os.getenv("MAX_BORROW_DAYS", "60")),
        login_max_failures=int(os.getenv("LOGIN_MAX_FAILURES", "5")),
        login_lock_minutes=int(os.getenv("LOGIN_LOCK_MINUTES", "30")),
        reminder_advance_days=int(os.getenv("REMINDER_ADVANCE_DAYS", "7")),
        scheduler_interval_minutes=int(os.getenv("SCHEDULER_INTERVAL_MINUTES", "30")),
    )


settings = load_settings()
