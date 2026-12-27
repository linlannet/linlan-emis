"""FastAPI 应用工厂、中间件与全局异常处理。"""
from __future__ import annotations

import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.cors import CORSMiddleware

from .config import get_settings
from .context import reset_identity, set_identity
from .database import check_connectivity, dispose_engine, seed_experience_tenant
from .errors import AuthError, DomainError, FederatedException, FederatedNotFoundException
from .routes.auth import router as auth_router
from .routes.federated import router as federated_router
from .schemas import Result
from .security import TokenError, decode_token, extract_bearer, identity_from_claims

log = logging.getLogger("emis.app")


def create_app(*, skip_db_check: bool = False) -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if not settings.skip_db_check and not skip_db_check:
            check_connectivity()
            seed_experience_tenant()
        yield
        dispose_engine()

    app = FastAPI(
        title="linlan-emis (FastAPI v1.1.2)",
        version="1.1.2",
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
        lifespan=lifespan,
    )

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @app.middleware("http")
    async def identity_middleware(request: Request, call_next):
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
        raw_token = extract_bearer(request, settings)
        claims: dict | None = None
        if raw_token:
            try:
                claims = decode_token(raw_token, settings)
            except TokenError:
                claims = None

        if claims:
            identity = identity_from_claims(claims, request_id=request_id)
        elif settings.default_director_enabled:
            identity = identity_from_claims(
                {"sub": "1", "role_level": 0, "tenant_id": None},
                request_id=request_id,
            )
        else:
            identity = identity_from_claims(None, request_id=request_id)

        token = set_identity(
            user_id=identity.user_id,
            role_level=identity.role_level,
            tenant_id=identity.tenant_id,
            scope=identity.scope,
            request_id=identity.request_id,
        )
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            reset_identity(token)

    @app.exception_handler(FederatedException)
    async def federated_exception_handler(request: Request, exc: FederatedException):
        body = {"code": exc.code, "message": exc.message}
        return JSONResponse(status_code=exc.http_status, content=body)

    @app.exception_handler(FederatedNotFoundException)
    async def federated_not_found_handler(request: Request, exc: FederatedNotFoundException):
        return JSONResponse(
            status_code=exc.http_status,
            content={"code": exc.code, "message": exc.message},
        )

    @app.exception_handler(AuthError)
    async def auth_error_handler(request: Request, exc: AuthError):
        body = {"code": exc.code, "message": exc.message}
        return JSONResponse(status_code=exc.http_status, content=body)

    @app.exception_handler(DomainError)
    async def domain_error_handler(request: Request, exc: DomainError):
        return Result.fail(exc.message).to_response()

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException):
        code = exc.status_code
        message = exc.detail if isinstance(exc.detail, str) else "请求失败"
        return JSONResponse(status_code=code, content={"code": code, "message": message})

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(status_code=400, content={"code": 400, "message": "请求参数错误"})

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        log.exception("unhandled exception: %s", exc)
        return JSONResponse(status_code=500, content={"code": 500, "message": "服务器内部错误"})

    @app.get("/health", response_model=Result[dict], response_model_exclude_none=True)
    def health() -> object:
        return Result.ok({"status": "ok"}).to_response()

    app.include_router(auth_router)
    app.include_router(federated_router)
    return app
