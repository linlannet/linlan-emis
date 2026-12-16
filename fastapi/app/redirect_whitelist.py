"""登录回跳白名单（对齐 RedirectWhitelist：精确匹配 scheme+host+port+path）。"""
from __future__ import annotations

from urllib.parse import urlsplit

from .config import get_settings

DEFAULT_PATH = "/"


def normalize(raw: str | None) -> str | None:
    if not raw or not raw.strip():
        return None
    try:
        parts = urlsplit(raw.strip())
        scheme = parts.scheme.lower()
        host = parts.hostname
        if not scheme or not host:
            return None
        host = host.lower()
        port = parts.port
        if port is None:
            port = 443 if scheme == "https" else 80
        path = parts.path or DEFAULT_PATH
        # Java normalize 丢弃 query 与 fragment，只保留 scheme://host:port/path
        return f"{scheme}://{host}:{port}{path}"
    except (ValueError, TypeError):
        return None


def matches(uri: str | None) -> bool:
    normalized = normalize(uri)
    if normalized is None:
        return False
    allowed = {normalize(item) for item in get_settings().redirect_whitelist}
    return normalized in allowed


def resolve(target: str | None) -> str:
    """未命中白名单时回到默认页，绝不跳转到请求方指定地址。"""
    return target if matches(target) else DEFAULT_PATH
