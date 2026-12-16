"""微信开放平台网站应用扫码登录适配（对齐 WechatFederatedProvider）。"""
from __future__ import annotations

from urllib.parse import urlencode

from ..config import Settings, get_settings
from ..errors import FederatedErrorCode, FederatedException
from .base import ExternalIdentity
from .http_client import ProviderHttpClient

QRCONNECT_URL = "https://open.weixin.qq.com/connect/qrconnect"
ACCESS_TOKEN_URL = "https://api.weixin.qq.com/sns/oauth2/access_token"
USER_INFO_URL = "https://api.weixin.qq.com/sns/userinfo"
SCOPE_SNSAPI_LOGIN = "snsapi_login"
GRANT_TYPE_AUTHORIZATION_CODE = "authorization_code"


def map_errcode(errcode: str | None) -> FederatedException:
    return FederatedException(
        {
            "40029": FederatedErrorCode.CODE_INVALID,
            "40163": FederatedErrorCode.CODE_INVALID,
            "40013": FederatedErrorCode.APP_CREDENTIAL_INVALID,
            "40125": FederatedErrorCode.APP_CREDENTIAL_INVALID,
            "40001": FederatedErrorCode.APP_CREDENTIAL_INVALID,
        }.get(errcode or "", FederatedErrorCode.PROVIDER_ERROR)
    )


class WechatProvider:
    def __init__(self, settings: Settings | None = None, http: ProviderHttpClient | None = None) -> None:
        self.settings = settings or get_settings()
        self.http = http or ProviderHttpClient(self.settings)

    def code(self) -> str:
        return "wechat"

    def enabled(self) -> bool:
        return self.settings.wechat_enabled

    def configured(self) -> bool:
        return bool(
            self.settings.wechat_app_id
            and self.settings.wechat_app_secret
            and self.settings.wechat_redirect_uri
        )

    def build_authorize_url(self, state: str, code_challenge: str | None = None) -> str:
        query = {
            "appid": self.settings.wechat_app_id,
            "redirect_uri": self.settings.wechat_redirect_uri,
            "response_type": "code",
            "scope": SCOPE_SNSAPI_LOGIN,
            "state": state,
        }
        return f"{QRCONNECT_URL}?{urlencode(query)}#wechat_redirect"

    def exchange(self, code: str, code_verifier: str | None = None) -> ExternalIdentity:
        token_query = urlencode(
            {
                "appid": self.settings.wechat_app_id,
                "secret": self.settings.wechat_app_secret,
                "code": code,
                "grant_type": GRANT_TYPE_AUTHORIZATION_CODE,
            }
        )
        token = self.http.get_json(f"{ACCESS_TOKEN_URL}?{token_query}")
        if not isinstance(token, dict):
            raise FederatedException(FederatedErrorCode.PROVIDER_ERROR)
        errcode = str(token.get("errcode") or "")
        if errcode and errcode != "0":
            raise map_errcode(errcode)

        union_id = str(token.get("unionid") or "")
        if not union_id:
            raise FederatedException(FederatedErrorCode.UNIONID_MISSING)
        open_id = str(token.get("openid") or "")
        if not open_id:
            raise FederatedException(FederatedErrorCode.SUBJECT_MISSING)
        access_token = str(token.get("access_token") or "")

        nick_name = None
        avatar_url = None
        try:
            info_query = urlencode(
                {"access_token": access_token, "openid": open_id, "lang": "zh_CN"}
            )
            info = self.http.get_json(f"{USER_INFO_URL}?{info_query}")
            if isinstance(info, dict) and str(info.get("errcode") or "") in ("", "0"):
                nick_name = info.get("nickname")
                avatar_url = info.get("headimgurl")
        except FederatedException:
            pass

        return ExternalIdentity(
            provider="wechat",
            subject=union_id,
            open_id=open_id,
            display_name=nick_name,
            avatar_url=avatar_url,
            verified_email=None,
            phone=None,
        )


def render_in_app_browser_page(return_url: str | None) -> str:
    """微信内置浏览器引导页（对齐 WechatInAppBrowserPage.render）。"""
    target = return_url or "/"
    escaped = (
        target.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>请在系统浏览器打开</title>
  <style>
    body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;margin:0;padding:24px;color:#1f2328;background:#f6f8fa}}
    .card{{max-width:520px;margin:12vh auto;background:#fff;border:1px solid #d0d7de;border-radius:12px;padding:28px}}
    h1{{font-size:18px;margin:0 0 12px}}
    p{{line-height:1.6;color:#57606a;margin:8px 0}}
    code{{display:block;word-break:break-all;background:#f6f8fa;border:1px solid #d0d7de;border-radius:6px;padding:10px;margin:14px 0;color:#1f2328}}
    a{{color:#0969da}}
  </style>
</head>
<body>
  <div class="card">
    <h1>请在系统浏览器中打开</h1>
    <p>微信内置浏览器不支持第三方扫码授权，请复制下方链接到系统浏览器（Safari / Chrome）后继续。</p>
    <code>{escaped}</code>
    <p>也可以直接使用<a href="/login">账号密码登录</a>。</p>
  </div>
</body>
</html>"""
