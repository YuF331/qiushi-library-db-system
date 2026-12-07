"""
应用层定时任务服务模块（APScheduler）
设计背景（严格遵循任务书第 5 点 TiDB 兼容性说明）：
由于国产分布式数据库 TiDB 暂不支持传统数据库事件（CREATE EVENT），
本系统通过后端 APScheduler 后台调度器周期扫描 borrow_records 表，实现等效自动化业务处理：
1. 自动将超过应还日期且未归还的记录状态更新为 OVERDUE 并刷新 overdue_days；
2. 为已逾期及未来 7 天内即将到期的借阅记录自动生成 overdue_reminders 提醒（去重防重复推送）。
"""
from __future__ import annotations

import datetime as dt
import logging
from typing import Any

from apscheduler.schedulers.background import BackgroundScheduler

from app.config import settings
from app.db import DatabaseManager, db

logger = logging.getLogger(__name__)
_scheduler: BackgroundScheduler | None = None


def run_overdue_scan(manager: DatabaseManager | None = None, today_override: dt.date | None = None) -> dict[str, Any]:
    """执行一次全量逾期状态刷新与到期提醒生成任务（幂等、事务保护）。"""
    mgr = manager or db
    today = today_override or dt.date.today()
    soon_deadline = today + dt.timedelta(days=settings.reminder_advance_days)

    updated_overdue = 0
    created_reminders = 0

    with mgr.transaction() as tx:
        unreturned = tx.fetch_all(
            """
            SELECT br.record_id, br.user_id, br.book_id, br.due_date, br.status, br.overdue_days,
                   b.title AS book_title, b.book_code, u.real_name AS reader_name
            FROM borrow_records br
            INNER JOIN books b ON br.book_id = b.book_id
            INNER JOIN users u ON br.user_id = u.user_id
            WHERE br.return_date IS NULL
            """
        )
        # 一次性批量预取所有未读提醒，避免循环内 N+1 查库
        existing_rows = tx.fetch_all(
            "SELECT reminder_id, record_id, reminder_type, message FROM overdue_reminders WHERE is_read = 0"
        )
        existing_map: dict[tuple[int, str], dict[str, Any]] = {
            (int(r["record_id"]), str(r["reminder_type"])): r for r in existing_rows
        }

        for row in unreturned:
            due_date = dt.date.fromisoformat(str(row["due_date"])[:10])
            days_diff = (today - due_date).days
            rec_id = int(row["record_id"])

            if days_diff > 0:
                if row["status"] != "OVERDUE" or int(row.get("overdue_days") or 0) != days_diff:
                    tx.execute(
                        "UPDATE borrow_records SET status = 'OVERDUE', overdue_days = %s WHERE record_id = %s",
                        (days_diff, rec_id),
                    )
                updated_overdue += 1
                msg = (
                    f"【逾期提醒】您借阅的《{row['book_title']}》（{row['book_code']}）"
                    f"应还日期为 {due_date.isoformat()}，目前已逾期 {days_diff} 天，请尽快归还！"
                )
                existing = existing_map.get((rec_id, "OVERDUE"))
                if existing:
                    if existing["message"] != msg:
                        tx.execute(
                            "UPDATE overdue_reminders SET message = %s WHERE reminder_id = %s",
                            (msg, existing["reminder_id"]),
                        )
                else:
                    tx.execute(
                        """
                        INSERT INTO overdue_reminders (record_id, user_id, reminder_type, message, is_read)
                        VALUES (%s, %s, 'OVERDUE', %s, 0)
                        """,
                        (rec_id, row["user_id"], msg),
                    )
                    created_reminders += 1
            elif today <= due_date <= soon_deadline:
                remain_days = (due_date - today).days
                msg = (
                    f"【到期提醒】您借阅的《{row['book_title']}》（{row['book_code']}）"
                    f"将于 {due_date.isoformat()} 到期（剩余 {remain_days} 天），请注意按时归还。"
                )
                if (rec_id, "DUE_SOON") not in existing_map:
                    tx.execute(
                        """
                        INSERT INTO overdue_reminders (record_id, user_id, reminder_type, message, is_read)
                        VALUES (%s, %s, 'DUE_SOON', %s, 0)
                        """,
                        (rec_id, row["user_id"], msg),
                    )
                    created_reminders += 1

    return {
        "scan_date": today.isoformat(),
        "updated_overdue_records": updated_overdue,
        "new_reminders_created": created_reminders,
        "message": f"定时巡检完成：刷新 {updated_overdue} 条逾期记录，新生成 {created_reminders} 条提醒",
    }


def start_scheduler() -> None:
    global _scheduler
    if _scheduler and _scheduler.running:
        return
    _scheduler = BackgroundScheduler()
    _scheduler.add_job(
        _safe_scheduled_job,
        trigger="interval",
        minutes=max(1, settings.scheduler_interval_minutes),
        id="library_overdue_scan_job",
        replace_existing=True,
    )
    _scheduler.start()
    logger.info("APScheduler 逾期提醒定时任务已启动（周期：%s 分钟）", settings.scheduler_interval_minutes)


def _safe_scheduled_job() -> None:
    try:
        run_overdue_scan(db)
    except Exception as exc:
        logger.warning("定时逾期扫描任务执行异常（如数据库尚未初始化）: %s", exc)


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        _scheduler = None
