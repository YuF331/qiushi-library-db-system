"""用户认证、个人中心与角色权限管理接口。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.security import get_current_user, require_roles
from app.services import auth_service

router = APIRouter(prefix="/api", tags=["用户与权限管理"])


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=50)
    password: str = Field(..., min_length=1, max_length=128)


class ChangePasswordRequest(BaseModel):
    old_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=6, max_length=128)


class ProfileUpdateRequest(BaseModel):
    real_name: str = Field(..., min_length=1, max_length=60)
    gender: str = Field("保密")
    phone: str | None = Field(None, max_length=20)
    email: str | None = Field(None, max_length=100)
    department: str | None = Field("", max_length=100)


class UserCreateRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=6, max_length=128)
    role_code: str = Field("READER")
    real_name: str = Field(..., min_length=1, max_length=60)
    gender: str = Field("保密")
    phone: str | None = None
    email: str | None = None
    card_no: str | None = None
    department: str | None = ""
    max_borrow_count: int = Field(8, ge=1, le=30)


class UserUpdateRequest(BaseModel):
    role_code: str | None = None
    real_name: str | None = None
    gender: str | None = None
    phone: str | None = None
    email: str | None = None
    card_no: str | None = None
    department: str | None = None
    max_borrow_count: int | None = Field(None, ge=1, le=30)
    status: str | None = None
    unlock: bool = False
    new_password: str | None = Field(None, min_length=6, max_length=128)


@router.post("/auth/login")
def login(body: LoginRequest) -> dict[str, Any]:
    return auth_service.login_user(body.username, body.password)


@router.get("/auth/me")
def get_me(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    return current_user


@router.put("/auth/profile")
def update_profile(
    body: ProfileUpdateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    return auth_service.update_own_profile(
        current_user["user_id"],
        body.real_name,
        body.gender,
        body.phone,
        body.email,
        body.department,
    )


@router.post("/auth/change-password")
def change_password(
    body: ChangePasswordRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    return auth_service.change_own_password(current_user["user_id"], body.old_password, body.new_password)


@router.get("/roles")
def list_roles(_: dict[str, Any] = Depends(require_roles("SUPER_ADMIN", "ADMIN"))) -> list[dict[str, Any]]:
    return auth_service.list_roles()


@router.get("/users")
def list_users(
    role_code: str | None = Query(None),
    keyword: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(15, ge=1, le=100),
    current_user: dict[str, Any] = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
) -> dict[str, Any]:
    return auth_service.list_users(current_user, role_code=role_code, keyword=keyword, page=page, page_size=page_size)


@router.post("/users")
def create_user(
    body: UserCreateRequest,
    current_user: dict[str, Any] = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
) -> dict[str, Any]:
    return auth_service.create_user(current_user, body.model_dump())


@router.put("/users/{user_id}")
def update_user(
    user_id: int,
    body: UserUpdateRequest,
    current_user: dict[str, Any] = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
) -> dict[str, Any]:
    return auth_service.update_user(current_user, user_id, body.model_dump(exclude_unset=True))


@router.delete("/users/{user_id}")
def delete_user(
    user_id: int,
    current_user: dict[str, Any] = Depends(require_roles("SUPER_ADMIN", "ADMIN")),
) -> dict[str, Any]:
    return auth_service.delete_user(current_user, user_id)
