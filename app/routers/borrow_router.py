"""图书借阅、归还、借阅记录检索与逾期提醒接口。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.security import get_current_user, require_roles
from app.services import borrow_service, scheduler_service

router = APIRouter(prefix="/api", tags=["借阅与提醒管理"])


class BorrowCreateRequest(BaseModel):
    card_no: str = Field(..., min_length=1, max_length=32)
    book_id: int = Field(..., ge=1)
    remark: str = Field("", max_length=255)


@router.get("/borrows/reader-lookup")
def reader_lookup(
    card_no: str = Query(..., min_length=1),
    _: dict[str, Any] = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
) -> dict[str, Any]:
    return borrow_service.lookup_reader_by_card(card_no)


@router.post("/borrows")
def borrow_book(
    body: BorrowCreateRequest,
    current_user: dict[str, Any] = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
) -> dict[str, Any]:
    return borrow_service.create_borrow(
        card_no=body.card_no,
        book_id=body.book_id,
        operator_id=current_user["user_id"],
        remark=body.remark,
    )


@router.post("/borrows/{record_id}/return")
def return_book(
    record_id: int,
    current_user: dict[str, Any] = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
) -> dict[str, Any]:
    return borrow_service.return_book(record_id=record_id, operator_id=current_user["user_id"])


@router.get("/borrows")
def list_borrows(
    card_no: str | None = Query(None),
    reader_name: str | None = Query(None),
    book_code: str | None = Query(None),
    book_title: str | None = Query(None),
    status: str | None = Query(None),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(15, ge=1, le=100),
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    return borrow_service.query_borrow_records(
        current_user=current_user,
        card_no=card_no,
        reader_name=reader_name,
        book_code=book_code,
        book_title=book_title,
        status_filter=status,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )


@router.get("/reminders")
def get_reminders(
    only_unread: bool = Query(False),
    current_user: dict[str, Any] = Depends(get_current_user),
) -> list[dict[str, Any]]:
    return borrow_service.list_reminders(current_user, only_unread=only_unread)


@router.post("/reminders/{reminder_id}/read")
def read_reminder(
    reminder_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    return borrow_service.mark_reminder_read(current_user, reminder_id)


@router.post("/scheduler/scan-overdue")
def manual_overdue_scan(
    _: dict[str, Any] = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
) -> dict[str, Any]:
    return scheduler_service.run_overdue_scan()
