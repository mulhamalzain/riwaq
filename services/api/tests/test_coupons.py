"""M12.4 (PRD 13.6 «الكوبونات: كود، نسبة/مبلغ، حد أدنى، عدد مرات، فترة»). The owner makes a
discount code: a percent or an amount off, an optional minimum order, an optional number of uses
and an optional last day. The cashier types the code: the sale is discounted (spread over its
lines, so the invoice and refunds stay exact). A stopped, unknown, used-up or expired code, or an
order under the minimum, is refused in Arabic. Codes are per shop."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.api_helpers import FakeSms, Session, signup_tenant
from tests.test_ai_api import _staff_auth
from tests.test_pos_api import catalog, key, open_shift, product

COUPONS = "/api/v1/coupons"


async def _coupon(client: AsyncClient, s: Session, **body: Any) -> dict[str, Any]:
    res = await client.post(COUPONS, json=body, headers=s.auth)
    assert res.status_code == 201, res.text
    return dict(res.json())


async def _sale(
    client: AsyncClient, s: Session, item: dict[str, Any], qty: int, pay: int, code: str | None
) -> Any:
    body: dict[str, Any] = {
        "idempotency_key": key(),
        "items": [{"product_id": item["id"], "qty_milli": qty * 1000}],
        "payments": [{"method": "cash", "amount": pay}],
    }
    if code is not None:
        body["coupon_code"] = code
    return await client.post("/api/v1/sales", json=body, headers=s.auth)


async def test_the_owner_makes_codes_and_the_cashier_cannot(
    client: AsyncClient, sms: FakeSms
) -> None:
    s = await signup_tenant(client, name="مقهى الكوبونات")
    cashier = await _staff_auth(client, sms, s, "cashier")
    refused = await client.post(
        COUPONS, json={"code": "EID10", "kind": "percent", "value": 10}, headers=cashier
    )
    assert refused.status_code == 403
    for bad in (
        {"code": "EID10", "kind": "percent", "value": 0},
        {"code": "EID10", "kind": "percent", "value": 101},
        {"code": "EID10", "kind": "amount", "value": 50},
        {"code": "ع", "kind": "percent", "value": 10},
    ):
        assert (await client.post(COUPONS, json=bad, headers=s.auth)).status_code == 422, bad
    made = await _coupon(
        client, s, code="eid10", kind="percent", value=10, min_order=2000, max_uses=5
    )
    assert (made["code"], made["kind"], made["value"], made["uses"], made["active"]) == (
        "EID10",
        "percent",
        10,
        0,
        True,
    )
    again = await client.post(
        COUPONS, json={"code": "EID10", "kind": "amount", "value": 500}, headers=s.auth
    )
    assert (again.status_code, again.json()["message"]) == (409, "هذا الرمز موجود من قبل.")
    listed = (await client.get(COUPONS, headers=s.auth)).json()["items"]
    assert [c["code"] for c in listed] == ["EID10"]
    checked = await client.get(f"{COUPONS}/check", params={"code": "eid10"}, headers=cashier)
    assert (checked.status_code, checked.json()["value"]) == (200, 10)


async def test_a_percent_code_takes_its_share_and_counts_its_uses(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى النسبة")
    latte = product(await catalog(client, s), "لاتيه")
    price = latte["price"]
    await open_shift(client, s)
    await _coupon(client, s, code="TEN", kind="percent", value=10, min_order=price * 2, max_uses=1)

    under = await _sale(client, s, latte, 1, price, "TEN")
    assert (under.status_code, under.json()["message"]) == (
        422,
        f"الحد الأدنى للطلب لهذا الرمز {price * 2 // 100}.{price * 2 % 100:02d} ر.س.",
    )
    off = (price * 2 * 10 + 50) // 100
    ok = await _sale(client, s, latte, 2, price * 2 - off, "TEN")
    assert ok.status_code == 201, ok.text
    assert ok.json()["gross"] == price * 2 - off
    used = (await client.get(COUPONS, headers=s.auth)).json()["items"][0]["uses"]
    assert used == 1
    again = await _sale(client, s, latte, 2, price * 2 - off, "TEN")
    assert (again.status_code, again.json()["message"]) == (
        422,
        "استُخدم هذا الرمز العدد المسموح به.",
    )


async def test_an_amount_code_spreads_over_the_lines_and_refunds_stay_exact(
    client: AsyncClient,
) -> None:
    s = await signup_tenant(client, name="مقهى المبلغ")
    cat = await catalog(client, s)
    latte, water = product(cat, "لاتيه"), product(cat, "ماء")
    await open_shift(client, s)
    await _coupon(client, s, code="FIVE", kind="amount", value=500)
    gross = latte["price"] + water["price"]
    sale = await client.post(
        "/api/v1/sales",
        json={
            "idempotency_key": key(),
            "coupon_code": "five",
            "items": [
                {"product_id": latte["id"], "qty_milli": 1000},
                {"product_id": water["id"], "qty_milli": 1000},
            ],
            "payments": [{"method": "cash", "amount": gross - 500}],
        },
        headers=s.auth,
    )
    assert sale.status_code == 201, sale.text
    body = sale.json()
    assert body["gross"] == gross - 500
    assert sum(i["discount"] for i in body["items"]) == 500
    refund = await client.post(
        f"/api/v1/sales/{body['id']}/refund",
        json={
            "reason": "العميل أعاده",
            "method": "cash",
            "items": [{"order_item_id": i["id"], "qty_milli": 1000} for i in body["items"]],
        },
        headers=s.auth,
    )
    assert refund.status_code == 201, refund.text
    assert (
        refund.json()["credit_note"]["gross"] == gross - 500
    )  # what was paid comes back, not the full price


async def test_stopped_unknown_and_expired_codes_are_refused(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    a = await signup_tenant(client, name="مقهى أ للرموز")
    b = await signup_tenant(client, name="مقهى ب للرموز")
    latte = product(await catalog(client, a), "لاتيه")
    price = latte["price"]
    await open_shift(client, a)
    last_day = (datetime.now(UTC) + timedelta(days=30)).date().isoformat()
    old = await _coupon(client, a, code="OLD", kind="amount", value=100, expires_on=last_day)
    assert old["expires_on"] == last_day
    stop = await _coupon(client, a, code="STOP", kind="amount", value=100)
    res = await client.patch(f"{COUPONS}/{stop['id']}", json={"active": False}, headers=a.auth)
    assert (res.status_code, res.json()["active"]) == (200, False)

    stopped = await _sale(client, a, latte, 1, price - 100, "STOP")
    assert (stopped.status_code, stopped.json()["message"]) == (422, "هذا الرمز موقوف.")
    unknown = await _sale(client, a, latte, 1, price - 100, "NOPE")
    assert (unknown.status_code, unknown.json()["message"]) == (404, "رمز الخصم غير صحيح.")

    async with owner_engine.begin() as conn:
        await conn.execute(
            text("update coupons set expires_at = now() - interval '1 minute' where code='OLD'")
        )
    expired = await _sale(client, a, latte, 1, price - 100, "OLD")
    assert (expired.status_code, expired.json()["message"]) == (422, "انتهت صلاحية رمز الخصم.")
    checked = await client.get(f"{COUPONS}/check", params={"code": "OLD"}, headers=a.auth)
    assert (checked.status_code, checked.json()["message"]) == (422, "انتهت صلاحية رمز الخصم.")

    # Another shop's code does not exist for this shop.
    latte_b = product(await catalog(client, b), "لاتيه")
    await open_shift(client, b)
    other = await _sale(client, b, latte_b, 1, price - 100, "STOP")
    assert other.status_code == 404
    hidden = await client.patch(f"{COUPONS}/{stop['id']}", json={"active": True}, headers=b.auth)
    assert hidden.status_code == 404
