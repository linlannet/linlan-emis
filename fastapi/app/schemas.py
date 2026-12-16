"""Pydantic v2 DTO 与统一响应包装。

对齐 Java DTO 与 server/packages/contracts/src/index.ts：
- 所有字段以 camelCase alias 输出（Field(alias=...) + populate_by_name=True）。
- Result 使用 response_model_exclude_none=True 的语义：data=None 时省略 data 字段。
  为避免误删 data 内部的 null 字段（TS 契约中 nickName/tenantId 等可为 null），
  统一通过 Result.to_response() 只省略顶层 data。
- 时间格式固定为 yyyy-MM-ddTHH:mm:ss（无时区、无微秒），对齐 Java LocalDateTime。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Generic, Literal, TypeVar

from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_serializer

T = TypeVar("T")


def _format_datetime(value: datetime | None) -> str | None:
    """Java LocalDateTime -> ISO 本地时间（yyyy-MM-ddTHH:mm:ss）。"""
    if value is None:
        return None
    return value.strftime("%Y-%m-%dT%H:%M:%S")


class Result(BaseModel, Generic[T]):
    code: int
    message: str
    data: T | None = None

    model_config = ConfigDict(populate_by_name=True)

    @classmethod
    def ok(cls, data: T | None = None, message: str = "success") -> Result[T]:
        return cls(code=200, message=message, data=data)

    @classmethod
    def of(cls, code: int, message: str, data: T | None = None) -> Result[T]:
        return cls(code=code, message=message, data=data)

    @classmethod
    def fail(cls, message: str) -> Result[T]:
        """对齐 Result.fail(message) -> code=500, data=null。"""
        return cls(code=500, message=message, data=None)

    def to_response(self, status_code: int = 200) -> JSONResponse:
        """序列化为 JSON：省略顶层 data=None，但保留 data 内部的 null 字段。"""
        body: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.data is not None:
            body["data"] = jsonable_encoder(self.data, by_alias=True, exclude_none=False)
        return JSONResponse(status_code=status_code, content=body)


class LoginRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    user_name: str = Field(alias="userName")
    password: str


class RegisterRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    user_name: str = Field(alias="userName")
    password: str
    nick_name: str | None = Field(default=None, alias="nickName")
    email: str | None = Field(default=None, alias="email")
    phonenumber: str | None = Field(default=None, alias="phonenumber")
    # Java UserService.register 忽略请求中的 tenantId，始终落 provisioning 默认租户；
    # 此字段仅为契约兼容保留。
    tenant_id: int | None = Field(default=None, alias="tenantId")


class LoginResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    token: str
    user_id: int = Field(alias="userId")
    user_name: str = Field(alias="userName")
    nick_name: str | None = Field(default=None, alias="nickName")
    role_level: int = Field(alias="roleLevel")
    tenant_id: int | None = Field(default=None, alias="tenantId")


class UserInfoResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    user_id: int = Field(alias="userId")
    tenant_id: int | None = Field(default=None, alias="tenantId")
    role_level: int = Field(alias="roleLevel")
    user_name: str = Field(alias="userName")
    nick_name: str | None = Field(default=None, alias="nickName")
    email: str | None = None
    phonenumber: str | None = None
    status: str | None = None
    login_ip: str | None = Field(default=None, alias="loginIp")
    login_date: datetime | None = Field(default=None, alias="loginDate")
    created_at: datetime | None = Field(default=None, alias="createdAt")
    remark: str | None = None

    @field_serializer("login_date", "created_at", when_used="json")
    def _serialize_datetime(self, value: datetime | None) -> str | None:
        return _format_datetime(value)


class ProviderStatusView(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    provider: Literal["github", "wechat"]
    enabled: bool
    configured: bool
    private_key_loaded: bool | None = Field(default=None, alias="privateKeyLoaded")


class BindingView(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    binding_id: int = Field(alias="bindingId")
    provider: Literal["github", "wechat"]
    subject_masked: str = Field(alias="subjectMasked")
    display_name: str | None = Field(default=None, alias="displayName")
    avatar_url: str | None = Field(default=None, alias="avatarUrl")
    status: Literal["active", "unbound", "invalid"]
    bound_at: str | None = Field(default=None, alias="boundAt")
    last_login_at: str | None = Field(default=None, alias="lastLoginAt")


class BindResult(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    provider: Literal["github", "wechat"]
    provider_subject_masked: str = Field(alias="providerSubjectMasked")
    bound_at_or_unbound_at: str = Field(alias="boundAtOrUnboundAt")


__all__ = [
    "Result",
    "LoginRequest",
    "RegisterRequest",
    "LoginResponse",
    "UserInfoResponse",
    "ProviderStatusView",
    "BindingView",
    "BindResult",
]
