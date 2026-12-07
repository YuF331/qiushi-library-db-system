"""图书信息管理、组合模糊查询与库存入库日志接口。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.security import get_current_user, require_roles
from app.services import book_service

router = APIRouter(prefix="/api", tags=["图书管理"])


class CategoryCreateRequest(BaseModel):
    category_code: str = Field(..., min_length=1, max_length=20)
    category_name: str = Field(..., min_length=1, max_length=60)
    description: str = Field("", max_length=255)


class BookPayload(BaseModel):
    book_code: str = Field(..., min_length=1, max_length=32)
    title: str = Field(..., min_length=1, max_length=200)
    isbn: str = Field(..., min_length=5, max_length=32)
    author: str = Field(..., min_length=1, max_length=120)
    publisher: str = Field(..., min_length=1, max_length=120)
    publish_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    category_id: int = Field(..., ge=1)
    price: float = Field(..., ge=0)
    total_stock: int = Field(..., ge=0)
    location: str = Field("", max_length=80)
    description: str = Field("")


class RestockRequest(BaseModel):
    quantity: int = Field(..., ge=1, le=1000)
    note: str = Field("", max_length=255)


@router.get("/categories")
def list_categories(_: dict[str, Any] = Depends(get_current_user)) -> list[dict[str, Any]]:
    return book_service.list_categories()


@router.post("/categories")
def create_category(
    body: CategoryCreateRequest,
    _: dict[str, Any] = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
) -> dict[str, Any]:
    return book_service.create_category(body.category_code, body.category_name, body.description)


@router.get("/books")
def search_books(
    book_code: str | None = Query(None),
    title: str | None = Query(None),
    isbn: str | None = Query(None),
    author: str | None = Query(None),
    publisher: str | None = Query(None),
    category_id: int | None = Query(None),
    only_available: bool = Query(False),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=100),
    _: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    return book_service.search_books(
        book_code=book_code,
        title=title,
        isbn=isbn,
        author=author,
        publisher=publisher,
        category_id=category_id,
        only_available=only_available,
        page=page,
        page_size=page_size,
    )


@router.get("/books/{book_id}")
def get_book(book_id: int, _: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    return book_service.get_book_by_id(book_id)


@router.post("/books")
def create_book(
    body: BookPayload,
    current_user: dict[str, Any] = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
) -> dict[str, Any]:
    return book_service.create_book(body.model_dump(), operator_id=current_user["user_id"])


@router.put("/books/{book_id}")
def update_book(
    book_id: int,
    body: BookPayload,
    current_user: dict[str, Any] = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
) -> dict[str, Any]:
    return book_service.update_book(book_id, body.model_dump(), operator_id=current_user["user_id"])


@router.post("/books/{book_id}/restock")
def restock_book(
    book_id: int,
    body: RestockRequest,
    current_user: dict[str, Any] = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
) -> dict[str, Any]:
    return book_service.restock_book(book_id, body.quantity, operator_id=current_user["user_id"], note=body.note)


@router.delete("/books/{book_id}")
def delete_book(
    book_id: int,
    _: dict[str, Any] = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
) -> dict[str, Any]:
    return book_service.delete_book(book_id)


@router.get("/inventory-logs")
def get_inventory_logs(
    book_id: int | None = Query(None),
    limit: int = Query(30, ge=1, le=200),
    _: dict[str, Any] = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
) -> list[dict[str, Any]]:
    return book_service.list_inventory_logs(book_id=book_id, limit=limit)
