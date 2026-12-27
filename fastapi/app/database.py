"""SQLAlchemy 2.x 引擎与会话（PyMySQL），连接 emisdb_2.0。

引擎延迟创建：模块 import 不读取环境变量，便于语法检查与单元测试。
"""
from __future__ import annotations

import logging
from collections.abc import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings

log = logging.getLogger("emis.database")


class Base(DeclarativeBase):
    """所有 ORM 模型的声明基类。"""


_engine = None
_session_factory: sessionmaker[Session] | None = None


def get_engine():
    global _engine, _session_factory
    if _engine is None:
        settings = get_settings()
        _engine = create_engine(
            settings.db_url,
            pool_pre_ping=True,
            pool_recycle=3600,
            echo=False,
            future=True,
        )
        _session_factory = sessionmaker(
            bind=_engine,
            autoflush=False,
            expire_on_commit=False,
            class_=Session,
        )
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    get_engine()
    assert _session_factory is not None
    return _session_factory


def get_db() -> Iterator[Session]:
    """FastAPI 依赖：每个请求一个会话。"""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def check_connectivity() -> None:
    """启动连通性校验（E-01：失败即退出，不降级启动）。"""
    with get_engine().connect() as conn:
        conn.execute(text("SELECT 1"))


def seed_experience_tenant() -> None:
    """幂等播种体验租户 tenant_id=2（对齐 Java DataInitializer.seedExperienceTenant）。

    wayto.ai 仅部署 FastAPI，无 Java DataInitializer 启动播种；空库时自动开户
    因查不到 status='0' 的体验租户返回 40314。此处按 tenant_name 幂等补种，
    仅告警、不阻断启动。
    """
    from sqlalchemy.exc import IntegrityError

    with get_engine().begin() as conn:
        existing = conn.execute(
            text("SELECT tenant_id FROM emis_tenant WHERE tenant_name = '体验租户'")
        ).first()
        if existing is not None:
            return
        try:
            conn.execute(
                text(
                    "INSERT INTO emis_tenant (tenant_id, tenant_name, status, created_at) "
                    "VALUES (2, '体验租户', '0', NOW())"
                )
            )
        except IntegrityError:
            log.warning(
                "体验租户 ID 2 已被占用，请运维核对 EMIS_FEDERATED_PROVISIONING_DEFAULT_TENANT_ID"
            )


def dispose_engine() -> None:
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None
