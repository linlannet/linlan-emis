"""请求级身份上下文（ContextVar），对齐 Java TenantContext + JwtAuthenticationFilter。"""
from __future__ import annotations

from contextvars import ContextVar, Token
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Identity:
    user_id: int | None = None
    role_level: int | None = None
    tenant_id: int | None = None
    scope: str | None = None
    request_id: str | None = None


_current: ContextVar[Identity] = ContextVar("emis_current_identity", default=Identity())


def set_identity(
    *,
    user_id: int | None = None,
    role_level: int | None = None,
    tenant_id: int | None = None,
    scope: str | None = None,
    request_id: str | None = None,
) -> Token[Identity]:
    return _current.set(
        Identity(
            user_id=user_id,
            role_level=role_level,
            tenant_id=tenant_id,
            scope=scope,
            request_id=request_id,
        )
    )


def reset_identity(token: Token[Identity]) -> None:
    _current.reset(token)


def get_identity() -> Identity:
    return _current.get()


def clear() -> None:
    _current.set(Identity())


def get_request_id() -> str | None:
    return _current.get().request_id


def is_director() -> bool:
    return _current.get().role_level == 0
