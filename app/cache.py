"""
轻量级线程安全版本化读缓存（Read-Through Cache + Write-Through Invalidation）
设计原则：
1. 任何数据库写操作（事务提交、配置切换）都会原子递增版本号，确保写入后立即可见最新 TiDB 数据（强一致）；
2. 短 TTL（默认 20 秒）防止外部客户端（如 Navicat）直接改库后产生长久陈旧数据；
3. 支持按请求显式绕过缓存（前端点击“刷新统计 / 搜索”时可强刷最新数据）。
"""
from __future__ import annotations

import contextvars
import copy
import threading
import time
from typing import Any, Callable, TypeVar

T = TypeVar("T")

_bypass_cache_var: contextvars.ContextVar[bool] = contextvars.ContextVar("bypass_read_cache", default=False)


def set_cache_bypass(bypass: bool) -> contextvars.Token[bool]:
    return _bypass_cache_var.set(bypass)


def reset_cache_bypass(token: contextvars.Token[bool]) -> None:
    _bypass_cache_var.reset(token)


class VersionedReadCache:
    def __init__(self, default_ttl: float = 20.0, max_entries: int = 256) -> None:
        self._default_ttl = default_ttl
        self._max_entries = max_entries
        self._lock = threading.Lock()
        self._version = 0
        self._store: dict[tuple[Any, ...], tuple[int, float, Any]] = {}

    def bump_version(self) -> None:
        """任一数据库写入提交或切换数据源后调用，瞬间失效全部旧缓存。"""
        with self._lock:
            self._version += 1
            self._store.clear()

    def get_or_load(
        self,
        namespace: str,
        key: Any,
        loader: Callable[[], T],
        ttl: float | None = None,
    ) -> T:
        from app.db import db

        # 仅在跨网络 TiDB 模式下启用读缓存；本地 SQLite 测试始终直查，确保测试零干扰
        if db.backend != "tidb" or _bypass_cache_var.get():
            return loader()

        effective_ttl = self._default_ttl if ttl is None else ttl
        full_key = (db.backend, namespace, key)
        now = time.monotonic()

        with self._lock:
            ver = self._version
            entry = self._store.get(full_key)
            if entry is not None and entry[0] == ver and (now - entry[1]) < effective_ttl:
                return copy.deepcopy(entry[2])

        value = loader()

        with self._lock:
            # 仅在加载期间未发生并发写入时才回填缓存，避免脏写覆盖
            if self._version == ver:
                if len(self._store) >= self._max_entries:
                    self._store.clear()
                self._store[full_key] = (ver, time.monotonic(), copy.deepcopy(value))
        return value


read_cache = VersionedReadCache(default_ttl=20.0)
