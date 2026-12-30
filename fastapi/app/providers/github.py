"""GitHub App 联合登录适配 + PKCE S256（对齐 GitHubFederatedProvider / PkceUtil）。"""
from __future__ import annotations

import base64
import hashlib
import secrets
from urllib.parse import urlencode

from ..config import Settings, get_settings
from ..errors import FederatedErrorCode, FederatedException
from .base import ExternalIdentity
from .http_client import ProviderHttpClient

AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
TOKEN_URL = "https://github.com/login/oauth/access_token"
USER_URL = "https://api.github.com/user"
EMAILS_URL = "https://api.github.com/user/emails"
ACCEPT_JSON = "application/json"
ACCEPT_GITHUB_JSON = "application/vnd.github+json"


def pkce_verifier() -> str:
    """RFC 7636：32 字节随机，base64url 无填充。"""
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii").rstrip("=")


def pkce_challenge_s256(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def map_callback_error(error: str | None) -> FederatedException:
    if not error:
        return FederatedException(FederatedErrorCode.PROVIDER_ERROR)
    return FederatedException(
        {
            "access_denied": FederatedErrorCode.CANCELLED,
            "bad_verification_code": FederatedErrorCode.CODE_INVALID,
            "invalid_grant": FederatedErrorCode.CODE_INVALID,
            "incorrect_client_credentials": FederatedErrorCode.APP_CREDENTIAL_INVALID,
            "redirect_uri_mismatch": FederatedErrorCode.APP_CREDENTIAL_INVALID,
            "unverified_client": FederatedErrorCode.APP_CREDENTIAL_INVALID,
            "unsupported_grant_type": FederatedErrorCode.APP_CREDENTIAL_INVALID,
        }.get(error, FederatedErrorCode.PROVIDER_ERROR)
    )


def map_token_error(error: str | None) -> FederatedException:
    if not error:
        return FederatedException(FederatedErrorCode.PROVIDER_ERROR)
    return FederatedException(
        {
            "bad_verification_code": FederatedErrorCode.CODE_INVALID,
            "invalid_grant": FederatedErrorCode.CODE_INVALID,
            "expired_token": FederatedErrorCode.CODE_INVALID,
            "incorrect_client_credentials": FederatedErrorCode.APP_CREDENTIAL_INVALID,
            "redirect_uri_mismatch": FederatedErrorCode.APP_CREDENTIAL_INVALID,
        }.get(error, FederatedErrorCode.PROVIDER_ERROR)
    )


class GitHubProvider:
    def __init__(self, settings: Settings | None = None, http: ProviderHttpClient | None = None) -> None:
        self.settings = settings or get_settings()
        self.http = http or ProviderHttpClient(self.settings)

    def code(self) -> str:
        return "github"

    def enabled(self) -> bool:
        return self.settings.github_enabled

    def configured(self) -> bool:
        return bool(
            self.settings.github_client_id
            and self.settings.github_client_secret
            and self.settings.github_redirect_uri
        )

    def build_authorize_url(self, state: str, code_challenge: str | None) -> str:
        query = {
            "client_id": self.settings.github_client_id,
            "redirect_uri": self.settings.github_redirect_uri,
            "state": state,
            "scope": "read:user user:email",
            "code_challenge": code_challenge or "",
            "code_challenge_method": "S256",
        }
        return f"{AUTHORIZE_URL}?{urlencode(query)}"

    def exchange(self, code: str, code_verifier: str | None) -> ExternalIdentity:
        form = {
            "client_id": self.settings.github_client_id,
            "client_secret": self.settings.github_client_secret,
            "code": code,
        }
        if code_verifier:
            form["code_verifier"] = code_verifier
        token_body = self.http.post_form(
            TOKEN_URL, form, {"Accept": ACCEPT_JSON, "User-Agent": "linlan-emis"}
        )
        if not isinstance(token_body, dict):
            raise FederatedException(FederatedErrorCode.PROVIDER_ERROR)
        token = token_body
        if token.get("error"):
            raise map_token_error(str(token["error"]))

        access_token = token.get("access_token")
        if not access_token:
            raise FederatedException(FederatedErrorCode.CODE_INVALID)

        auth_headers = {
            "Accept": ACCEPT_GITHUB_JSON,
            "Authorization": f"Bearer {access_token}",
            "User-Agent": "linlan-emis",
        }
        user = self.http.get_json(USER_URL, auth_headers)
        if not isinstance(user, dict):
            raise FederatedException(FederatedErrorCode.PROVIDER_ERROR)
        user_id = user.get("id") or 0
        try:
            user_id = int(user_id)
        except (TypeError, ValueError):
            user_id = 0
        if user_id <= 0:
            raise FederatedException(FederatedErrorCode.SUBJECT_MISSING)

        login = str(user.get("login") or "")
        display_name = str(user.get("name") or "") or login
        return ExternalIdentity(
            provider="github",
            subject=str(user_id),
            open_id=None,
            display_name=display_name,
            avatar_url=user.get("avatar_url"),
            verified_email=self._fetch_verified_email(auth_headers),
            phone=None,
        )

    def _fetch_verified_email(self, headers: dict[str, str]) -> str | None:
        try:
            emails = self.http.get_json(EMAILS_URL, headers)
            if isinstance(emails, list):
                for item in emails:
                    if isinstance(item, dict) and item.get("primary") and item.get("verified"):
                        return item.get("email")
            return None
        except FederatedException:
            return None


def private_key_loaded(settings: Settings | None = None) -> bool:
    """GitHub App 私钥只读探针：仅返回布尔状态，不读取内容到日志。"""
    cfg = settings or get_settings()
    path = cfg.github_private_key_path
    if not path:
        return False
    try:
        with open(path, "rb") as handle:
            return b"-----BEGIN" in handle.read()
    except OSError:
        return False
