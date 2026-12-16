"""第三方 HTTP 调用封装（有界超时、统一异常映射，不记录 code/token/secret）。"""
from __future__ import annotations

import httpx

from ..config import Settings, get_settings
from ..errors import FederatedErrorCode, FederatedException


class ProviderHttpClient:
    def __init__(self, settings: Settings | None = None) -> None:
        cfg = settings or get_settings()
        self._timeout = httpx.Timeout(
            connect=cfg.http_connect_timeout_seconds,
            read=cfg.http_read_timeout_seconds,
            write=5.0,
            pool=5.0,
        )

    def post_form(self, url: str, form: dict[str, str], headers: dict[str, str]) -> dict | list:
        try:
            with httpx.Client(timeout=self._timeout) as client:
                response = client.post(url, data=form, headers=headers)
                response.raise_for_status()
                return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise FederatedException(FederatedErrorCode.PROVIDER_ERROR, cause=exc) from exc

    def get_json(self, url: str, headers: dict[str, str] | None = None) -> dict | list:
        try:
            with httpx.Client(timeout=self._timeout) as client:
                response = client.get(url, headers=headers or {})
                response.raise_for_status()
                return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise FederatedException(FederatedErrorCode.PROVIDER_ERROR, cause=exc) from exc
