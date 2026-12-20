"""Subscription payment adapter (PRD 13.17): Moyasar primary + Tap fallback contracts,
with deterministic FakeSubscriptionPaymentAdapter for local/test runs."""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class SubscriptionChargeResult:
    ok: bool
    provider: str
    ref: str
    error_code: str | None = None


class SubscriptionPaymentAdapter(Protocol):
    name: str

    async def charge(
        self,
        *,
        amount_halalas: int,
        currency: str,
        payment_token: str,
        idempotency_key: str,
    ) -> SubscriptionChargeResult: ...


class FakeSubscriptionPaymentAdapter:
    name = "fake"

    async def charge(
        self,
        *,
        amount_halalas: int,
        currency: str,
        payment_token: str,
        idempotency_key: str,
    ) -> SubscriptionChargeResult:
        if payment_token.strip().lower() in {"fail", "decline"}:
            return SubscriptionChargeResult(
                ok=False,
                provider=self.name,
                ref="",
                error_code="PAYMENT_FAILED",
            )
        return SubscriptionChargeResult(
            ok=True,
            provider=self.name,
            ref=f"sub_{idempotency_key[:12]}",
        )


class MoyasarContract:
    """Contract placeholder for Moyasar recurring charges (keys configured in M17)."""

    name = "moyasar"


class TapContract:
    """Contract placeholder for Tap fallback recurring charges (keys configured in M17)."""

    name = "tap"


def get_subscription_adapter() -> SubscriptionPaymentAdapter:
    return FakeSubscriptionPaymentAdapter()


def verify_webhook_signature(secret: str, raw_body: bytes, signature: str) -> bool:
    if not signature:
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip().lower())
