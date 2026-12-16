"""敏感信息掩码，逐行对齐 Java SensitiveMasker。"""
from __future__ import annotations


def mask_subject(value: str | None) -> str | None:
    if value is None:
        return None
    trimmed = value.strip()
    if len(trimmed) <= 6:
        return "***"
    return trimmed[:3] + "***" + trimmed[-3:]


def mask_email(email: str | None) -> str | None:
    if not email or not email.strip():
        return None
    at = email.find("@")
    if at <= 0:
        return mask_subject(email)
    return email[0] + "***" + email[at:]


def truncate(value: str | None, max_length: int) -> str | None:
    if value is None:
        return None
    return value if len(value) <= max_length else value[:max_length]
