"""
图书管理系统 FastAPI 应用主入口
三层架构：浏览器（HTML/CSS/JS + ECharts） -> 服务端（FastAPI + 事务服务层） -> 数据库（TiDB / SQLite 预览）
性能优化：
- GZip 响应压缩 + 本地化 ECharts 静态缓存（杜绝外网 CDN 阻塞）
- 启动时异步预热 TiDB TLS 连接池 + /api/health 短周期缓存
"""
from __future__ import annotations

import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.cache import reset_cache_bypass, set_cache_bypass
from app.db import db
from app.routers import auth_router, book_router, borrow_router, stats_router
from app.services.scheduler_service import start_scheduler, stop_scheduler

STATIC_DIR = Path(__file__).resolve().parent / "static"

_health_cache: dict[str, Any] = {"ts": 0.0, "backend": "", "data": None}
_HEALTH_CACHE_TTL = 30.0


@asynccontextmanager
async def lifespan(_: FastAPI):
    # 启动应用层定时巡检器（替代 TiDB 暂不支持的 CREATE EVENT）
    start_scheduler()
    # 后台异步预热 6 条 TiDB TLS 长连接，匹配统计大屏 6 路并发查询，消除冷启动握手延迟
    threading.Thread(target=db.warmup_pool, args=(6,), daemon=True).start()
    yield
    stop_scheduler()
    db.close_pool()


app = FastAPI(
    title="求实图书馆 · 高校图书管理系统（《数据库原理及应用》课程设计）",
    description="基于 TiDB 国产分布式数据库与 FastAPI 三层架构的校园图书管理系统",
    version="1.1.0",
    lifespan=lifespan,
)

# 对超过 500 字节的 JS/CSS/JSON 响应自动启用 GZip 压缩（本地 ECharts 1MB -> ~300KB）
app.add_middleware(GZipMiddleware, minimum_size=500)


@app.middleware("http")
async def add_static_cache_headers(request: Request, call_next):
    bypass_token = None
    if request.headers.get("x-refresh") == "1" or request.query_params.get("fresh") == "1":
        bypass_token = set_cache_bypass(True)
    try:
        response = await call_next(request)
    finally:
        if bypass_token is not None:
            reset_cache_bypass(bypass_token)
    path = request.url.path
    if path.startswith("/static/vendor/"):
        response.headers["Cache-Control"] = "public, max-age=604800, immutable"
    elif path.startswith("/static/"):
        response.headers["Cache-Control"] = "public, max-age=60"
    return response


app.include_router(auth_router.router)
app.include_router(book_router.router)
app.include_router(borrow_router.router)
app.include_router(stats_router.router)


@app.get("/api/health", tags=["系统状态"])
def health_check() -> dict[str, Any]:
    now = time.monotonic()
    if (
        _health_cache["data"] is not None
        and _health_cache["backend"] == db.backend
        and (now - _health_cache["ts"]) < _HEALTH_CACHE_TTL
    ):
        return _health_cache["data"]
    try:
        db_info = db.ping()
        payload = {"status": "ok", "database": db_info}
        _health_cache["ts"] = now
        _health_cache["backend"] = db.backend
        _health_cache["data"] = payload
        return payload
    except Exception as exc:
        return {"status": "degraded", "error": str(exc)}


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_index() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))
