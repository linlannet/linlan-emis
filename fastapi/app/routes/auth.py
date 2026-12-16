"""账号认证 4 端点（对齐 AuthController + UserController.delete）。

1. POST /api/auth/login
2. POST /api/auth/register
3. GET  /api/auth/me
4. DELETE /api/auth/user/{id}
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..context import Identity
from ..database import get_db
from ..ratelimit import enforce_local_login, enforce_register
from ..schemas import (
    LoginRequest,
    LoginResponse,
    RegisterRequest,
    Result,
    UserInfoResponse,
)
from ..security import require_role
from ..services import user_service

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post(
    "/login",
    response_model=Result[LoginResponse],
    response_model_exclude_none=True,
    dependencies=[Depends(enforce_local_login)],
)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> object:
    settings: Settings = get_settings()
    data = user_service.login(db, payload, request=request, settings=settings)
    return Result.ok(data).to_response()


@router.post(
    "/register",
    response_model=Result[LoginResponse],
    response_model_exclude_none=True,
    dependencies=[Depends(enforce_register)],
)
def register(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> object:
    settings: Settings = get_settings()
    data = user_service.register(db, payload, request=request, settings=settings)
    db.commit()
    return Result.ok(data).to_response()


@router.get(
    "/me",
    response_model=Result[UserInfoResponse],
    response_model_exclude_none=True,
)
def me(
    identity: Identity = Depends(require_role(2)),
    db: Session = Depends(get_db),
) -> object:
    assert identity.user_id is not None
    data = user_service.get_current_user_info(db, identity.user_id)
    return Result.ok(data).to_response()


@router.delete(
    "/user/{user_id}",
    response_model=Result[int],
    response_model_exclude_none=True,
)
def delete_user(
    user_id: int,
    request: Request,
    _identity: Identity = Depends(require_role(0)),
    db: Session = Depends(get_db),
) -> object:
    deleted = user_service.soft_delete(db, user_id, request=request)
    db.commit()
    return Result.ok(deleted, message=f"删除{deleted}条记录").to_response()
