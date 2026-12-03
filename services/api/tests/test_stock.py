"""M11.1 (PRD 13.5 «المخزون»): the stock screen. Every movement is a ledger row (receive, adjust,
sale); the balance is computed. Each product has its own low-stock level. A sale may take the
balance below zero (the shop sells what is on the shelf), and the screen flags it."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient

from tests.api_helpers import FakeSms, Session, signup_tenant
from tests.test_ai_api import _staff_auth
from tests.test_pos_api import catalog, open_shift, product, sell

STOCK = "/api/v1/stock"


async def _row(client: AsyncClient, s: Session, name: str) -> dict[str, Any]:
    res = await client.get(STOCK, headers=s.auth)
    assert res.status_code == 200, res.text
    return next(r for r in res.json()["items"] if r["name"] == name)


async def test_receive_adjust_and_sell_move_the_balance(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة المخزون", business_type="grocery")
    milk = product(await catalog(client, s), "حليب لتر")
    fresh = await _row(client, s, "حليب لتر")
    # Nothing was ever received: no warning yet (a new shop would see every product «low»).
    assert (fresh["qty_milli"], fresh["low"]) == (0, False)

    got = await client.post(
        f"{STOCK}/moves",
        json={"product_id": milk["id"], "kind": "receive", "qty_milli": 12000},
        headers=s.auth,
    )
    assert got.status_code == 201, got.text
    no_reason = await client.post(
        f"{STOCK}/moves",
        json={"product_id": milk["id"], "kind": "adjust", "qty_milli": -2000},
        headers=s.auth,
    )
    assert no_reason.status_code == 422
    fixed = await client.post(
        f"{STOCK}/moves",
        json={
            "product_id": milk["id"],
            "kind": "adjust",
            "qty_milli": -2000,
            "reason": "عبوتان تالفتان",
        },
        headers=s.auth,
    )
    assert fixed.status_code == 201, fixed.text
    await open_shift(client, s)
    sale = await sell(
        client,
        s,
        [{"product_id": milk["id"], "qty_milli": 3000}],
        [{"method": "cash", "amount": 1800}],
    )
    assert sale.status_code == 201, sale.text
    row = await _row(client, s, "حليب لتر")
    assert (row["qty_milli"], row["low"], row["negative"]) == (7000, False, False)


async def test_own_low_level_and_negative_balance(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة الحد", business_type="grocery")
    tuna = product(await catalog(client, s), "تونة")
    await client.post(
        f"{STOCK}/moves",
        json={"product_id": tuna["id"], "kind": "receive", "qty_milli": 8000},
        headers=s.auth,
    )
    level = await client.patch(
        f"{STOCK}/{tuna['id']}", json={"low_stock_milli": 10000}, headers=s.auth
    )
    assert level.status_code == 200, level.text
    assert (await _row(client, s, "تونة"))["low"] is True
    home = (await client.get("/api/v1/reports/home", headers=s.auth)).json()["metrics"]
    low = next(m for m in home if m["key"] == "low_stock")["items"]
    assert {"name": "تونة", "qty_milli": 8000} in low

    await open_shift(client, s)
    sale = await sell(
        client,
        s,
        [{"product_id": tuna["id"], "qty_milli": 10000}],
        [{"method": "cash", "amount": 7000}],
    )
    assert sale.status_code == 201, sale.text  # selling beyond the count is allowed
    row = await _row(client, s, "تونة")
    assert (row["qty_milli"], row["negative"]) == (-2000, True)


async def test_stock_rights_and_other_shops(client: AsyncClient, sms: FakeSms) -> None:
    a = await signup_tenant(client, name="بقالة أ", business_type="grocery")
    b = await signup_tenant(client, name="بقالة ب", business_type="grocery")
    milk = product(await catalog(client, a), "حليب لتر")
    other = await client.post(
        f"{STOCK}/moves",
        json={"product_id": milk["id"], "kind": "receive", "qty_milli": 1000},
        headers=b.auth,
    )
    assert other.status_code == 404
    cashier = await _staff_auth(client, sms, a, "cashier")
    res = await client.post(
        f"{STOCK}/moves",
        json={"product_id": milk["id"], "kind": "receive", "qty_milli": 1000},
        headers=cashier,
    )
    assert res.status_code == 403
