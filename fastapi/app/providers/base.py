"""Provider 抽象与共享数据结构。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class ExternalIdentity:
    """第三方身份；禁止包含 token / secret / 授权码。"""

    provider: str
    subject: str
    open_id: str | None
    display_name: str | None
    avatar_url: str | None
    verified_email: str | None
    phone: str | None


class FederatedProvider(Protocol):
    def code(self) -> str: ...

    def enabled(self) -> bool: ...

    def configured(self) -> bool: ...

    def build_authorize_url(self, state: str, code_challenge: str | None) -> str: ...

    def exchange(self, code: str, code_verifier: str | None) -> ExternalIdentity: ...
