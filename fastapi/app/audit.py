"""本地账号审计写入 emis_auth_audit（对齐 Java AuthAuditService）。

任何审计失败只记录 WARN，不阻断主流程；subject 仅写掩码。
"""
from __future__ import annotations

import logging
from datetime import datetime
from enum import StrEnum

from fastapi import Request

from .config import get_settings
from .context import get_request_id
from .database import get_session_factory
from .masking import mask_subject, truncate
from .models import AuthAudit, FederatedAudit
from .ratelimit import client_ip

log = logging.getLogger("emis.audit")


class LocalAuditEventType(StrEnum):
    LOCAL_LOGIN_SUCCESS = "LOCAL_LOGIN_SUCCESS"
    LOCAL_LOGIN_FAILED = "LOCAL_LOGIN_FAILED"
    LOCAL_LOGIN_ACCOUNT_DISABLED = "LOCAL_LOGIN_ACCOUNT_DISABLED"
    LOCAL_LOGIN_PASSWORD_UNUSABLE = "LOCAL_LOGIN_PASSWORD_UNUSABLE"
    LOCAL_REGISTER_SUCCESS = "LOCAL_REGISTER_SUCCESS"
    LOCAL_REGISTER_FAILED = "LOCAL_REGISTER_FAILED"
    LOCAL_USER_DELETED = "LOCAL_USER_DELETED"
    LOCAL_USER_DELETE_FAILED = "LOCAL_USER_DELETE_FAILED"
    SCOPE_DOWNGRADED = "SCOPE_DOWNGRADED"
    CLIENT_TOKEN_ISSUED = "CLIENT_TOKEN_ISSUED"
    CLIENT_TOKEN_DENIED = "CLIENT_TOKEN_DENIED"
    CLIENT_TOKEN_REVOKED = "CLIENT_TOKEN_REVOKED"


class FederatedAuditEventType(StrEnum):
    LOGIN_SUCCESS = "LOGIN_SUCCESS"
    LOGIN_FAILED = "LOGIN_FAILED"
    LOGIN_CANCELLED = "LOGIN_CANCELLED"
    STATE_INVALID = "STATE_INVALID"
    CODE_INVALID = "CODE_INVALID"
    CODE_REPLAY = "CODE_REPLAY"
    SUBJECT_MISSING = "SUBJECT_MISSING"
    UNIONID_MISSING = "UNIONID_MISSING"
    PROVIDER_ERROR = "PROVIDER_ERROR"
    PROVIDER_TIMEOUT = "PROVIDER_TIMEOUT"
    PROVIDER_DISABLED = "PROVIDER_DISABLED"
    CONFIG_MISSING = "CONFIG_MISSING"
    APP_CREDENTIAL_INVALID = "APP_CREDENTIAL_INVALID"
    RATE_LIMITED = "RATE_LIMITED"
    EMAIL_CONFLICT = "EMAIL_CONFLICT"
    EMAIL_CHECK_SKIPPED = "EMAIL_CHECK_SKIPPED"
    ACCOUNT_DISABLED = "ACCOUNT_DISABLED"
    REBIND_REQUIRED = "REBIND_REQUIRED"
    PROVISION_SUCCESS = "PROVISION_SUCCESS"
    PROVISION_FAILED = "PROVISION_FAILED"
    BIND_SUCCESS = "BIND_SUCCESS"
    BIND_CONFLICT = "BIND_CONFLICT"
    UNBIND_SUCCESS = "UNBIND_SUCCESS"
    UNBIND_LAST_METHOD = "UNBIND_LAST_METHOD"
    BIND_INVALIDATED = "BIND_INVALIDATED"
    EXPERIENCE_TENANT_UNAVAILABLE = "EXPERIENCE_TENANT_UNAVAILABLE"
    TOKEN_ISSUE_FAILED = "TOKEN_ISSUE_FAILED"


