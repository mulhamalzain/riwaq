"""Owner rule 2026-12-14: gift cards and discount codes need the internet. A sale made without
a connection (it carries occurred_at, PRD 15.1) that uses one is refused in Arabic, so the till
never queues a sale the server could refuse after the customer has paid."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient

from tests.api_helpers import signup_tenant
from tests.test_gift_cards import _issue
from tests.test_pos_api import catalog, key, open_shift, product

NEEDS = "بطاقات الهدايا ورموز الخصم تحتاج اتصالًا بالإنترنت"


async def test_offline_sales_cannot_use_a_gift_card_or_a_code(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى بلا اتصال")
    latte = product(await catalog(client, s), "لاتيه")
    price = latte["price"]
    await open_shift(client, s)
    card = await _issue(client, s, amount=price * 2)
    made = await client.post(
        "/api/v1/coupons", json={"code": "OFF5", "kind": "amount", "value": 100}, headers=s.auth
    )
    assert made.status_code == 201, made.text
    earlier = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
    base = {"items": [{"product_id": latte["id"], "qty_milli": 1000}], "occurred_at": earlier}

    by_card = await client.post(
        "/api/v1/sales",
        json={
            **base,
            "idempotency_key": key(),
            "payments": [{"method": "gift_card", "amount": price, "gift_card_code": card["code"]}],
        },
        headers=s.auth,
    )
    assert (by_card.status_code, by_card.json()["message"]) == (422, NEEDS)
    with_code = await client.post(
        "/api/v1/sales",
        json={
            **base,
            "idempotency_key": key(),
            "coupon_code": "OFF5",
            "payments": [{"method": "cash", "amount": price - 100}],
        },
        headers=s.auth,
    )
    assert (with_code.status_code, with_code.json()["message"]) == (422, NEEDS)
    # The card is untouched and a plain offline sale still goes through.
    looked = await client.get(f"/api/v1/gift-cards/{card['code']}", headers=s.auth)
    assert looked.json()["balance"] == price * 2
    plain = await client.post(
        "/api/v1/sales",
        json={**base, "idempotency_key": key(), "payments": [{"method": "cash", "amount": price}]},
        headers=s.auth,
    )
    assert plain.status_code == 201, plain.text
