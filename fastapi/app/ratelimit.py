"""进程内固定窗口限流（对齐 Java RateLimitGuard + ClientIpResolver）。"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass

from fastapi import Request

from .config import get_settings
from .errors import FederatedErrorCode, FederatedException

SCOPE_REGISTER = "local.register"
SCOPE_AUTHORIZE = "federated.authorize"
SCOPE_CALLBACK = "federated.callback"
SCOPE_LOCAL_LOGIN = "local.login"

WINDOW_MILLIS = 60_000
MAX_ENTRIES = 10_000
MAX_IP_LENGTH = 64


@dataclass
class _Window:
    start_millis: int
    count: int = 0


class RateLimitGuard:
    def __init__(self) -> None:
        self._windows: dict[str, _Window] = {}
        self._lock = threading.Lock()

    def check(self, scope: str, key: str | None, limit: int) -> None:
        if limit <= 0:
            return
        now = int(time.time() * 1000)
        exceeded = False
        with self._lock:
            if len(self._windows) > MAX_ENTRIES:
                stale = [k for k, w in self._windows.items() if now - w.start_millis >= WINDOW_MILLIS]
                for k in stale:
                    del self._windows[k]
            cache_key = f"{scope}|{key or 'unknown'}"
            window = self._windows.get(cache_key)
            if window is None or now - window.start_millis >= WINDOW_MILLIS:
                window = _Window(start_millis=now)
                self._windows[cache_key] = window
            window.count += 1
            exceeded = window.count > limit
        if exceeded:
            raise FederatedException(FederatedErrorCode.RATE_LIMITED)

    def check_register(self, key: str | None) -> None:
        self.check(SCOPE_REGISTER, key, get_settings().rate_limit_register_per_minute)

    def check_authorize(self, key: str | None) -> None:
        self.check(SCOPE_AUTHORIZE, key, get_settings().rate_limit_authorize_per_minute)

    def check_callback(self, key: str | None) -> None:
        self.check(SCOPE_CALLBACK, key, get_settings().rate_limit_callback_per_minute)

    def check_local_login(self, key: str | None) -> None:
        self.check(SCOPE_LOCAL_LOGIN, key, get_settings().rate_limit_local_login_per_minute)

    def reset(self) -> None:
        with self._lock:
            self._windows.clear()


guard = RateLimitGuard()


def client_ip(request: Request) -> str:
    """默认只信任 remoteAddr；显式开启后才取单层 X-Forwarded-For。"""
    settings = get_settings()
    ip: str | None = None
    if settings.trust_forwarded_for:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded and forwarded.strip():
            ip = forwarded.split(",")[0].strip()
    if not ip and request.client is not None:
        ip = request.client.host
    if not ip:
        return "unknown"
    return ip if len(ip) <= MAX_IP_LENGTH else ip[:MAX_IP_LENGTH]


def enforce_register(request: Request) -> None:
    guard.check_register(client_ip(request))


def enforce_authorize(request: Request) -> None:
    guard.check_authorize(client_ip(request))


def enforce_callback(request: Request) -> None:
    guard.check_callback(client_ip(request))


def enforce_local_login(request: Request) -> None:
    guard.check_local_login(client_ip(request))
