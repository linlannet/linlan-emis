"""联合登录业务编排（对齐 FederatedLoginService / IdentityResolver /
FederatedIdentityService / UserProvisioningService）。

绑定目标 user_id 只从会话身份（ContextVar）传入，绝不读请求参数/Header。
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import quote

from fastapi import Request
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..audit import FederatedAuditEventType, federated_audit
from ..config import Settings
from ..errors import FederatedErrorCode, FederatedException, FederatedNotFoundException
from ..models import EmisTenant, EmisUser, FederatedIdentity
from ..providers import ExternalIdentity, get_provider
from ..ratelimit import enforce_callback
from ..redirect_whitelist import resolve as resolve_redirect
from ..schemas import BindResult, BindingView, LoginResponse
from ..security import create_token
from ..state import used_code_cache, verify_cookie
from .user_service import FEDERATED_PASSWORD_SENTINEL

_FAILURE_AUDIT: dict[int, FederatedAuditEventType] = {
    40110: FederatedAuditEventType.LOGIN_CANCELLED,
    40111: FederatedAuditEventType.STATE_INVALID,
    40112: FederatedAuditEventType.CODE_INVALID,
    40113: FederatedAuditEventType.SUBJECT_MISSING,
    40114: FederatedAuditEventType.APP_CREDENTIAL_INVALID,
    40115: FederatedAuditEventType.UNIONID_MISSING,
    40310: FederatedAuditEventType.REBIND_REQUIRED,
    40311: FederatedAuditEventType.ACCOUNT_DISABLED,
    40312: FederatedAuditEventType.BIND_CONFLICT,
    40313: FederatedAuditEventType.UNBIND_LAST_METHOD,
    40314: FederatedAuditEventType.EXPERIENCE_TENANT_UNAVAILABLE,
    40910: FederatedAuditEventType.EMAIL_CONFLICT,
    42900: FederatedAuditEventType.RATE_LIMITED,
    50300: FederatedAuditEventType.CONFIG_MISSING,
}


def _truncate(value: str | None, limit: int) -> str | None:
    return value if value is None or len(value) <= limit else value[:limit]


def with_token_fragment(target: str, token: str) -> str:
    """把 token 放进重定向目标 fragment：不随请求发往服务器，也不进访问日志。"""
    separator = "&" if "#" in target else "#"
    return f"{target}{separator}access_token={quote(token, safe='')}"


def _time_string(value: datetime | None) -> str | None:
    return value.strftime("%Y-%m-%dT%H:%M:%S") if value else None


def _issue_login(user: EmisUser, settings: Settings) -> LoginResponse:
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


def _active_binding_by_subject(db: Session, provider: str, subject: str) -> FederatedIdentity | None:
    return db.scalar(
        select(FederatedIdentity).where(
            FederatedIdentity.provider == provider,
            FederatedIdentity.provider_subject == subject,
            FederatedIdentity.status == "active",
        )
    )


def _usable_user(db: Session, user_id: int, provider: str, *, include_deleted: bool = False) -> EmisUser:
    stmt = select(EmisUser).where(EmisUser.user_id == user_id)
    if not include_deleted:
        stmt = stmt.where(EmisUser.del_flag == "0")
    user = db.scalar(stmt)
    if user is None or user.del_flag != "0" or user.status != "0":
        federated_audit.reject(FederatedAuditEventType.ACCOUNT_DISABLED, provider)
        raise FederatedException(FederatedErrorCode.ACCOUNT_DISABLED)
    return user


def resolve_identity(
    db: Session,
    identity: ExternalIdentity,
    settings: Settings,
) -> tuple[str, EmisUser | None, FederatedIdentity | None]:
    """① active 绑定 → ② 历史解绑 → ③ 邮箱/手机冲突 → ④ 开户开关 → ⑤ 开户。"""
    if identity.provider == "wechat" and not (identity.subject or "").strip():
        federated_audit.reject(FederatedAuditEventType.UNIONID_MISSING, "wechat")
        raise FederatedException(FederatedErrorCode.UNIONID_MISSING)
    if not (identity.subject or "").strip():
        federated_audit.reject(FederatedAuditEventType.SUBJECT_MISSING, identity.provider)
        raise FederatedException(FederatedErrorCode.SUBJECT_MISSING)

    active = _active_binding_by_subject(db, identity.provider, identity.subject)
    if active is not None:
        user = _usable_user(db, active.user_id, identity.provider, include_deleted=True)
        return ("LOGIN", user, active)

    historic = db.scalar(
        select(func.count())
        .select_from(FederatedIdentity)
        .where(
            FederatedIdentity.provider == identity.provider,
            FederatedIdentity.provider_subject == identity.subject,
            FederatedIdentity.status.in_(["unbound", "invalid"]),
        )
    )
    if historic and historic > 0:
        federated_audit.reject(FederatedAuditEventType.REBIND_REQUIRED, identity.provider)
        raise FederatedException(FederatedErrorCode.REBIND_REQUIRED)

    email = (identity.verified_email or "").strip().lower() or None
    if email:
        count = db.scalar(
            select(func.count())
            .select_from(EmisUser)
            .where(EmisUser.del_flag == "0", func.lower(EmisUser.email) == email)
        )
        if count and count > 0:
            federated_audit.reject(FederatedAuditEventType.EMAIL_CONFLICT, identity.provider)
            raise FederatedException(FederatedErrorCode.EMAIL_CONFLICT)

    phone = (identity.phone or "").strip() or None
    if phone:
        count = db.scalar(
            select(func.count())
            .select_from(EmisUser)
            .where(EmisUser.del_flag == "0", EmisUser.phonenumber == phone)
        )
        if count and count > 0:
            federated_audit.reject(FederatedAuditEventType.EMAIL_CONFLICT, identity.provider)
            raise FederatedException(FederatedErrorCode.EMAIL_CONFLICT)

    if not settings.fed_provisioning_enabled:
        federated_audit.reject(FederatedAuditEventType.REBIND_REQUIRED, identity.provider)
        raise FederatedException(FederatedErrorCode.REBIND_REQUIRED)
    return ("PROVISION", None, None)


def _generate_user_name(db: Session, provider: str, subject: str) -> str:
    if provider == "github":
        base = f"gh_{subject}"
    else:
        base = "wx_" + hashlib.sha256(subject.encode("utf-8")).hexdigest()[:12]
    base = base[:64]
    for suffix in range(1, 6):
        candidate = base if suffix == 1 else f"{base}_{suffix}"
        candidate = candidate[:64]
        count = db.scalar(
            select(func.count()).select_from(EmisUser).where(EmisUser.user_name == candidate)
        )
        if not count:
            return candidate
    raise FederatedException(FederatedErrorCode.PROVIDER_ERROR)


def provision(db: Session, identity: ExternalIdentity, settings: Settings) -> EmisUser:
    if _active_binding_by_subject(db, identity.provider, identity.subject) is not None:
        federated_audit.reject(FederatedAuditEventType.BIND_CONFLICT, identity.provider)
        raise FederatedException(FederatedErrorCode.BIND_CONFLICT)

    tenant = db.scalar(
        select(EmisTenant).where(
            EmisTenant.tenant_id == settings.fed_provisioning_default_tenant_id,
            EmisTenant.status == "0",
        )
    )
    if tenant is None:
        federated_audit.reject(FederatedAuditEventType.EXPERIENCE_TENANT_UNAVAILABLE, identity.provider)
        raise FederatedException(FederatedErrorCode.EXPERIENCE_TENANT_UNAVAILABLE)

    now = datetime.now()
    user = EmisUser(
        tenant_id=tenant.tenant_id,
        role_level=settings.fed_provisioning_default_role_level,
        user_name=_generate_user_name(db, identity.provider, identity.subject),
        nick_name=_truncate(identity.display_name, 64),
        avatar_url=_truncate(identity.avatar_url, 255),
        password=FEDERATED_PASSWORD_SENTINEL,
        status="0",
        del_flag="0",
        created_by=f"federated:{identity.provider}",
        created_at=now,
    )
    db.add(user)
    db.flush()

    db.add(
        FederatedIdentity(
            user_id=user.user_id,
            tenant_id=user.tenant_id,
            provider=identity.provider,
            provider_subject=identity.subject,
            open_id=identity.open_id,
            display_name=_truncate(identity.display_name, 128),
            avatar_url=_truncate(identity.avatar_url, 512),
            status="active",
            active_flag="Y",
            bound_at=now,
            login_count=0,
            created_at=now,
        )
    )
    db.flush()
    federated_audit.success(
        FederatedAuditEventType.PROVISION_SUCCESS,
        identity.provider,
        user_id=user.user_id,
        tenant_id=user.tenant_id,
        subject=identity.subject,
    )
    return user


def touch_login(db: Session, binding: FederatedIdentity, identity: ExternalIdentity) -> EmisUser:
    now = datetime.now()
    db.execute(
        update(FederatedIdentity)
        .where(FederatedIdentity.binding_id == binding.binding_id)
        .values(
            last_login_at=now,
            login_count=FederatedIdentity.login_count + 1,
            open_id=func.coalesce(identity.open_id, FederatedIdentity.open_id),
            updated_at=now,
        )
    )
    user = db.scalar(select(EmisUser).where(EmisUser.user_id == binding.user_id))
    if user is not None:
        profile: dict[str, object] = {}
        if not user.nick_name and identity.display_name:
            profile["nick_name"] = _truncate(identity.display_name, 64)
        if not user.avatar_url and identity.avatar_url:
            profile["avatar_url"] = _truncate(identity.avatar_url, 255)
        if profile:
            profile["updated_at"] = now
            db.execute(update(EmisUser).where(EmisUser.user_id == user.user_id).values(**profile))
    refreshed = db.scalar(select(EmisUser).where(EmisUser.user_id == binding.user_id))
    assert refreshed is not None
    return refreshed


def bind(db: Session, session_user_id: int, identity: ExternalIdentity) -> BindResult:
    user = _usable_user(db, session_user_id, identity.provider, include_deleted=True)
    if _active_binding_by_subject(db, identity.provider, identity.subject) is not None:
        federated_audit.reject(FederatedAuditEventType.BIND_CONFLICT, identity.provider)
        raise FederatedException(FederatedErrorCode.BIND_CONFLICT)
    same_user = db.scalar(
        select(FederatedIdentity).where(
            FederatedIdentity.user_id == session_user_id,
            FederatedIdentity.provider == identity.provider,
            FederatedIdentity.status == "active",
        )
    )
    if same_user is not None:
        federated_audit.reject(FederatedAuditEventType.BIND_CONFLICT, identity.provider)
        raise FederatedException(FederatedErrorCode.BIND_CONFLICT)

    now = datetime.now()
    db.add(
        FederatedIdentity(
            user_id=session_user_id,
            tenant_id=user.tenant_id,
            provider=identity.provider,
            provider_subject=identity.subject,
            open_id=identity.open_id,
            display_name=_truncate(identity.display_name, 128),
            avatar_url=_truncate(identity.avatar_url, 512),
            status="active",
            active_flag="Y",
            bound_at=now,
            login_count=0,
            created_at=now,
        )
    )
    db.flush()
    federated_audit.success(
        FederatedAuditEventType.BIND_SUCCESS,
        identity.provider,
        user_id=session_user_id,
        tenant_id=user.tenant_id,
        subject=identity.subject,
    )
    from ..masking import mask_subject

    return BindResult(
        provider=identity.provider,
        provider_subject_masked=mask_subject(identity.subject) or "***",
        bound_at_or_unbound_at=_time_string(now) or "",
    )


def unbind(db: Session, session_user_id: int, binding_id: int) -> BindResult:
    binding = db.scalar(
        select(FederatedIdentity).where(FederatedIdentity.binding_id == binding_id)
    )
    if (
        binding is None
        or binding.user_id != session_user_id
        or binding.status != "active"
    ):
        raise FederatedNotFoundException()

    user = _usable_user(db, session_user_id, binding.provider, include_deleted=True)
    now = datetime.now()
    has_local_password = bool(user.password) and user.password != FEDERATED_PASSWORD_SENTINEL
    active_count = db.scalar(
        select(func.count())
        .select_from(FederatedIdentity)
        .where(
            FederatedIdentity.user_id == session_user_id,
            FederatedIdentity.status == "active",
        )
    )
    if not has_local_password and active_count == 1:
        federated_audit.reject(FederatedAuditEventType.UNBIND_LAST_METHOD, binding.provider)
        raise FederatedException(FederatedErrorCode.UNBIND_LAST_METHOD)

    db.execute(
        update(FederatedIdentity)
        .where(
            FederatedIdentity.binding_id == binding_id,
            FederatedIdentity.user_id == session_user_id,
            FederatedIdentity.status == "active",
        )
        .values(status="unbound", active_flag=None, unbound_at=now, updated_at=now)
    )
    federated_audit.success(
        FederatedAuditEventType.UNBIND_SUCCESS,
        binding.provider,
        user_id=session_user_id,
        tenant_id=user.tenant_id,
        subject=binding.provider_subject,
    )
    from ..masking import mask_subject

    return BindResult(
        provider=binding.provider,
        provider_subject_masked=mask_subject(binding.provider_subject) or "***",
        bound_at_or_unbound_at=_time_string(now) or "",
    )


def list_bindings(db: Session, user_id: int) -> list[BindingView]:
    from ..masking import mask_subject

    rows = db.scalars(
        select(FederatedIdentity)
        .where(
            FederatedIdentity.user_id == user_id,
            FederatedIdentity.status == "active",
        )
        .order_by(FederatedIdentity.bound_at.asc())
    ).all()
    return [
        BindingView(
            binding_id=row.binding_id,
            provider=row.provider,
            subject_masked=mask_subject(row.provider_subject) or "***",
            display_name=row.display_name,
            avatar_url=row.avatar_url,
            status=row.status,
            bound_at=_time_string(row.bound_at),
            last_login_at=_time_string(row.last_login_at),
        )
        for row in rows
    ]


@dataclass(frozen=True)
class CallbackResult:
    redirect: bool
    payload: LoginResponse | BindResult | None = None
    redirect_target: str | None = None


def handle_callback(
    *,
    provider_code: str,
    code: str | None,
    state_value: str | None,
    error: str | None,
    request: Request,
    db: Session,
    settings: Settings,
) -> CallbackResult:
    """回调主流程：限流 → state → Cookie → error → code → exchange → 去重 → 身份 → 签发/绑定 → 审计。"""
    try:
        enforce_callback(request)

        provider = get_provider(provider_code)
        if provider is None:
            raise FederatedNotFoundException()
        if not provider.enabled():
            raise FederatedException(FederatedErrorCode.NOT_CONFIGURED, "该登录方式已停用")

        from ..providers.github import map_callback_error
        from ..state import state_store

        federated_state = state_store.consume(state_value)
        if federated_state is None or provider_code != federated_state.provider:
            raise FederatedException(FederatedErrorCode.STATE_INVALID)
        if not verify_cookie(request, federated_state.state):
            raise FederatedException(FederatedErrorCode.STATE_INVALID)

        if error and error.strip():
            raise map_callback_error(error)
        if not code or not code.strip():
            raise FederatedException(FederatedErrorCode.CODE_INVALID)
        if not provider.configured():
            raise FederatedException(FederatedErrorCode.NOT_CONFIGURED)

        identity = provider.exchange(code, federated_state.code_verifier)
        if not used_code_cache.check_and_mark(code):
            federated_audit.reject(FederatedAuditEventType.CODE_REPLAY, provider_code)
            raise FederatedException(FederatedErrorCode.CODE_INVALID)

        if federated_state.mode == "BIND":
            if federated_state.bind_user_id is None:
                raise FederatedException(FederatedErrorCode.STATE_INVALID)
            result = bind(db, federated_state.bind_user_id, identity)
            return CallbackResult(redirect=False, payload=result)

        kind, user, binding = resolve_identity(db, identity, settings)
        if kind == "LOGIN":
            assert binding is not None and user is not None
            user = touch_login(db, binding, identity)
        else:
            user = provision(db, identity, settings)

        response = _issue_login(user, settings)
        federated_audit_success(provider_code, user, identity.subject)

        if federated_state.response_mode == "redirect":
            target = resolve_redirect(federated_state.redirect_target)
            return CallbackResult(
                redirect=True,
                redirect_target=with_token_fragment(target, response.token),
            )
        return CallbackResult(redirect=False, payload=response)
    except FederatedException as exc:
        federated_audit.reject(
            _FAILURE_AUDIT.get(exc.code, FederatedAuditEventType.LOGIN_FAILED),
            provider_code,
            error_code=exc.code,
            request=request,
        )
        raise


def federated_audit_success(provider: str, user: EmisUser, subject: str) -> None:
    federated_audit.success(
        FederatedAuditEventType.LOGIN_SUCCESS,
        provider,
        user_id=user.user_id,
        tenant_id=user.tenant_id,
        subject=subject,
    )
