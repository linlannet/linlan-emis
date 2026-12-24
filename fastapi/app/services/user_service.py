"""账号认证业务逻辑，对齐 Java UserService。"""
from __future__ import annotations

from datetime import datetime

from fastapi import Request
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..audit import LocalAuditEventType, auth_audit
from ..config import Settings
from ..errors import DomainError
from ..models import EmisUser, FederatedIdentity
from ..schemas import LoginRequest, LoginResponse, RegisterRequest, UserInfoResponse
from ..security import create_token, hash_password, verify_password

FEDERATED_PASSWORD_SENTINEL = "!"  # Java UserProvisioningService.FEDERATED_PASSWORD_SENTINEL


def _to_login(user: EmisUser, settings: Settings) -> LoginResponse:
    token = create_token(
        user_id=user.user_id,
        user_name=user.user_name,
        role_level=user.role_level,
        tenant_id=user.tenant_id,
        scopes=settings.scopes_for(user.role_level),
        settings=settings,
        email=user.email,
    )
    return LoginResponse(
        token=token,
        user_id=user.user_id,
        user_name=user.user_name,
        nick_name=user.nick_name,
        role_level=user.role_level,
        tenant_id=user.tenant_id,
    )


def _to_info(user: EmisUser) -> UserInfoResponse:
    return UserInfoResponse(
        user_id=user.user_id,
        tenant_id=user.tenant_id,
        role_level=user.role_level,
        user_name=user.user_name,
        nick_name=user.nick_name,
        email=user.email,
        phonenumber=user.phonenumber,
        status=user.status,
        login_ip=user.login_ip,
        login_date=user.login_date,
        created_at=user.created_at,
        remark=user.remark,
    )


def login(db: Session, payload: LoginRequest, *, request: Request, settings: Settings) -> LoginResponse:
    user = db.scalar(
        select(EmisUser).where(EmisUser.user_name == payload.user_name, EmisUser.del_flag == "0")
    )
    if user is None:
        auth_audit.failed(
            LocalAuditEventType.LOCAL_LOGIN_FAILED,
            subject=payload.user_name,
            extra="reason=unknown_user",
            request=request,
        )
        raise DomainError("用户名或密码错误")

    if user.status == "1":
        auth_audit.rejected(
            LocalAuditEventType.LOCAL_LOGIN_ACCOUNT_DISABLED,
            user_id=user.user_id,
            tenant_id=user.tenant_id,
            subject=user.user_name,
            extra="reason=account_disabled",
            request=request,
        )
        raise DomainError("账号已停用")

    if user.password == FEDERATED_PASSWORD_SENTINEL:
        auth_audit.rejected(
            LocalAuditEventType.LOCAL_LOGIN_PASSWORD_UNUSABLE,
            user_id=user.user_id,
            tenant_id=user.tenant_id,
            subject=user.user_name,
            extra="reason=federated_only_account",
            request=request,
        )
        raise DomainError("用户名或密码错误")

    if not verify_password(payload.password, user.password):
        auth_audit.failed(
            LocalAuditEventType.LOCAL_LOGIN_FAILED,
            user_id=user.user_id,
            tenant_id=user.tenant_id,
            subject=user.user_name,
            extra="reason=bad_password",
            request=request,
        )
        raise DomainError("用户名或密码错误")

    response = _to_login(user, settings)
    auth_audit.success(
        LocalAuditEventType.LOCAL_LOGIN_SUCCESS,
        user_id=user.user_id,
        tenant_id=user.tenant_id,
        subject=user.user_name,
        request=request,
    )
    return response


def register(db: Session, payload: RegisterRequest, *, request: Request, settings: Settings) -> LoginResponse:
    existing = db.scalar(
        select(EmisUser).where(EmisUser.user_name == payload.user_name, EmisUser.del_flag == "0")
    )
    if existing is not None:
        auth_audit.rejected(
            LocalAuditEventType.LOCAL_REGISTER_FAILED,
            subject=payload.user_name,
            extra="reason=user_name_taken",
            request=request,
        )
        raise DomainError("用户名已存在")

    user = EmisUser(
        user_name=payload.user_name,
        password=hash_password(payload.password),
        nick_name=payload.nick_name,
        email=payload.email,
        phonenumber=payload.phonenumber,
        # Java golden source：忽略请求 tenantId，落 provisioning 默认租户。
        tenant_id=settings.register_default_tenant_id,
        role_level=settings.register_default_role_level,
        status="0",
        del_flag="0",
        created_by="register",
        created_at=datetime.now(),
    )
    db.add(user)
    db.flush()

    response = _to_login(user, settings)
    auth_audit.success(
        LocalAuditEventType.LOCAL_REGISTER_SUCCESS,
        user_id=user.user_id,
        tenant_id=user.tenant_id,
        subject=user.user_name,
        request=request,
    )
    return response


def get_current_user_info(db: Session, user_id: int) -> UserInfoResponse:
    user = db.scalar(select(EmisUser).where(EmisUser.user_id == user_id, EmisUser.del_flag == "0"))
    if user is None:
        raise DomainError("用户不存在")
    return _to_info(user)


def soft_delete(db: Session, user_id: int, *, request: Request) -> int:
    now = datetime.now()
    rows = db.execute(
        update(EmisUser)
        .where(EmisUser.user_id == user_id, EmisUser.del_flag == "0")
        .values(del_flag="1", updated_at=now)
    ).rowcount

    if rows > 0:
        db.execute(
            update(FederatedIdentity)
            .where(FederatedIdentity.user_id == user_id, FederatedIdentity.status == "active")
            .values(status="unbound", active_flag=None, unbound_at=now, updated_at=now)
        )
        auth_audit.success(LocalAuditEventType.LOCAL_USER_DELETED, user_id=user_id, request=request)
    else:
        auth_audit.failed(
            LocalAuditEventType.LOCAL_USER_DELETE_FAILED,
            user_id=user_id,
            extra="reason=not_found_or_already_deleted",
            request=request,
        )
    return rows
