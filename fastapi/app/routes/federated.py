"""联合登录 7 端点（对齐 FederatedAuthController）。

1 GET /api/auth/federated/{provider}/authorize
2 GET /api/auth/federated/{provider}/bind/authorize
3 GET /api/auth/federated/{provider}/callback
4 GET /api/auth/federated/bindings
5 DELETE /api/auth/federated/bindings/{bindingId}
6 GET /api/auth/federated/providers
7 GET /api/auth/federated/wechat/in-app-browser-guide

绑定目标只取 ContextVar 中的会话身份，禁止读取请求参数/Header 中的
user_id / tenant_id / role_level。
"""
from __future__ import annotations

from collections.abc import Callable

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..context import Identity
from ..database import get_db
from ..errors import FederatedErrorCode, FederatedException, FederatedNotFoundException
from ..providers import all_providers, get_provider
from ..providers.base import FederatedProvider
from ..providers.github import (
    pkce_challenge_s256,
    pkce_verifier,
    private_key_loaded,
)
from ..providers.wechat import render_in_app_browser_page
from ..ratelimit import enforce_authorize
from ..redirect_whitelist import resolve as resolve_redirect
from ..schemas import BindingView, BindResult, ProviderStatusView, Result
from ..security import require_role
from ..services import federated_service
from ..state import state_store, write_cookie

router = APIRouter(prefix="/api/auth/federated", tags=["federated"])


def _to_response_mode(value: str | None) -> str:
    return "json" if value and value.lower() == "json" else "redirect"


def _require_available(provider: FederatedProvider) -> None:
    if not provider.enabled():
        raise FederatedException(FederatedErrorCode.NOT_CONFIGURED, "该登录方式已停用")
    if not provider.configured():
        raise FederatedException(FederatedErrorCode.NOT_CONFIGURED)


def _require_binding_scope(scope: str) -> Callable[..., Identity]:
    """@RequiresRole(2) + @RequiresScope(scope)。"""

    def dependency(identity: Identity = Depends(require_role(2))) -> Identity:
        if scope not in set((identity.scope or "").split()):
            raise FederatedException(FederatedErrorCode.SCOPE_INSUFFICIENT)
        return identity

    return dependency


@router.get("/{provider}/authorize")
def authorize(
    provider: str,
    request: Request,
    response_mode: str = Query(default="redirect", alias="response_mode"),
    redirect_uri: str | None = Query(default=None, alias="redirect_uri"),
) -> object:
    enforce_authorize(request)
    resolved = get_provider(provider)
    if resolved is None:
        raise FederatedNotFoundException()
    _require_available(resolved)

    user_agent = request.headers.get("user-agent", "")
    if provider == "wechat" and "MicroMessenger" in user_agent:
        return HTMLResponse(render_in_app_browser_page(resolve_redirect(redirect_uri)))

    mode = _to_response_mode(response_mode)
    verifier = pkce_verifier() if provider == "github" else None
    challenge = pkce_challenge_s256(verifier) if verifier else None
    state = state_store.create(provider, verifier, mode, "LOGIN", None, redirect_uri)

    response = RedirectResponse(
        url=resolved.build_authorize_url(state.state, challenge),
        status_code=302,
    )
    write_cookie(response, request, state.state)
    return response


@router.get("/{provider}/bind/authorize")
def bind_authorize(
    provider: str,
    request: Request,
    identity: Identity = Depends(require_role(2)),
    response_mode: str = Query(default="json", alias="response_mode"),
    redirect_uri: str | None = Query(default=None, alias="redirect_uri"),
) -> object:
    enforce_authorize(request)
    resolved = get_provider(provider)
    if resolved is None:
        raise FederatedNotFoundException()
    _require_available(resolved)

    # 绑定目标只从会话身份读取；不读取任何请求参数或 Header。
    user_id = identity.user_id
    mode = _to_response_mode(response_mode)
    verifier = pkce_verifier() if provider == "github" else None
    challenge = pkce_challenge_s256(verifier) if verifier else None
    state = state_store.create(provider, verifier, mode, "BIND", user_id, redirect_uri)

    response = RedirectResponse(
        url=resolved.build_authorize_url(state.state, challenge),
        status_code=302,
    )
    write_cookie(response, request, state.state)
    return response


@router.get("/{provider}/callback")
def callback(
    provider: str,
    request: Request,
    db: Session = Depends(get_db),
) -> object:
    settings: Settings = get_settings()
    result = federated_service.handle_callback(
        provider_code=provider,
        code=request.query_params.get("code"),
        state_value=request.query_params.get("state"),
        error=request.query_params.get("error"),
        request=request,
        db=db,
        settings=settings,
    )
    db.commit()
    if result.redirect:
        return RedirectResponse(url=result.redirect_target or "/", status_code=302)
    return Result.ok(result.payload).to_response()


@router.get(
    "/bindings",
    response_model=Result[list[BindingView]],
    response_model_exclude_none=True,
)
def bindings(
    identity: Identity = Depends(_require_binding_scope("binding:read")),
    db: Session = Depends(get_db),
) -> object:
    assert identity.user_id is not None
    return Result.ok(federated_service.list_bindings(db, identity.user_id)).to_response()


@router.delete(
    "/bindings/{binding_id}",
    response_model=Result[BindResult],
    response_model_exclude_none=True,
)
def unbind(
    binding_id: int,
    identity: Identity = Depends(_require_binding_scope("binding:write")),
    db: Session = Depends(get_db),
) -> object:
    assert identity.user_id is not None
    result = federated_service.unbind(db, identity.user_id, binding_id)
    db.commit()
    return Result.ok(result).to_response()


@router.get(
    "/providers",
    response_model=Result[list[ProviderStatusView]],
    response_model_exclude_none=True,
)
def providers(
    _identity: Identity = Depends(require_role(0)),
) -> object:
    views = [
        ProviderStatusView(
            provider=provider.code(),
            enabled=provider.enabled(),
            configured=provider.configured(),
            private_key_loaded=private_key_loaded() if provider.code() == "github" else None,
        )
        for provider in all_providers()
    ]
    return Result.ok(views).to_response()


@router.get("/wechat/in-app-browser-guide", response_class=HTMLResponse)
def wechat_guide(
    return_url: str | None = Query(default=None, alias="return"),
) -> HTMLResponse:
    return HTMLResponse(render_in_app_browser_page(resolve_redirect(return_url)))
