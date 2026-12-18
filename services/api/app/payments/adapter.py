"""Payment gateway adapter interface and deterministic local fake adapter (M13.4, PRD 13.7).

Real Saudi payment gateways (Moyasar, Mada, Apple Pay) implement `PaymentAdapter` when the owner
provides production/sandbox keys; local dev and automated tests use `FakePaymentAdapter`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import uuid4


@dataclass(frozen=True)
class PaymentIntent:
    intent_id: str
    provider: str
    amount_halalas: int
    currency: str = "SAR"


@dataclass(frozen=True)
class PaymentResult:
    ok: bool
    provider: str
    ref: str
    error_code: str | None = None


class PaymentAdapter(Protocol):
    async def create_intent(
        self, amount_halalas: int, currency: str, idempotency_key: str
    ) -> PaymentIntent: ...

    async def confirm_payment(
        self, intent_id: str, payment_token: str | None = None
    ) -> PaymentResult: ...


class FakePaymentAdapter:
    """Deterministic local adapter: succeeds unless `payment_token` is `'fail'` or `'decline'`."""

    name = "fake"

    async def create_intent(
        self, amount_halalas: int, currency: str, idempotency_key: str
    ) -> PaymentIntent:
        return PaymentIntent(
            intent_id=f"fake_int_{idempotency_key[:16]}",
            provider=self.name,
            amount_halalas=amount_halalas,
            currency=currency,
        )

    async def confirm_payment(
        self, intent_id: str, payment_token: str | None = None
    ) -> PaymentResult:
        if payment_token in ("fail", "decline"):
            return PaymentResult(
                ok=False,
                provider=self.name,
                ref=f"fake_declined_{uuid4().hex[:8]}",
                error_code="PAYMENT_FAILED",
            )
        return PaymentResult(
            ok=True,
            provider=self.name,
            ref=f"fake_pay_{intent_id[-12:]}",
        )


def get_payment_adapter() -> PaymentAdapter:
    return FakePaymentAdapter()
