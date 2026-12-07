"""查询统计分析接口（面向管理员，提供图表与排行榜数据）。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.security import require_roles
from app.services import stats_service

router = APIRouter(prefix="/api/stats", tags=["查询统计分析"])


@router.get("/dashboard")
def dashboard_stats(
    _: dict[str, Any] = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
) -> dict[str, Any]:
    return stats_service.get_dashboard_statistics()
