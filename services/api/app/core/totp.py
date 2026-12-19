"""RFC 6238 TOTP (HMAC-SHA1, 6 digits, 30s period) using Python stdlib only."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote


def generate_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _normalize_secret(secret: str) -> bytes:
    cleaned = secret.strip().upper().replace(" ", "")
    padding = (-len(cleaned)) % 8
    return base64.b32decode(cleaned + ("=" * padding), casefold=True)


def totp_code(secret: str, at: float | None = None) -> str:
    counter = int((at if at is not None else time.time()) // 30)
    key = _normalize_secret(secret)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{code_int:06d}"


def verify_totp(secret: str | None, code: str, at: float | None = None) -> bool:
    if not secret:
        return False
    cleaned = code.strip()
    if len(cleaned) != 6 or not cleaned.isdigit():
        return False
    now = at if at is not None else time.time()
    for step in (-30, 0, 30):
        if hmac.compare_digest(totp_code(secret, now + step), cleaned):
            return True
    return False


def otpauth_uri(secret: str, account: str, issuer: str = "Riwaq") -> str:
    label = quote(f"{issuer}:{account}")
    return f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer)}"
