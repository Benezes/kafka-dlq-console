from __future__ import annotations

import base64
import binascii
import hashlib
import os
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from apps.common.exceptions import DomainError


def _normalize_fernet_key(raw: str) -> bytes:
    value = raw.strip().encode("utf-8")
    try:
        decoded = base64.urlsafe_b64decode(value)
        if len(decoded) == 32:
            return value
    except (ValueError, binascii.Error):
        pass
    digest = hashlib.sha256(value).digest()
    return base64.urlsafe_b64encode(digest)


@lru_cache(maxsize=1)
def get_fernet() -> Fernet:
    raw = (settings.DLQ_CONSOLE_ENCRYPTION_KEY or os.environ.get("DLQ_CONSOLE_ENCRYPTION_KEY", "")).strip()
    if not raw:
        if settings.DEBUG:
            raw = "dev-only-encryption-key-change-me"
        else:
            raise ImproperlyConfigured("DLQ_CONSOLE_ENCRYPTION_KEY is required")
    return Fernet(_normalize_fernet_key(raw))


def encrypt_secret(plaintext: str | None) -> str:
    if plaintext is None or plaintext == "":
        return ""
    return get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(token: str | None) -> str:
    if not token:
        return ""
    try:
        return get_fernet().decrypt(token.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise DomainError("Unable to decrypt stored credentials", status_code=500, code="decrypt_failed") from exc
