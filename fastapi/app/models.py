"""5 张表 ORM 映射（严格复用 schema.sql，不改列名/类型/语义）。

表名与列完全对齐 backend/src/main/resources/schema.sql：
emis_tenant / emis_user / emis_federated_identity / emis_auth_audit / emis_federated_audit。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


class EmisTenant(Base):
    __tablename__ = "emis_tenant"

    tenant_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tenant_name: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(1), nullable=False, default="0", server_default="0")
    created_at: Mapped[datetime | None] = mapped_column(DateTime, server_default=func.now())


class EmisUser(Base):
    __tablename__ = "emis_user"

    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    role_level: Mapped[int] = mapped_column(Integer, nullable=False, default=2, server_default="2")
    user_name: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    nick_name: Mapped[str | None] = mapped_column(String(64))
    email: Mapped[str | None] = mapped_column(String(128))
    phonenumber: Mapped[str | None] = mapped_column(String(32))
    avatar_url: Mapped[str | None] = mapped_column(String(255))
    password: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(1), nullable=False, default="0", server_default="0")
    del_flag: Mapped[str] = mapped_column(String(1), nullable=False, default="0", server_default="0")
    login_ip: Mapped[str | None] = mapped_column(String(64))
    login_date: Mapped[datetime | None] = mapped_column(DateTime)
    created_by: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime | None] = mapped_column(DateTime, server_default=func.now())
    updated_by: Mapped[str | None] = mapped_column(String(64))
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)
    remark: Mapped[str | None] = mapped_column(String(255))


class FederatedIdentity(Base):
    __tablename__ = "emis_federated_identity"

    binding_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_subject: Mapped[str] = mapped_column(String(128), nullable=False)
    open_id: Mapped[str | None] = mapped_column("open_id", String(128))
    display_name: Mapped[str | None] = mapped_column(String(128))
    avatar_url: Mapped[str | None] = mapped_column(String(512))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active", server_default="active")
    active_flag: Mapped[str | None] = mapped_column(String(1))
    bound_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    unbound_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime)
    login_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    extra_json: Mapped[str | None] = mapped_column(String(2000))
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class AuthAudit(Base):
    __tablename__ = "emis_auth_audit"

    audit_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    event_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    event_result: Mapped[str] = mapped_column(String(16), nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(16))
    request_id: Mapped[str | None] = mapped_column(String(64))
    subject_type: Mapped[str | None] = mapped_column(String(16))
    user_id: Mapped[int | None] = mapped_column(BigInteger)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger)
    client_id: Mapped[str | None] = mapped_column(String(100))
    client_ip: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(255))
    subject_mask: Mapped[str | None] = mapped_column(String(64))
    extra_info: Mapped[str | None] = mapped_column(String(1000))


class FederatedAudit(Base):
    __tablename__ = "emis_federated_audit"

    audit_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    event_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    provider: Mapped[str | None] = mapped_column(String(32))
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    event_result: Mapped[str] = mapped_column(String(16), nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(16))
    request_id: Mapped[str | None] = mapped_column(String(64))
    user_id: Mapped[int | None] = mapped_column(BigInteger)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger)
    client_ip: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(255))
    subject_mask: Mapped[str | None] = mapped_column(String(64))
    extra_info: Mapped[str | None] = mapped_column(String(1000))


__all__ = [
    "EmisTenant",
    "EmisUser",
    "FederatedIdentity",
    "AuthAudit",
    "FederatedAudit",
]
