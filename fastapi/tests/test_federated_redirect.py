"""联合登录 redirect 模式：token fragment 与 state Cookie 路径。"""
from __future__ import annotations

import unittest
from types import SimpleNamespace

from fastapi import Response

from app.services.federated_service import with_token_fragment
from app import state as state_module

TARGET = "https://wayto.ai/login/callback"


class TokenFragmentTest(unittest.TestCase):
    def test_token_appended_to_fragment(self) -> None:
        self.assertEqual(
            f"{TARGET}#access_token=a.b.c",
            with_token_fragment(TARGET, "a.b.c"),
        )

    def test_token_is_url_encoded(self) -> None:
        self.assertEqual(
            f"{TARGET}#access_token=a%2Bb%2Fc%3Dd",
            with_token_fragment(TARGET, "a+b/c=d"),
        )

    def test_existing_fragment_uses_ampersand(self) -> None:
        self.assertEqual(
            f"{TARGET}#lang=zh&access_token=t",
            with_token_fragment(f"{TARGET}#lang=zh", "t"),
        )


class StateCookiePathTest(unittest.TestCase):
    def test_cookie_path_follows_setting(self) -> None:
        original = state_module.get_settings
        state_module.get_settings = lambda: SimpleNamespace(
            fed_state_cookie_path="/auth/api/auth/federated"
        )
        try:
            request = SimpleNamespace(url=SimpleNamespace(hostname="localhost"))
            response = Response()
            state_module.write_cookie(response, request, "state-value")
            self.assertIn(
                "Path=/auth/api/auth/federated",
                response.headers["set-cookie"],
            )
        finally:
            state_module.get_settings = original


if __name__ == "__main__":
    unittest.main()
