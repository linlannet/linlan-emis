"""HS256 JWT 签发/校验与权限依赖（对齐 JwtUtil + JwtAuthenticationFilter）。

claim 精确对齐 design.md 8.3 Q2，并补充可选 email：
sub / user_name / preferred_username / role_level / tenant_id / scope / iat / exp / email。
"""
from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

import jwt
from fastapi import Depends, Request

from .config import Settings, get_settings
from .context import Identity, get_identity
from .errors import AuthError, FederatedErrorCode, FederatedException, GeneralCode


class TokenError(Exception):
    """Token 缺失/签名无效/过期。"""


def create_token(
    *,
    user_id: int,
    user_name: str,
    role_level: int,
    tenant_id: int | None,
    scopes: list[str] | tuple[str, ...] | set[str] | None = None,
    settings: Settings | None = None,
    email: str | None = None,
) -> str:
    """签发平台 token（HS256，24h）。"""
    cfg = settings or get_settings()
    now = int(time.time())
    claims: dict[str, Any] = {
        "sub": str(user_id),
        "user_name": user_name,
        "preferred_username": user_name,
        "role_level": int(role_level),
        "iat": now,
        "exp": now + cfg.jwt_expiration_ms // 1000,
    }
    if tenant_id is not None:
        claims["tenant_id"] = int(tenant_id)
    if scopes:
        claims["scope"] = " ".join(scopes)
    if email and email.strip():
        claims["email"] = email
    return jwt.encode(claims, cfg.jwt_secret, algorithm="HS256")


def decode_token(token: str, settings: Settings | None = None) -> dict[str, Any]:
    """验签并解析 claim；失败抛 TokenError（由中间件转成未认证）。"""
    cfg = settings or get_settings()
    try:
        payload = jwt.decode(
            token,
            cfg.jwt_secret,
            algorithms=["HS256"],
            options={"verify_exp": True},
        )
    except jwt.PyJWTError as exc:
        raise TokenError("invalid or expired token") from exc
    return payload


def extract_bearer(request: Request, settings: Settings | None = None) -> str | None:
    """对齐 JwtAuthenticationFilter.extractToken（header + prefix）。"""
    cfg = settings or get_settings()
    header_value = request.headers.get(cfg.jwt_header)
    if header_value and header_value.startswith(cfg.jwt_prefix):
        return header_value[len(cfg.jwt_prefix) :]
    return None


def _as_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def identity_from_claims(claims: dict[str, Any] | None, request_id: str | None = None) -> Identity:
    """Java JwtAuthenticationFilter 的 claim → TenantContext 映射。"""
    if not claims:
        return Identity(request_id=request_id)
    return Identity(
        user_id=_as_int(claims.get("sub")),
        role_level=_as_int(claims.get("role_level")),
        tenant_id=_as_int(claims.get("tenant_id")),
        scope=claims.get("scope"),
        request_id=request_id,
    )


def get_current_identity() -> Identity:
    """受保护端点的基础依赖：未认证返回 401。"""
    identity = get_identity()
    if identity.user_id is None:
        raise AuthError(GeneralCode.UNAUTHORIZED, "未登录")
    return identity


def require_role(max_level: int) -> Callable[..., Identity]:
    """@RequiresRole(n)：要求 role_level <= n（0=主任 1=研究员 2=访客）。"""

    def dependency(identity: Identity = Depends(get_current_identity)) -> Identity:
        if identity.role_level is None or identity.role_level > max_level:
            raise AuthError(GeneralCode.FORBIDDEN, "权限不足")
        return identity

    return dependency


def require_scope(scope: str) -> Callable[..., Identity]:
    """@RequiresScope：缺失返回 40320 SCOPE_INSUFFICIENT。"""

    def dependency(identity: Identity = Depends(get_current_identity)) -> Identity:
        granted = set((identity.scope or "").split())
        if scope not in granted:
            raise FederatedException(FederatedErrorCode.SCOPE_INSUFFICIENT)
        return identity

    return dependency


def verify_password(raw_password: str, hashed_password: str) -> bool:
    """校验 BCrypt 哈希；兼容 Java `$2a$`/`$2b$`。"""
    import bcrypt

    try:
        return bcrypt.checkpw(raw_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def hash_password(raw_password: str) -> str:
    import bcrypt

    return bcrypt.hashpw(raw_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
