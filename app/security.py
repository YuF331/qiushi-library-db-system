"""
安全与权限控制模块
- 密码存储：采用 OWASP 推荐的 PBKDF2-HMAC-SHA256（260,000 次迭代 + 16 字节随机盐）
- 登录态校验：采用 HMAC-SHA256 签名的无状态 Bearer Token，防篡改且自动过期
- 角色权限（RBAC）：提供 FastAPI 依赖注入守卫，区分 SUPER_ADMIN / ADMIN / READER
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from typing import Any, Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import settings

PBKDF2_ITERATIONS = 260_000
bearer_scheme = HTTPBearer(auto_error=False)

_USER_CACHE_TTL = 15.0
_user_cache: dict[tuple[str, int], tuple[float, dict[str, Any]]] = {}
_user_cache_lock = threading.Lock()


def invalidate_user_cache(user_id: int | None = None) -> None:
    """在用户信息/角色/密码/状态变更或切换数据库配置时立即失效登录态缓存。"""
    with _user_cache_lock:
        if user_id is None:
            _user_cache.clear()
        else:
            for key in [k for k in _user_cache if k[1] == user_id]:
                _user_cache.pop(key, None)


def hash_password(plain_password: str) -> str:
    """生成带随机盐值的 PBKDF2-HMAC-SHA256 密码密文。"""
    if not plain_password or len(plain_password) < 6:
        raise ValueError("密码长度不得少于 6 位")
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        plain_password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    )
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${dk.hex()}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """使用常量时间比较校验明文密码与数据库密文是否匹配。"""
    try:
        algorithm, iter_str, salt, expected_hex = stored_hash.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            plain_password.encode("utf-8"),
            salt.encode("utf-8"),
            iterations,
        )
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_access_token(payload: dict[str, Any], expire_hours: int | None = None) -> str:
    """签发带过期时间的 HMAC-SHA256 访问令牌。"""
    now = int(time.time())
    ttl = (expire_hours or settings.token_expire_hours) * 3600
    body = {**payload, "iat": now, "exp": now + ttl}
    header_b64 = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode("utf-8"))
    body_b64 = _b64url_encode(json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{body_b64}".encode("ascii")
    sig = hmac.new(settings.app_secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{body_b64}.{_b64url_encode(sig)}"


def decode_access_token(token: str) -> dict[str, Any]:
    """校验签名与有效期并解析令牌载荷。"""
    try:
        header_b64, body_b64, sig_b64 = token.split(".", 2)
        signing_input = f"{header_b64}.{body_b64}".encode("ascii")
        expected_sig = hmac.new(
            settings.app_secret_key.encode("utf-8"),
            signing_input,
            hashlib.sha256,
        ).digest()
        if not hmac.compare_digest(_b64url_encode(expected_sig), sig_b64):
            raise ValueError("Invalid signature")
        payload = json.loads(_b64url_decode(body_b64).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            raise ValueError("Token expired")
        return payload
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录凭证无效或已过期，请重新登录",
        ) from exc


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any]:
    """解析并校验当前已登录用户（延迟查询数据库核验账号最新状态与角色）。"""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="请先登录系统",
        )
    claims = decode_access_token(credentials.credentials)
    from app.db import db

    uid = claims.get("user_id")
    cache_key = (db.backend, int(uid)) if uid is not None else None
    now = time.monotonic()
    if cache_key is not None:
        with _user_cache_lock:
            cached = _user_cache.get(cache_key)
            if cached and (now - cached[0]) < _USER_CACHE_TTL:
                user = dict(cached[1])
                if user["status"] != "ACTIVE":
                    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="该账号已被禁用")
                return user

    user = db.fetch_one(
        """
        SELECT u.user_id, u.username, u.real_name, u.gender, u.phone, u.email,
               u.card_no, u.department, u.max_borrow_count, u.status,
               r.role_id, r.role_code, r.role_name
        FROM users u
        INNER JOIN roles r ON u.role_id = r.role_id
        WHERE u.user_id = %s
        """,
        (uid,),
    )
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不存在")
    if cache_key is not None:
        with _user_cache_lock:
            _user_cache[cache_key] = (now, dict(user))
    if user["status"] != "ACTIVE":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="该账号已被禁用")
    return user


def require_roles(*allowed_roles: str) -> Callable[..., dict[str, Any]]:
    """生成基于角色的权限拦截依赖。"""
    allowed = set(allowed_roles)

    def _checker(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
        if current_user["role_code"] not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="权限不足：当前角色无权执行该操作",
            )
        return current_user

    return _checker
