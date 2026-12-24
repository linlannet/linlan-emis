"""环境变量 → Settings。

对齐 Java application.yml 的 emis.* 配置；仓库与文档中不得出现任何真实口令/密钥。
必需项缺失或 EMIS_JWT_SECRET < 32 字节时启动失败，错误消息只含变量名。
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache

from dotenv import load_dotenv

from .errors import ConfigError

load_dotenv()


def _required(name: str) -> str:
    value = os.environ.get(name)
    if value is None or not value.strip():
        raise ConfigError(f"缺少必需环境变量 {name}（不得在仓库中写入真实值）")
    return value


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"环境变量 {name} 必须为整数") from exc


def _bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _scopes(name: str, default: str) -> tuple[str, ...]:
    raw = os.environ.get(name, default)
    return tuple(part for part in raw.replace(",", " ").split() if part)


DEFAULT_LEVEL_0 = (
    "openid profile tenant binding:read binding:write "
    "user:read audit:read token:introspect token:revoke"
)
DEFAULT_LEVEL_1 = "openid profile tenant binding:read binding:write user:read"
DEFAULT_LEVEL_2 = "openid profile tenant binding:read binding:write"


@dataclass(frozen=True)
class Settings:
    # 数据库连接（凭据全部来自环境变量）
    db_url: str
    db_username: str
    db_password: str

    # JWT（共享 HS256 secret，>=32 字节）
    jwt_secret: str
    jwt_expiration_ms: int = 86_400_000
    jwt_header: str = "Authorization"
    jwt_prefix: str = "Bearer "
    default_director_enabled: bool = False

    # scope 角色映射（Java ScopeProperties.RoleMapping）
    scope_enabled: bool = True
    role_scopes: dict[int, tuple[str, ...]] = field(default_factory=dict)

    # 注册缺省租户：Java  golden source 使用 provisioning default tenant（application.yml 默认 2），
    # 且忽略请求中的 tenantId（见 UserServiceTest.registerIgnoresRequestedTenant...）。
    register_default_tenant_id: int = 2
    register_default_role_level: int = 2

    # 限流（每分钟）
    rate_limit_register_per_minute: int = 5
    rate_limit_authorize_per_minute: int = 20
    rate_limit_callback_per_minute: int = 30
    rate_limit_local_login_per_minute: int = 10
    trust_forwarded_for: bool = False

    # 审计 / 运行时
    audit_enabled: bool = True
    skip_db_check: bool = False
    docs_enabled: bool = True
    cors_origins: tuple[str, ...] = ()

    # 联合登录（FB3 使用，本批次先固化配置入口）
    fed_state_ttl_seconds: int = 600
    fed_state_max_entries: int = 10_000
    fed_state_cookie_path: str = "/api/auth/federated"
    redirect_whitelist: tuple[str, ...] = ()
    http_connect_timeout_seconds: int = 3
    http_read_timeout_seconds: int = 5
    # 自助开户（Java provisioning 默认 tenant=2 / role=2）
    fed_provisioning_enabled: bool = True
    fed_provisioning_default_tenant_id: int = 2
    fed_provisioning_default_role_level: int = 2

    github_enabled: bool = False
    github_client_id: str = ""
    github_client_secret: str = ""
    github_redirect_uri: str = ""
    github_app_id: str = ""
    github_private_key_path: str = ""
    wechat_enabled: bool = False
    wechat_app_id: str = ""
    wechat_app_secret: str = ""
    wechat_redirect_uri: str = ""
    wechat_require_unionid: bool = True

    def scopes_for(self, role_level: int | None) -> tuple[str, ...]:
        """对齐 ScopeResolver.resolve(roleLevel)。"""
        if not self.scope_enabled or role_level is None:
            return ()
        return self.role_scopes.get(role_level, ())

    @classmethod
    def from_env(cls) -> Settings:
        db_url = _required("EMIS_DB_URL")
        db_username = _required("EMIS_DB_USERNAME")
        db_password = _required("EMIS_DB_PASSWORD")
        jwt_secret = _required("EMIS_JWT_SECRET")
        if len(jwt_secret.encode("utf-8")) < 32:
            raise ConfigError("环境变量 EMIS_JWT_SECRET 长度不足：至少需要 32 字节（不回显值）")

        raw_origins = os.environ.get("EMIS_CORS_ORIGINS", "")
        raw_whitelist = os.environ.get("EMIS_FEDERATED_REDIRECT_WHITELIST", "")

        return cls(
            db_url=db_url,
            db_username=db_username,
            db_password=db_password,
            jwt_secret=jwt_secret,
            jwt_expiration_ms=_int("EMIS_JWT_EXPIRATION_MS", 86_400_000),
            jwt_header=os.environ.get("EMIS_JWT_HEADER", "Authorization"),
            jwt_prefix=os.environ.get("EMIS_JWT_PREFIX", "Bearer "),
            default_director_enabled=_bool("EMIS_JWT_DEFAULT_DIRECTOR_ENABLED", False),
            scope_enabled=_bool("EMIS_SCOPE_ENABLED", True),
            role_scopes={
                0: _scopes("EMIS_SCOPE_ROLE_MAPPING_LEVEL_0", DEFAULT_LEVEL_0),
                1: _scopes("EMIS_SCOPE_ROLE_MAPPING_LEVEL_1", DEFAULT_LEVEL_1),
                2: _scopes("EMIS_SCOPE_ROLE_MAPPING_LEVEL_2", DEFAULT_LEVEL_2),
            },
            register_default_tenant_id=_int("EMIS_REGISTER_DEFAULT_TENANT_ID", 2),
            register_default_role_level=_int("EMIS_REGISTER_DEFAULT_ROLE_LEVEL", 2),
            rate_limit_register_per_minute=_int("EMIS_FEDERATED_RATE_LIMIT_REGISTER_PER_MINUTE", 5),
            rate_limit_authorize_per_minute=_int("EMIS_FEDERATED_RATE_LIMIT_AUTHORIZE_PER_MINUTE", 20),
            rate_limit_callback_per_minute=_int("EMIS_FEDERATED_RATE_LIMIT_CALLBACK_PER_MINUTE", 30),
            rate_limit_local_login_per_minute=_int("EMIS_FEDERATED_RATE_LIMIT_LOCAL_LOGIN_PER_MINUTE", 10),
            trust_forwarded_for=_bool("EMIS_RATE_LIMIT_TRUST_FORWARDED_FOR", False),
            audit_enabled=_bool("EMIS_AUDIT_ENABLED", True),
            skip_db_check=_bool("EMIS_SKIP_DB_CHECK", False),
            docs_enabled=_bool("EMIS_DOCS_ENABLED", True),
            cors_origins=tuple(x.strip() for x in raw_origins.split(",") if x.strip()),
            fed_state_ttl_seconds=_int("EMIS_FEDERATED_STATE_TTL_SECONDS", 600),
            fed_state_max_entries=_int("EMIS_FEDERATED_STATE_MAX_ENTRIES", 10_000),
            fed_state_cookie_path=os.environ.get(
                "EMIS_FEDERATED_COOKIE_PATH", "/api/auth/federated"
            ).strip() or "/api/auth/federated",
            redirect_whitelist=tuple(x.strip() for x in raw_whitelist.split(",") if x.strip()),
            http_connect_timeout_seconds=_int("EMIS_FEDERATED_HTTP_CONNECT_TIMEOUT_SECONDS", 3),
            http_read_timeout_seconds=_int("EMIS_FEDERATED_HTTP_READ_TIMEOUT_SECONDS", 5),
            fed_provisioning_enabled=_bool("EMIS_FEDERATED_PROVISIONING_ENABLED", True),
            fed_provisioning_default_tenant_id=_int("EMIS_FEDERATED_PROVISIONING_DEFAULT_TENANT_ID", 2),
            fed_provisioning_default_role_level=_int("EMIS_FEDERATED_PROVISIONING_DEFAULT_ROLE_LEVEL", 2),
            github_enabled=_bool("EMIS_FEDERATED_GITHUB_ENABLED", False),
            github_client_id=os.environ.get("EMIS_FEDERATED_GITHUB_CLIENT_ID", ""),
            github_client_secret=os.environ.get("EMIS_FEDERATED_GITHUB_CLIENT_SECRET", ""),
            github_redirect_uri=os.environ.get("EMIS_FEDERATED_GITHUB_REDIRECT_URI", ""),
            github_app_id=os.environ.get("EMIS_FEDERATED_GITHUB_APP_ID", ""),
            github_private_key_path=os.environ.get("EMIS_FEDERATED_GITHUB_PRIVATE_KEY_PATH", ""),
            wechat_enabled=_bool("EMIS_FEDERATED_WECHAT_ENABLED", False),
            wechat_app_id=os.environ.get("EMIS_FEDERATED_WECHAT_APP_ID", ""),
            wechat_app_secret=os.environ.get("EMIS_FEDERATED_WECHAT_APP_SECRET", ""),
            wechat_redirect_uri=os.environ.get("EMIS_FEDERATED_WECHAT_REDIRECT_URI", ""),
            wechat_require_unionid=_bool("EMIS_FEDERATED_WECHAT_REQUIRE_UNIONID", True),
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings.from_env()


def reload_settings() -> Settings:
    """仅供测试使用：清除缓存并重新读取环境变量。"""
    get_settings.cache_clear()
    return get_settings()
