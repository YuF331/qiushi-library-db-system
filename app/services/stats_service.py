"""
查询统计分析服务模块
实现任务书「4. 查询统计模块」全部统计指标（多表连接、子查询、聚合函数、GROUP BY、条件聚合）：
- 图书统计：图书种类数、图书总册数、各类别数量、当前在借数量、可借数量、逾期未还数量
- 读者与借阅统计：读者借阅次数、借阅量排名、热门图书 Top 10、逾期读者名单及逾期明细、月度借阅趋势
性能优化：在 TiDB 模式下通过线程池并发执行 6 条只读聚合 SQL（复用持久连接池），将 6 次串行网络往返压缩为 1 次。
"""
from __future__ import annotations

import datetime as dt
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from app.cache import read_cache
from app.db import db

_STATS_EXECUTOR = ThreadPoolExecutor(max_workers=6, thread_name_prefix="tidb-stats")


def _query_overview(today_iso: str) -> dict[str, Any]:
    return (
        db.fetch_one(
            """
            SELECT
                COUNT(*) AS book_species_count,
                COALESCE(SUM(total_stock), 0) AS total_copies,
                COALESCE(SUM(available_stock), 0) AS available_copies,
                COALESCE(SUM(total_stock - available_stock), 0) AS borrowed_copies,
                (
                    SELECT COUNT(*)
                    FROM borrow_records
                    WHERE return_date IS NULL
                      AND (status = 'OVERDUE' OR due_date < %s)
                ) AS overdue_unreturned_count,
                (
                    SELECT COUNT(*)
                    FROM users u
                    INNER JOIN roles r ON u.role_id = r.role_id
                    WHERE r.role_code = 'READER'
                ) AS total_readers,
                (
                    SELECT COUNT(*) FROM borrow_records
                ) AS total_borrow_transactions
            FROM books
            """,
            (today_iso,),
        )
        or {}
    )


def _query_category_stats() -> list[dict[str, Any]]:
    return db.fetch_all(
        """
        SELECT
            c.category_id,
            c.category_code,
            c.category_name,
            COUNT(b.book_id) AS species_count,
            COALESCE(SUM(b.total_stock), 0) AS total_copies,
            COALESCE(SUM(b.available_stock), 0) AS available_copies,
            COALESCE(SUM(b.total_stock - b.available_stock), 0) AS borrowed_copies
        FROM book_categories c
        LEFT JOIN books b ON b.category_id = c.category_id
        GROUP BY c.category_id, c.category_code, c.category_name
        ORDER BY total_copies DESC, c.category_code ASC
        """
    )


def _query_hot_books() -> list[dict[str, Any]]:
    return db.fetch_all(
        """
        SELECT
            b.book_id,
            b.book_code,
            b.title,
            b.author,
            c.category_name,
            COUNT(br.record_id) AS borrow_times,
            b.available_stock,
            b.total_stock
        FROM books b
        INNER JOIN book_categories c ON b.category_id = c.category_id
        LEFT JOIN borrow_records br ON b.book_id = br.book_id
        GROUP BY b.book_id, b.book_code, b.title, b.author, c.category_name, b.available_stock, b.total_stock
        HAVING COUNT(br.record_id) > 0
        ORDER BY borrow_times DESC, b.book_code ASC
        LIMIT 10
        """
    )


def _query_reader_rankings(today_iso: str) -> list[dict[str, Any]]:
    return db.fetch_all(
        """
        SELECT
            u.user_id,
            u.card_no,
            u.real_name,
            u.department,
            COUNT(br.record_id) AS total_borrow_count,
            SUM(CASE WHEN br.record_id IS NOT NULL AND br.return_date IS NULL THEN 1 ELSE 0 END) AS active_borrow_count,
            SUM(CASE WHEN br.record_id IS NOT NULL AND br.return_date IS NULL
                      AND (br.status = 'OVERDUE' OR br.due_date < %s)
                     THEN 1 ELSE 0 END) AS overdue_count
        FROM users u
        INNER JOIN roles r ON u.role_id = r.role_id
        LEFT JOIN borrow_records br ON u.user_id = br.user_id
        WHERE r.role_code = 'READER'
        GROUP BY u.user_id, u.card_no, u.real_name, u.department
        ORDER BY total_borrow_count DESC, u.card_no ASC
        """,
        (today_iso,),
    )


def _query_overdue_details(today_iso: str) -> list[dict[str, Any]]:
    return db.fetch_all(
        """
        SELECT
            br.record_id,
            u.card_no,
            u.real_name AS reader_name,
            u.phone,
            u.department,
            b.book_code,
            b.title AS book_title,
            br.borrow_date,
            br.due_date,
            br.overdue_days
        FROM borrow_records br
        INNER JOIN users u ON br.user_id = u.user_id
        INNER JOIN books b ON br.book_id = b.book_id
        WHERE br.return_date IS NULL
          AND (br.status = 'OVERDUE' OR br.due_date < %s)
        ORDER BY br.due_date ASC
        """,
        (today_iso,),
    )


def _query_monthly_trend() -> list[dict[str, Any]]:
    return db.fetch_all(
        """
        SELECT
            SUBSTR(borrow_date, 1, 7) AS borrow_month,
            COUNT(*) AS borrow_count,
            SUM(CASE WHEN return_date IS NOT NULL THEN 1 ELSE 0 END) AS returned_count
        FROM borrow_records
        GROUP BY SUBSTR(borrow_date, 1, 7)
        ORDER BY borrow_month ASC
        """
    )


def get_dashboard_statistics() -> dict[str, Any]:
    today = dt.date.today()
    today_iso = today.isoformat()

    def _load() -> dict[str, Any]:
        if db.backend == "tidb":
            # TiDB 云端模式下并发执行 6 条独立只读统计 SQL，大幅降低页面等待时间
            f_overview = _STATS_EXECUTOR.submit(_query_overview, today_iso)
            f_cat = _STATS_EXECUTOR.submit(_query_category_stats)
            f_hot = _STATS_EXECUTOR.submit(_query_hot_books)
            f_rank = _STATS_EXECUTOR.submit(_query_reader_rankings, today_iso)
            f_overdue = _STATS_EXECUTOR.submit(_query_overdue_details, today_iso)
            f_trend = _STATS_EXECUTOR.submit(_query_monthly_trend)

            overview = f_overview.result()
            category_stats = f_cat.result()
            hot_books = f_hot.result()
            reader_rankings = f_rank.result()
            overdue_details = f_overdue.result()
            monthly_trend = f_trend.result()
        else:
            overview = _query_overview(today_iso)
            category_stats = _query_category_stats()
            hot_books = _query_hot_books()
            reader_rankings = _query_reader_rankings(today_iso)
            overdue_details = _query_overdue_details(today_iso)
            monthly_trend = _query_monthly_trend()

        for idx, item in enumerate(hot_books, start=1):
            item["rank"] = idx
        for idx, item in enumerate(reader_rankings, start=1):
            item["rank"] = idx
        for row in overdue_details:
            due = dt.date.fromisoformat(str(row["due_date"])[:10])
            row["overdue_days"] = max(0, (today - due).days, int(row["overdue_days"]))

        return {
            "overview": overview,
            "category_stats": category_stats,
            "hot_books": hot_books,
            "reader_rankings": reader_rankings,
            "overdue_details": overdue_details,
            "monthly_trend": monthly_trend,
        }

    return read_cache.get_or_load("dashboard", today_iso, _load)
