"""HS256 平台令牌 claim 契约测试（FastAPI 签发实现）。

与 Java JwtClaimsContractTest 对齐：email 为可选 claim，有值时写入，
缺失或空白时不写入，旧调用方无需传 email 即可继续工作。
"""
from __future__ import annotations

import unittest
from types import SimpleNamespace

import jwt

from app.security import create_token

SECRET = "linlan-emis-test-secret-0123456789abcdef"
SETTINGS = SimpleNamespace(jwt_secret=SECRET, jwt_expiration_ms=86_400_000)


class JwtClaimsContractTest(unittest.TestCase):
    def test_email_claim_written_when_present(self) -> None:
        token = create_token(
            user_id=7,
            user_name="alice",
            role_level=1,
            tenant_id=1024,
            scopes=["openid"],
            settings=SETTINGS,
            email="alice@example.com",
        )
        claims = jwt.decode(token, SECRET, algorithms=["HS256"])
        self.assertEqual("7", claims["sub"])
        self.assertEqual("alice", claims["user_name"])
        self.assertEqual("alice", claims["preferred_username"])
        self.assertEqual(1, claims["role_level"])
        self.assertEqual(1024, claims["tenant_id"])
        self.assertEqual("openid", claims["scope"])
        self.assertEqual("alice@example.com", claims["email"])
        self.assertNotIn("userName", claims)
        self.assertNotIn("roleLevel", claims)
        self.assertNotIn("tenantId", claims)

    def test_email_claim_omitted_when_absent_or_blank(self) -> None:
        for email in (None, "   "):
            with self.subTest(email=email):
                token = create_token(
                    user_id=7,
                    user_name="alice",
                    role_level=2,
                    tenant_id=None,
                    settings=SETTINGS,
                    email=email,
                )
                claims = jwt.decode(token, SECRET, algorithms=["HS256"])
                self.assertNotIn("email", claims)
                self.assertNotIn("tenant_id", claims)


if __name__ == "__main__":
    unittest.main()
