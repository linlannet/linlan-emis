"""一次性 state、摘要 Cookie 与授权码去重（对齐 FederatedStateService /
StateCookieSupport / UsedCodeCache，单实例进程内存储）。"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import threading
import time
from dataclasses import dataclass

from fastapi import Request, Response

from .config import get_settings

COOKIE_NAME = "EMIS_FED_STATE"
COOKIE_PATH = "/api/auth/federated"
COOKIE_MAX_AGE = 600


@dataclass(frozen=True, slots=True)
class FederatedState:
    state: str
    provider: str
    code_verifier: str | None
    response_mode: str  # "redirect" | "json"
    mode: str  # "LOGIN" | "BIND"
    bind_user_id: int | None
    redirect_target: str | None
    issued_at: float
    expires_at: float

    def is_expired(self, now: float | None = None) -> bool:
        current = time.time() if now is None else now
        return self.expires_at <= current


def digest(state: str) -> str:
    """SHA-256(state) 十六进制（非明文）。"""
    return hashlib.sha256(state.encode("utf-8")).hexdigest()


def _new_state_value() -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii").rstrip("=")


class StateStore:
    def __init__(self) -> None:
        self._states: dict[str, FederatedState] = {}
        self._lock = threading.Lock()

    def create(
        self,
        provider: str,
        code_verifier: str | None,
        response_mode: str,
        mode: str,
        bind_user_id: int | None = None,
        redirect_target: str | None = None,
    ) -> FederatedState:
        settings = get_settings()
        ttl = min(settings.fed_state_ttl_seconds, 600)
        now = time.time()
        value = _new_state_value()
        record = FederatedState(
            state=value,
            provider=provider,
            code_verifier=code_verifier,
            response_mode=response_mode,
            mode=mode,
            bind_user_id=bind_user_id,
            redirect_target=redirect_target,
            issued_at=now,
            expires_at=now + ttl,
        )
        with self._lock:
            self._cleanup(now)
            if len(self._states) >= settings.fed_state_max_entries:
                oldest = min(self._states, key=lambda k: self._states[k].expires_at)
                self._states.pop(oldest, None)
            self._states[value] = record
        return record

    def consume(self, state: str | None) -> FederatedState | None:
        """原子消费：无论成功失败都不回写；过期视为无效。"""
        if not state:
            return None
        with self._lock:
            record = self._states.pop(state, None)
        if record is None or record.is_expired():
            return None
        return record

    def _cleanup(self, now: float) -> None:
        expired = [k for k, v in self._states.items() if v.is_expired(now)]
        for key in expired:
            del self._states[key]

    def size(self) -> int:
        with self._lock:
            return len(self._states)

    def clear(self) -> None:
        with self._lock:
            self._states.clear()


class UsedCodeCache:
    """授权码去重（SHA-256 摘要，10 分钟 TTL，最多 10000 条）。"""

    TTL_SECONDS = 600
    MAX_ENTRIES = 10_000

    def __init__(self) -> None:
        self._seen: dict[str, float] = {}
        self._lock = threading.Lock()

    def check_and_mark(self, code: str | None) -> bool:
        if not code:
            return False
        key = digest(code)
        now = time.time()
        with self._lock:
            expired = [k for k, deadline in self._seen.items() if deadline <= now]
            for item in expired:
                del self._seen[item]
            if key in self._seen:
                return False
            if len(self._seen) >= self.MAX_ENTRIES:
                oldest = min(self._seen, key=lambda k: self._seen[k])
                del self._seen[oldest]
            self._seen[key] = now + self.TTL_SECONDS
            return True

    def clear(self) -> None:
        with self._lock:
            self._seen.clear()


state_store = StateStore()
used_code_cache = UsedCodeCache()


def is_secure_required(request: Request) -> bool:
    host = request.url.hostname
    return host not in ("localhost", "127.0.0.1")


def write_cookie(response: Response, request: Request, state: str) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=digest(state),
        path=get_settings().fed_state_cookie_path or COOKIE_PATH,
        max_age=COOKIE_MAX_AGE,
        httponly=True,
        samesite="Lax",
        secure=is_secure_required(request),
    )


def verify_cookie(request: Request, state: str | None) -> bool:
    if not state:
        return False
    expected = digest(state)
    actual = request.cookies.get(COOKIE_NAME)
    return actual is not None and hmac.compare_digest(expected, actual)
