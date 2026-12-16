"""统一错误码与业务异常。

对齐 Java：
- net.linlan.emis.federated.error.FederatedErrorCode（15 个业务码）
- net.linlan.emis.common.Result（通用 200/401/403/404/500）
- server/packages/contracts/src/index.ts FEDERATED_ERROR_CODES（含 40320 SCOPE_INSUFFICIENT）

注意：Java 枚举只定义 15 个码；TS 契约额外定义 SCOPE_INSUFFICIENT=40320。
本模块以 TS 契约（golden source）为准，共 16 个码。
"""
from __future__ import annotations

from enum import Enum, IntEnum


class GeneralCode(IntEnum):
    """Result 通用码（对齐 Result.success/unauthorized/forbidden/notFound/fail）。"""

    SUCCESS = 200
    UNAUTHORIZED = 401
    FORBIDDEN = 403
    NOT_FOUND = 404
    FAIL = 500


class FederatedErrorCode(Enum):
    """联合登录业务码：code / httpStatus / 固定中文文案。"""

    NOT_CONFIGURED = (50300, 503, "该登录方式未配置，请联系管理员")
    CANCELLED = (40110, 401, "已取消授权")
    STATE_INVALID = (40111, 401, "登录校验已失效，请重新发起登录")
    CODE_INVALID = (40112, 401, "授权已失效，请重新登录")
    SUBJECT_MISSING = (40113, 401, "未能获取第三方身份，请重试")
    APP_CREDENTIAL_INVALID = (40114, 502, "第三方登录配置错误，请联系管理员")
    UNIONID_MISSING = (40115, 401, "微信身份信息不完整，请联系管理员完成开放平台绑定后重试")
    REBIND_REQUIRED = (40310, 403, "该第三方账号尚未绑定平台账号，请先登录后绑定")
    ACCOUNT_DISABLED = (40311, 403, "账号已停用，请联系管理员")
    BIND_CONFLICT = (40312, 409, "该第三方账号已绑定其他平台账号")
    UNBIND_LAST_METHOD = (40313, 403, "请先设置本地密码或绑定其他登录方式")
    EXPERIENCE_TENANT_UNAVAILABLE = (40314, 403, "体验通道已关闭，请联系管理员")
    SCOPE_INSUFFICIENT = (40320, 403, "权限范围不足")
    EMAIL_CONFLICT = (40910, 409, "已存在同邮箱或手机号账号，请先用本地账号登录后绑定")
    RATE_LIMITED = (42900, 429, "操作过于频繁，请稍后重试")
    PROVIDER_ERROR = (50200, 502, "第三方服务暂时不可用，请稍后重试或使用本地登录")

    def __init__(self, code: int, http_status: int, message: str) -> None:
        self.code = code
        self.http_status = http_status
        self.message = message


# 与 TS FEDERATED_ERROR_CODES 同构，便于契约测试直接比对。
FEDERATED_ERROR_CODES: dict[str, int] = {
    item.name: item.code for item in FederatedErrorCode
}


class FederatedException(Exception):
    """只携带业务码、HTTP 状态与固定文案，不携带第三方原始响应。"""

    def __init__(
        self,
        error_code: FederatedErrorCode,
        message: str | None = None,
        cause: BaseException | None = None,
    ) -> None:
        self.error_code = error_code
        self.code = error_code.code
        self.http_status = error_code.http_status
        self.message = message or error_code.message
        self.cause = cause
        super().__init__(self.message)


class AuthError(Exception):
    """认证/鉴权失败：映射为 Result.unauthorized / Result.forbidden。"""

    def __init__(
        self,
        code: int = GeneralCode.UNAUTHORIZED,
        message: str = "未登录",
        http_status: int | None = None,
    ) -> None:
        self.code = code
        self.message = message
        self.http_status = http_status if http_status is not None else code
        super().__init__(message)


class DomainError(Exception):
    """业务校验失败：对齐 Java IllegalArgumentException 被全局 handler 包成 Result.fail(500)。"""

    http_status = 200

    def __init__(self, message: str) -> None:
        self.code = GeneralCode.FAIL
        self.message = message
        super().__init__(message)


class FederatedNotFoundException(Exception):
    """资源不存在（404），不泄露他人绑定是否存在、未知 provider 等。"""

    def __init__(self, message: str = "资源不存在") -> None:
        self.code = GeneralCode.NOT_FOUND
        self.http_status = GeneralCode.NOT_FOUND
        self.message = message
        super().__init__(message)


class ConfigError(RuntimeError):
    """启动配置缺失/非法；消息只包含变量名，不回显任何值。"""
