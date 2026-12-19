"""M14.5 (PRD 13.9 «عروض الأسعار»): quotes CRUD, Arabic RTL PDF, public /public/q/{token}
accept/reject, convert accepted quote to real order+invoice with 0-halala match,
double-convert 409 guard, and cross-tenant RLS isolation."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.api_helpers import CSRF, signup_tenant


@pytest.mark.asyncio
async def test_quotes_lifecycle_public_accept_pdf_and_convert(client: AsyncClient) -> None:
    owner = await signup_tenant(client, "شركة رِواق للتموين", "restaurant")
    other = await signup_tenant(client, "محل آخر", "cafe")
    headers = {**owner.auth, **CSRF}

    assert (
        await client.post("/api/v1/shifts/open", headers=headers, json={"opening_float": 0})
    ).status_code == 201

    prod_id = (
        await client.post(
            "/api/v1/products",
            headers=headers,
            json={"name": "وليمة كبسة", "price": 11500, "tax_bp": 1500, "available": True},
        )
    ).json()["id"]

    # Create quote (2 units -> 23000 gross = 20000 net + 3000 VAT)
    q_res = await client.post(
        "/api/v1/quotes",
        headers=headers,
        json={
            "customer_name": "شركة الأفق",
            "customer_phone": "0551112233",
            "valid_until": "2027-12-31",
            "notes": "عرض ضيافة",
            "items": [{"product_id": prod_id, "qty_milli": 2000}],
        },
    )
    assert q_res.status_code == 201, q_res.text
    q = q_res.json()
    quote_id = q["id"]
    token = q["public_token"]
    assert q["quote_number"].startswith("Q-")
    assert q["gross_halalas"] == 23000
    assert q["vat_halalas"] == 3000
    assert q["subtotal_halalas"] == 20000
    assert q["status"] == "draft"

    # Cross-tenant isolation -> 404
    assert (await client.get(f"/api/v1/quotes/{quote_id}", headers=other.auth)).status_code == 404

    # Send quote (draft -> sent)
    sent_res = await client.patch(
        f"/api/v1/quotes/{quote_id}",
        headers=headers,
        json={"status": "sent"},
    )
    assert sent_res.status_code == 200, sent_res.text
    assert sent_res.json()["status"] == "sent"

    # Arabic RTL PDF
    pdf_res = await client.get(f"/api/v1/quotes/{quote_id}/pdf", headers=owner.auth)
    assert pdf_res.status_code == 200, pdf_res.text
    assert pdf_res.content.startswith(b"%PDF-")

    # Public read (sanitized: no tenant_id)
    pub_res = await client.get(f"/api/v1/public/q/{token}")
    assert pub_res.status_code == 200, pub_res.text
    pub = pub_res.json()
    assert "tenant_id" not in pub
    assert pub["shop_name"] == "شركة رِواق للتموين"
    assert pub["gross_halalas"] == 23000

    # Public accept
    acc_res = await client.post(
        f"/api/v1/public/q/{token}/respond",
        json={"decision": "accept"},
    )
    assert acc_res.status_code == 200, acc_res.text
    assert acc_res.json()["status"] == "accepted"

    # Convert to real order + invoice (0 halala diff)
    conv = await client.post(
        f"/api/v1/quotes/{quote_id}/convert",
        headers=headers,
        json={"payment_method": "transfer"},
    )
    assert conv.status_code == 201, conv.text
    conv_body = conv.json()
    assert conv_body["quote"]["status"] == "converted"
    assert conv_body["order"]["gross"] == 23000
    assert conv_body["order"]["vat"] == 3000
    assert conv_body["order"]["net"] == 20000

    # Double-convert refused with 409
    again = await client.post(
        f"/api/v1/quotes/{quote_id}/convert",
        headers=headers,
        json={"payment_method": "transfer"},
    )
    assert again.status_code == 409, again.text
