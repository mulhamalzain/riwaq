"""Passwords (Argon2id), access tokens (short JWT), refresh tokens and OTP codes (PRD 16)."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import Settings
from app.core.errors import AppError

_hasher = PasswordHasher()  # argon2id with library-recommended parameters
_ALG = "HS256"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(stored: str | None, password: str) -> bool:
    if not stored:
        # Spend comparable time when the user has no password, to not leak existence.
        _hasher.hash(password)
        return False
    try:
        return _hasher.verify(stored, password)
    except (VerificationError, InvalidHashError):
        return False


@dataclass(frozen=True)
class AccessClaims:
    user_id: uuid.UUID
    tenant_id: uuid.UUID | None
    two_fa_verified: bool = False


def issue_access(
    settings: Settings,
    user_id: uuid.UUID,
    tenant_id: uuid.UUID | None,
    *,
    two_fa_verified: bool = False,
) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "tid": str(tenant_id) if tenant_id else None,
        "tfa": two_fa_verified,
        "typ": "access",
        "iat": now,
        "exp": now + timedelta(seconds=settings.access_ttl_seconds),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=_ALG)


def decode_access(settings: Settings, token: str) -> AccessClaims:
    try:
        data = jwt.decode(token, settings.jwt_secret, algorithms=[_ALG])
        if data.get("typ") != "access":
            raise jwt.InvalidTokenError("wrong type")
        tid = data.get("tid")
        return AccessClaims(
            uuid.UUID(data["sub"]),
            uuid.UUID(tid) if tid else None,
            bool(data.get("tfa", False)),
        )
    except (jwt.InvalidTokenError, KeyError, ValueError) as exc:
        raise AppError("SESSION_EXPIRED", status_code=401) from exc


@dataclass(frozen=True)
class CustomerClaims:
    customer_id: uuid.UUID
    tenant_id: uuid.UUID
    phone: str


def issue_customer_access(
    settings: Settings, customer_id: uuid.UUID, tenant_id: uuid.UUID, phone: str
) -> str:
    """Customer-scoped JWT: distinct `typ` and `aud='customer'` so merchant routes reject it."""
    now = datetime.now(UTC)
    payload = {
        "sub": str(customer_id),
        "tid": str(tenant_id),
        "phone": phone,
        "typ": "customer_access",
        "aud": "customer",
        "iat": now,
        "exp": now + timedelta(days=7),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=_ALG)


def decode_customer_access(settings: Settings, token: str) -> CustomerClaims:
    try:
        data = jwt.decode(token, settings.jwt_secret, algorithms=[_ALG], audience="customer")
        if data.get("typ") != "customer_access":
            raise jwt.InvalidTokenError("wrong type")
        return CustomerClaims(
            customer_id=uuid.UUID(data["sub"]),
            tenant_id=uuid.UUID(data["tid"]),
            phone=str(data["phone"]),
        )
    except (jwt.InvalidTokenError, KeyError, ValueError) as exc:
        raise AppError("SESSION_EXPIRED", status_code=401) from exc


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def new_refresh_token() -> tuple[str, str]:
    raw = secrets.token_urlsafe(32)
    return raw, hash_token(raw)


def new_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_otp(settings: Settings, phone: str, code: str) -> str:
    return hmac.new(settings.jwt_secret.encode(), f"{phone}:{code}".encode(), "sha256").hexdigest()


def same(a: str, b: str) -> bool:
    return hmac.compare_digest(a, b)