class AuthAuditService:
    def record(
        self,
        event_type: LocalAuditEventType,
        result: str,
        *,
        error_code: str | None = None,
        user_id: int | None = None,
        tenant_id: int | None = None,
        subject: str | None = None,
        extra: str | None = None,
        request: Request | None = None,
        request_id: str | None = None,
    ) -> None:
        if not get_settings().audit_enabled:
            return

        rid = request_id or get_request_id()
        client_addr = client_ip(request) if request is not None else None
        user_agent = None
        if request is not None:
            user_agent = truncate(request.headers.get("user-agent"), 255)

        row = AuthAudit(
            event_time=datetime.now(),
            event_type=event_type.value,
            event_result=result,
            error_code=error_code,
            request_id=rid,
            subject_type="user",
            user_id=user_id,
            tenant_id=tenant_id,
            client_id=None,
            client_ip=client_addr,
            user_agent=user_agent,
            subject_mask=mask_subject(subject),
            extra_info=truncate(extra, 1000),
        )
        try:
            with get_session_factory()() as db:
                db.add(row)
                db.commit()
        except Exception:
            log.warning("auth audit insert failed type=%s result=%s", event_type.value, result, exc_info=True)

        log.info(
            "auth event=%s result=%s uid=%s tid=%s req=%s",
            event_type.value,
            result,
            user_id,
            tenant_id,
            rid,
        )

    def success(
        self,
        event_type: LocalAuditEventType,
        *,
        user_id: int | None = None,
        tenant_id: int | None = None,
        subject: str | None = None,
        request: Request | None = None,
    ) -> None:
        self.record(event_type, "success", user_id=user_id, tenant_id=tenant_id, subject=subject, request=request)

    def rejected(
        self,
        event_type: LocalAuditEventType,
        *,
        user_id: int | None = None,
        tenant_id: int | None = None,
        subject: str | None = None,
        extra: str | None = None,
        request: Request | None = None,
    ) -> None:
        self.record(
            event_type, "rejected", user_id=user_id, tenant_id=tenant_id,
            subject=subject, extra=extra, request=request,
        )

    def failed(
        self,
        event_type: LocalAuditEventType,
        *,
        user_id: int | None = None,
        tenant_id: int | None = None,
        subject: str | None = None,
        extra: str | None = None,
        request: Request | None = None,
    ) -> None:
        self.record(
            event_type, "failure", user_id=user_id, tenant_id=tenant_id,
            subject=subject, extra=extra, request=request,
        )


class FederatedAuditService:
    """联合登录审计写入 emis_federated_audit（成功/失败均记录，失败不阻断）。"""

    def record(
        self,
        event_type: FederatedAuditEventType,
        provider: str | None,
        result: str,
        *,
        error_code: int | str | None = None,
        user_id: int | None = None,
        tenant_id: int | None = None,
        subject: str | None = None,
        extra: str | None = None,
        request: Request | None = None,
        request_id: str | None = None,
    ) -> None:
        if not get_settings().audit_enabled:
            return

        client_addr = client_ip(request) if request is not None else None
        user_agent = truncate(request.headers.get("user-agent"), 255) if request is not None else None
        row = FederatedAudit(
            event_time=datetime.now(),
            provider=provider,
            event_type=event_type.value,
            event_result=result,
            error_code=None if error_code is None else str(error_code),
            request_id=request_id or get_request_id(),
            user_id=user_id,
            tenant_id=tenant_id,
            client_ip=client_addr,
            user_agent=user_agent,
            subject_mask=mask_subject(subject),
            extra_info=truncate(extra, 1000),
        )
        try:
            with get_session_factory()() as db:
                db.add(row)
                db.commit()
        except Exception:
            log.warning(
                "federated audit insert failed type=%s provider=%s",
                event_type.value,
                provider,
                exc_info=True,
            )

    def success(
        self,
        event_type: FederatedAuditEventType,
        provider: str | None,
        *,
        user_id: int | None = None,
        tenant_id: int | None = None,
        subject: str | None = None,
        request: Request | None = None,
    ) -> None:
        self.record(
            event_type, provider, "success",
            user_id=user_id, tenant_id=tenant_id, subject=subject, request=request,
        )

    def reject(
        self,
        event_type: FederatedAuditEventType,
        provider: str | None,
        *,
        error_code: int | None = None,
        request: Request | None = None,
    ) -> None:
        self.record(event_type, provider, "rejected", error_code=error_code, request=request)


auth_audit = AuthAuditService()
federated_audit = FederatedAuditService()
