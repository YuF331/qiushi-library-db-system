"""
数据库访问与事务控制层（参数化 SQL + TiDB 持久连接池）
支持双引擎：
1. tidb   -> 使用 PyMySQL + TLS 加密直连国产分布式数据库 TiDB，内置线程安全长连接池
             （复用 TLS 连接，消除每次查询重复 TCP/TLS 握手开销，支持 FOR UPDATE 行锁与显式事务）
2. sqlite -> 本地零配置演示与自动化测试引擎（自动转换 %s 占位符并开启外键约束）

所有业务查询统一采用参数化占位符（%s），杜绝 SQL 注入风险。
"""
from __future__ import annotations

import datetime as dt
import decimal
import queue
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Generator, Iterable

import certifi

from app.config import Settings, load_settings

_POOL_MAX_SIZE = 10
_POOL_IDLE_PING_SEC = 25.0
_POOL_MAX_AGE_SEC = 240.0


def _normalize_row(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    normalized: dict[str, Any] = {}
    for key, val in row.items():
        if isinstance(val, decimal.Decimal):
            normalized[key] = float(val)
        elif isinstance(val, (dt.datetime, dt.date)):
            normalized[key] = val.isoformat(sep=" ") if isinstance(val, dt.datetime) else val.isoformat()
        else:
            normalized[key] = val
    return normalized


class DatabaseCursorWrapper:
    """统一封装 TiDB 与 SQLite 游标接口，供事务上下文内原子化执行多条 SQL。"""

    def __init__(self, backend: str, conn: Any) -> None:
        self.backend = backend
        self.conn = conn

    def _adapt_sql(self, sql: str) -> str:
        if self.backend == "sqlite":
            # 将 MySQL/TiDB 参数占位符 %s 转换为 SQLite 的 ?，并剔除 SQLite 不支持的 FOR UPDATE
            adapted = sql.replace("%s", "?").replace("FOR UPDATE", "")
            return adapted
        return sql

    def execute(self, sql: str, params: Iterable[Any] | None = None) -> int:
        adapted = self._adapt_sql(sql)
        param_tuple = tuple(params) if params is not None else ()
        if self.backend == "tidb":
            with self.conn.cursor() as cur:
                cur.execute(adapted, param_tuple)
                return cur.rowcount
        cur = self.conn.cursor()
        cur.execute(adapted, param_tuple)
        return cur.rowcount

    def insert_and_get_id(self, sql: str, params: Iterable[Any] | None = None) -> int:
        adapted = self._adapt_sql(sql)
        param_tuple = tuple(params) if params is not None else ()
        if self.backend == "tidb":
            with self.conn.cursor() as cur:
                cur.execute(adapted, param_tuple)
                return int(cur.lastrowid)
        cur = self.conn.cursor()
        cur.execute(adapted, param_tuple)
        return int(cur.lastrowid)

    def fetch_one(self, sql: str, params: Iterable[Any] | None = None) -> dict[str, Any] | None:
        adapted = self._adapt_sql(sql)
        param_tuple = tuple(params) if params is not None else ()
        if self.backend == "tidb":
            with self.conn.cursor() as cur:
                cur.execute(adapted, param_tuple)
                row = cur.fetchone()
                return _normalize_row(row)
        cur = self.conn.cursor()
        cur.execute(adapted, param_tuple)
        row = cur.fetchone()
        return _normalize_row(dict(row)) if row is not None else None

    def fetch_all(self, sql: str, params: Iterable[Any] | None = None) -> list[dict[str, Any]]:
        adapted = self._adapt_sql(sql)
        param_tuple = tuple(params) if params is not None else ()
        if self.backend == "tidb":
            with self.conn.cursor() as cur:
                cur.execute(adapted, param_tuple)
                rows = cur.fetchall()
                return [_normalize_row(r) for r in rows if r is not None]
        cur = self.conn.cursor()
        cur.execute(adapted, param_tuple)
        rows = cur.fetchall()
        return [_normalize_row(dict(r)) for r in rows]


class DatabaseManager:
    """数据库管理器：内置 TiDB 长连接池、支持运行时切换配置（测试隔离）与显式事务上下文。"""

    def __init__(self, cfg: Settings | None = None) -> None:
        self.cfg = cfg or load_settings()
        self._pool: queue.LifoQueue[tuple[Any, float, float]] = queue.LifoQueue(maxsize=_POOL_MAX_SIZE)
        self._pool_lock = threading.Lock()

    def reconfigure(self, cfg: Settings) -> None:
        self.close_pool()
        self.cfg = cfg
        try:
            from app.cache import read_cache
            from app.security import invalidate_user_cache

            read_cache.bump_version()
            invalidate_user_cache()
        except Exception:
            pass

    @property
    def backend(self) -> str:
        return self.cfg.db_backend

    def _connect(self, use_database: bool = True) -> Any:
        if self.cfg.db_backend == "tidb":
            import pymysql
            from pymysql.cursors import DictCursor

            ssl_config: dict[str, Any] | None = None
            if self.cfg.tidb_use_tls:
                ca_path = self.cfg.tidb_ca_path or certifi.where()
                ssl_config = {"ca": ca_path}

            kwargs: dict[str, Any] = {
                "host": self.cfg.tidb_host,
                "port": self.cfg.tidb_port,
                "user": self.cfg.tidb_user,
                "password": self.cfg.tidb_password,
                "charset": "utf8mb4",
                "cursorclass": DictCursor,
                "autocommit": True,
                "connect_timeout": 10,
                "read_timeout": 30,
                "write_timeout": 30,
            }
            if use_database:
                kwargs["database"] = self.cfg.tidb_database
            if ssl_config is not None:
                kwargs["ssl"] = ssl_config
            return pymysql.connect(**kwargs)

        # SQLite 本地零配置预览/测试引擎
        db_path: Path = self.cfg.sqlite_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(db_path), timeout=30.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        return conn

    def _acquire_tidb(self) -> tuple[Any, float]:
        """从 LIFO 连接池借出热连接；超期或断连时透明重建。"""
        now = time.monotonic()
        while True:
            try:
                conn, created_at, last_used = self._pool.get_nowait()
            except queue.Empty:
                return self._connect(use_database=True), now

            if (now - created_at) > _POOL_MAX_AGE_SEC:
                self._safe_close(conn)
                continue

            if not getattr(conn, "open", False):
                self._safe_close(conn)
                continue

            if (now - last_used) > _POOL_IDLE_PING_SEC:
                try:
                    conn.ping(reconnect=True)
                except Exception:
                    self._safe_close(conn)
                    continue
            return conn, created_at

    def _release_tidb(self, conn: Any, created_at: float, broken: bool = False) -> None:
        if broken or not getattr(conn, "open", False):
            self._safe_close(conn)
            return
        try:
            if not conn.get_autocommit():
                conn.autocommit(True)
            self._pool.put_nowait((conn, created_at, time.monotonic()))
        except Exception:
            self._safe_close(conn)

    @staticmethod
    def _safe_close(conn: Any) -> None:
        try:
            conn.close()
        except Exception:
            pass

    def warmup_pool(self, count: int = 3) -> None:
        """后台预热指定数量的 TiDB TLS 长连接，消除冷启动延迟。"""
        if self.cfg.db_backend != "tidb":
            return
        for _ in range(max(1, min(count, _POOL_MAX_SIZE))):
            if self.cfg.db_backend != "tidb":
                return
            try:
                now = time.monotonic()
                conn = self._connect(use_database=True)
                self._release_tidb(conn, now)
            except Exception:
                break

    def close_pool(self) -> None:
        with self._pool_lock:
            while True:
                try:
                    conn, _, _ = self._pool.get_nowait()
                except queue.Empty:
                    break
                self._safe_close(conn)

    @contextmanager
    def _tidb_connection(self, transactional: bool = False) -> Generator[Any, None, None]:
        conn, created_at = self._acquire_tidb()
        broken = False
        try:
            if transactional:
                conn.begin()
            yield conn
            if transactional:
                conn.commit()
        except Exception:
            if transactional:
                try:
                    conn.rollback()
                except Exception:
                    broken = True
            else:
                broken = True
            raise
        finally:
            self._release_tidb(conn, created_at, broken=broken)

    @contextmanager
    def transaction(self) -> Generator[DatabaseCursorWrapper, None, None]:
        """
        显式数据库事务上下文：
        - 进入时开启事务（TiDB 显式 BEGIN / SQLite BEGIN IMMEDIATE）
        - 正常退出时 COMMIT
        - 发生任何异常时立即 ROLLBACK，确保多表更新的原子性与一致性
        """
        if self.cfg.db_backend == "tidb":
            with self._tidb_connection(transactional=True) as conn:
                yield DatabaseCursorWrapper("tidb", conn)
            from app.cache import read_cache

            read_cache.bump_version()
            return

        conn = self._connect(use_database=True)
        try:
            conn.execute("BEGIN IMMEDIATE;")
            wrapper = DatabaseCursorWrapper("sqlite", conn)
            yield wrapper
            conn.commit()
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            raise
        finally:
            conn.close()

    def _run_read_tidb(self, method: str, sql: str, params: Iterable[Any] | None = None) -> Any:
        # 仅在首次遇到断线/EOF 时自动用新连接重试一次（幂等只读查询）
        for attempt in range(2):
            try:
                with self._tidb_connection(transactional=False) as conn:
                    wrapper = DatabaseCursorWrapper("tidb", conn)
                    return getattr(wrapper, method)(sql, params)
            except Exception:
                if attempt == 1:
                    raise

    def fetch_one(self, sql: str, params: Iterable[Any] | None = None) -> dict[str, Any] | None:
        if self.cfg.db_backend == "tidb":
            return self._run_read_tidb("fetch_one", sql, params)
        conn = self._connect(use_database=True)
        try:
            wrapper = DatabaseCursorWrapper("sqlite", conn)
            return wrapper.fetch_one(sql, params)
        finally:
            conn.close()

    def fetch_all(self, sql: str, params: Iterable[Any] | None = None) -> list[dict[str, Any]]:
        if self.cfg.db_backend == "tidb":
            return self._run_read_tidb("fetch_all", sql, params)
        conn = self._connect(use_database=True)
        try:
            wrapper = DatabaseCursorWrapper("sqlite", conn)
            return wrapper.fetch_all(sql, params)
        finally:
            conn.close()

    def execute(self, sql: str, params: Iterable[Any] | None = None) -> int:
        with self.transaction() as tx:
            return tx.execute(sql, params)

    def insert_and_get_id(self, sql: str, params: Iterable[Any] | None = None) -> int:
        with self.transaction() as tx:
            return tx.insert_and_get_id(sql, params)

    def ping(self) -> dict[str, Any]:
        """探测数据库连通性与版本信息，供健康检查接口及页面状态栏展示。"""
        if self.cfg.db_backend == "tidb":
            row = self.fetch_one("SELECT VERSION() AS version, DATABASE() AS current_db")
            return {
                "backend": "TiDB",
                "connected": True,
                "version": row["version"] if row else "TiDB",
                "database": row["current_db"] if row else self.cfg.tidb_database,
            }
        row = self.fetch_one("SELECT sqlite_version() AS version")
        return {
            "backend": "SQLite (本地预览模式，配置 .env 即可切换 TiDB)",
            "connected": True,
            "version": f"SQLite {row['version']}" if row else "SQLite",
            "database": self.cfg.sqlite_path.name,
        }


db = DatabaseManager()
