"""
真实 TiDB 数据库连通性、表数据量、04_analytics_queries.sql 统计集与 EXPLAIN 索引命中校验脚本。
"""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.db import db
from app.services.stats_service import get_dashboard_statistics


def main() -> None:
    print("1. PING:", db.ping())

    tables = [
        "roles",
        "users",
        "book_categories",
        "books",
        "borrow_records",
        "inventory_logs",
        "overdue_reminders",
    ]
    counts = {t: db.fetch_one(f"SELECT COUNT(*) AS c FROM {t}")["c"] for t in tables}
    print("2. TABLE COUNTS:", counts)

    sql_text = (PROJECT_ROOT / "sql" / "04_analytics_queries.sql").read_text(encoding="utf-8")
    cleaned = "\n".join(l for l in sql_text.splitlines() if not l.strip().startswith("--"))
    stmts = [s.strip() for s in cleaned.split(";") if s.strip() and not s.strip().upper().startswith("USE ")]
    results = []
    for idx, stmt in enumerate(stmts, start=1):
        rows = db.fetch_all(stmt)
        results.append((f"Q{idx}", len(rows)))
    print("3. 04_analytics_queries.sql EXECUTION:", results)

    exp = db.fetch_all(
        "EXPLAIN SELECT record_id, user_id, book_id, due_date "
        "FROM borrow_records WHERE status = 'OVERDUE' AND due_date < CURRENT_DATE()"
    )
    print("4. EXPLAIN PLAN (idx_borrow_status_due check):")
    for row in exp:
        print("  ", row.get("id"), "|", row.get("access object"), "|", row.get("operator info"))

    dash = get_dashboard_statistics()
    print("5. DASHBOARD OVERVIEW:", dash["overview"])


if __name__ == "__main__":
    main()
