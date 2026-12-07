"""M11.9 (PRD 13.5 «الدفعات وتاريخ الانتهاء، والأقرب انتهاءً يُباع أولًا»). Receiving with an
expiry date records a batch; a sale takes from the batch that expires first (never from an expired
one); the stock screen shows the nearest expiry."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from httpx import AsyncClient

from tests.api_helpers import signup_tenant
from tests.test_pos_api import catalog, open_shift, product, sell

STOCK = "/api/v1/stock"


def _day(offset: int) -> str:
    return (datetime.now(ZoneInfo("Asia/Riyadh")).date() + timedelta(days=offset)).isoformat()


async def test_first_expiring_batch_is_sold_first(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة الدفعات", business_type="grocery")
    milk = product(await catalog(client, s), "حليب لتر")
    for qty, days, lot in ((5000, 10, "A"), (5000, 3, "B")):
        res = await client.post(
            f"{STOCK}/moves",
            json={
                "product_id": milk["id"],
                "kind": "receive",
                "qty_milli": qty,
                "expires_on": _day(days),
                "lot": lot,
            },
            headers=s.auth,
        )
        assert res.status_code == 201, res.text
    await open_shift(client, s)
    sale = await sell(
        client,
        s,
        [{"product_id": milk["id"], "qty_milli": 6000}],
        [{"method": "cash", "amount": milk["price"] * 6}],
    )
    assert sale.status_code == 201, sale.text

    batches = (await client.get(f"{STOCK}/{milk['id']}/batches", headers=s.auth)).json()["items"]
    assert [(b["lot"], b["expires_on"], b["remaining_milli"]) for b in batches] == [
        ("B", _day(3), 0),
        ("A", _day(10), 4000),
    ]
    row = next(
        r
        for r in (await client.get(STOCK, headers=s.auth)).json()["items"]
        if r["name"] == "حليب لتر"
    )
    assert (row["qty_milli"], row["next_expiry"]) == (4000, _day(10))


async def test_expired_goods_are_not_received(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة المنتهي", business_type="grocery")
    milk = product(await catalog(client, s), "حليب لتر")
    res = await client.post(
        f"{STOCK}/moves",
        json={
            "product_id": milk["id"],
            "kind": "receive",
            "qty_milli": 1000,
            "expires_on": _day(-1),
        },
        headers=s.auth,
    )
    assert (res.status_code, res.json()["message"]) == (
        422,
        "تاريخ الانتهاء مضى. لا تستلم بضاعة منتهية.",
    )


async def test_batches_of_another_shop(client: AsyncClient) -> None:
    a = await signup_tenant(client, name="بقالة أ", business_type="grocery")
    b = await signup_tenant(client, name="بقالة ب", business_type="grocery")
    milk = product(await catalog(client, a), "حليب لتر")["id"]
    assert (await client.get(f"{STOCK}/{milk}/batches", headers=b.auth)).status_code == 404
