"""Provider 解析（显式 switch，未知 code 返回 None → 404）。"""
from __future__ import annotations

from .base import ExternalIdentity, FederatedProvider


def get_provider(code: str | None) -> FederatedProvider | None:
    if code == "github":
        from .github import GitHubProvider

        return GitHubProvider()
    if code == "wechat":
        from .wechat import WechatProvider

        return WechatProvider()
    return None


def all_providers() -> list[FederatedProvider]:
    from .github import GitHubProvider
    from .wechat import WechatProvider

    return [GitHubProvider(), WechatProvider()]


__all__ = ["ExternalIdentity", "FederatedProvider", "get_provider", "all_providers"]
