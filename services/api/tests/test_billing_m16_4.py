"""M16.4: Subscription payment adapter (Moyasar/Tap contracts + Fake), idempotent webhook,
and RLS-protected Arabic tax invoices + PDF."""

from __future__ import annotations

import hashlib
import hmac
import json

import pytest
from httpx import AsyncClient

from tests.api_helpers import CSRF, signup_tenant


@pytest.mark.asyncio
async def test_subscription_payment_invoice_pdf_and_rls(client: AsyncClient) -> None:
    t1 = await signup_tenant(client, "مقهى السداد", "cafe")
    t2 = await signup_tenant(client, "متجر معزول", "cafe")
    h1 = {**t1.auth, **CSRF}

    # Save payment method
    pm = await client.post(
        "/api/v1/billing/payment-method",
        headers=h1,
        json={"brand": "mada", "last4": "4242", "payment_token": "tok_ok"},
    )
    assert pm.status_code == 200
    assert "4242" in pm.json()["payment_method_label"]

    # Pay subscription (start, 1 branch, monthly -> matches current start plan price)
    plans_res = await client.get("/api/v1/public/plans")
    assert plans_res.status_code == 200
    expected_monthly = next(
        p["monthly_halalas"] for p in plans_res.json()["items"] if p["key"] == "start"
    )
    pay = await client.post(
        "/api/v1/billing/pay",
        headers=h1,
        json={"plan_key": "start", "cycle": "monthly", "branches_count": 1},
    )
    assert pay.status_code == 201
    inv = pay.json()["invoice"]
    assert inv["gross_halalas"] == expected_monthly
    assert inv["net_halalas"] + inv["vat_halalas"] == expected_monthly

    # Download Arabic PDF
    pdf = await client.get(f"/api/v1/billing/invoices/{inv['id']}/pdf", headers=t1.auth)
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")

    # Tenant 2 cannot access Tenant 1's invoice PDF (RLS -> 404)
    pdf2 = await client.get(f"/api/v1/billing/invoices/{inv['id']}/pdf", headers=t2.auth)
    assert pdf2.status_code == 404


@pytest.mark.asyncio
async def test_billing_webhook_signature_and_idempotency(client: AsyncClient) -> None:
    t1 = await signup_tenant(client, "مقهى الويبهوك", "cafe")
    payload = {
        "event_key": "event-001",
        "tenant_id": t1.tenant_id,
        "event_type": "payment_succeeded",
        "plan_key": "growth",
        "cycle": "monthly",
        "branches_count": 1,
        "amount_halalas": 29900,
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    secret = client._transport.app.state.settings.jwt_secret.encode("utf-8")  # type: ignore[union-attr]
    sig = hmac.new(secret, raw, hashlib.sha256).hexdigest()

    # Bad signature rejected
    bad = await client.post(
        "/api/v1/billing/webhook/moyasar",
        content=raw,
        headers={"Content-Type": "application/json", "X-Riwaq-Signature": "bad"},
    )
    assert bad.status_code == 401

    # First delivery processes
    ok1 = await client.post(
        "/api/v1/billing/webhook/moyasar",
        content=raw,
        headers={"Content-Type": "application/json", "X-Riwaq-Signature": sig},
    )
    assert ok1.status_code == 200
    assert ok1.json()["duplicate"] is False

    # Replay is idempotent (duplicate=True, no second invoice)
    ok2 = await client.post(
        "/api/v1/billing/webhook/moyasar",
        content=raw,
        headers={"Content-Type": "application/json", "X-Riwaq-Signature": sig},
    )
    assert ok2.status_code == 200
    assert ok2.json()["duplicate"] is True

    sub = await client.get("/api/v1/billing/subscription", headers=t1.auth)
    assert sub.status_code == 200
    assert len(sub.json()["invoices"]) == 1
