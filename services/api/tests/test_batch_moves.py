"""Batches follow every way goods leave or come back (owner batch 2026-12-09, after M11.9):
waste, a manual decrease, a transfer between branches and a refund. Goods that leave for use take
the batch that expires first and never an expired one; waste clears expired goods first (they can
only be thrown away); a refund goes back to the batch the sale took it from; a transfer carries
its batches (date and lot) to the other branch."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.api_helpers import Session, signup_tenant
from tests.test_pos_api import catalog, open_shift, product, sell
from tests.test_transfers import _branches

STOCK = "/api/v1/stock"
TRANSFERS = "/api/v1/transfers"


def _day(offset: int) -> str:
    return (datetime.now(ZoneInfo("Asia/Riyadh")).date() + timedelta(days=offset)).isoformat()


async def _receive(
    client: AsyncClient,
    s: Session,
    pid: str,
    qty: int,
    days: int,
    lot: str,
    branch: str | None = None,
) -> None:
    body: dict[str, object] = {
        "product_id": pid,
        "kind": "receive",
        "qty_milli": qty,
        "expires_on": _day(days),
        "lot": lot,
    }
    if branch:
        body["branch_id"] = branch
    res = await client.post(f"{STOCK}/moves", json=body, headers=s.auth)
    assert res.status_code == 201, res.text


async def _move(client: AsyncClient, s: Session, pid: str, kind: str, qty: int) -> None:
    res = await client.post(
        f"{STOCK}/moves",
        json={"product_id": pid, "kind": kind, "qty_milli": qty, "reason": "تالف"},
        headers=s.auth,
    )
    assert res.status_code == 201, res.text


async def _batches(
    client: AsyncClient, s: Session, pid: str, branch: str | None = None
) -> list[tuple[str, str, int]]:
    url = f"{STOCK}/{pid}/batches" + (f"?branch_id={branch}" if branch else "")
    items = (await client.get(url, headers=s.auth)).json()["items"]
    return [(b["lot"], b["expires_on"], b["remaining_milli"]) for b in items]


async def _expire(owner_engine: AsyncEngine, lot: str, days: int) -> None:
    """Age a batch (receiving an expired one is refused, so the test moves its date back)."""
    async with owner_engine.begin() as conn:
        await conn.execute(
            text("update stock_batches set expires_on = :d where lot = :lot"),
            {"d": datetime.fromisoformat(_day(days)).date(), "lot": lot},
        )


async def test_waste_clears_expired_goods_first(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    s = await signup_tenant(client, name="بقالة هدر الدفعات", business_type="grocery")
    milk = product(await catalog(client, s), "حليب لتر")["id"]
    await _receive(client, s, milk, 2000, 2, "W-OLD")
    await _receive(client, s, milk, 5000, 4, "W-NEAR")
    await _receive(client, s, milk, 5000, 9, "W-FAR")
    await _expire(owner_engine, "W-OLD", -1)

    await _move(client, s, milk, "waste", 3000)
    assert await _batches(client, s, milk) == [
        ("W-OLD", _day(-1), 0),
        ("W-NEAR", _day(4), 4000),
        ("W-FAR", _day(9), 5000),
    ]


async def test_manual_decrease_takes_the_first_expiring_and_never_an_expired_one(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    s = await signup_tenant(client, name="بقالة نقص الدفعات", business_type="grocery")
    milk = product(await catalog(client, s), "حليب لتر")["id"]
    await _receive(client, s, milk, 2000, 2, "D-OLD")
    await _receive(client, s, milk, 5000, 4, "D-NEAR")
    await _receive(client, s, milk, 5000, 9, "D-FAR")
    await _expire(owner_engine, "D-OLD", -1)

    await _move(client, s, milk, "adjust", -6000)
    assert await _batches(client, s, milk) == [
        ("D-OLD", _day(-1), 2000),
        ("D-NEAR", _day(4), 0),
        ("D-FAR", _day(9), 4000),
    ]


async def test_a_refund_goes_back_to_the_batch_it_was_sold_from(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة استرجاع الدفعات", business_type="grocery")
    milk = product(await catalog(client, s), "حليب لتر")
    await _receive(client, s, milk["id"], 3000, 3, "R-NEAR")
    await _receive(client, s, milk["id"], 5000, 9, "R-FAR")
    await open_shift(client, s)
    sale = (
        await sell(
            client,
            s,
            [{"product_id": milk["id"], "qty_milli": 4000}],
            [{"method": "cash", "amount": milk["price"] * 4}],
        )
    ).json()
    assert await _batches(client, s, milk["id"]) == [
        ("R-NEAR", _day(3), 0),
        ("R-FAR", _day(9), 4000),
    ]
    res = await client.post(
        f"/api/v1/sales/{sale['id']}/refund",
        json={
            "reason": "العميل أعاده",
            "method": "cash",
            "items": [{"order_item_id": sale["items"][0]["id"], "qty_milli": 2000}],
        },
        headers=s.auth,
    )
    assert res.status_code == 201, res.text
    # The latest part of the sale comes back first: one from R-FAR, then one from R-NEAR.
    assert await _batches(client, s, milk["id"]) == [
        ("R-NEAR", _day(3), 1000),
        ("R-FAR", _day(9), 5000),
    ]


async def test_a_transfer_carries_its_batches_and_leaves_expired_goods_behind(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    s = await signup_tenant(client, name="بقالة تحويل الدفعات", business_type="grocery")
    main, north = await _branches(client, s)
    milk = product(await catalog(client, s), "حليب لتر")["id"]
    await _receive(client, s, milk, 2000, 2, "T-OLD", main)
    await _receive(client, s, milk, 3000, 4, "T-NEAR", main)
    await _receive(client, s, milk, 5000, 9, "T-FAR", main)
    await _expire(owner_engine, "T-OLD", -1)

    async def transfer(qty: int) -> str:
        made = await client.post(
            TRANSFERS,
            json={
                "from_branch_id": main,
                "to_branch_id": north,
                "lines": [{"product_id": milk, "qty_milli": qty}],
            },
            headers=s.auth,
        )
        assert made.status_code == 201, made.text
        tid = str(made.json()["id"])
        sent = await client.post(f"{TRANSFERS}/{tid}/send", headers=s.auth)
        assert sent.status_code == 200, sent.text
        return tid

    first = await transfer(4000)
    assert await _batches(client, s, milk, main) == [
        ("T-OLD", _day(-1), 2000),
        ("T-NEAR", _day(4), 0),
        ("T-FAR", _day(9), 4000),
    ]
    got = await client.post(f"{TRANSFERS}/{first}/receive", json={}, headers=s.auth)
    assert got.status_code == 200, got.text
    assert await _batches(client, s, milk, north) == [
        ("T-NEAR", _day(4), 3000),
        ("T-FAR", _day(9), 1000),
    ]

    # A cancelled transfer puts the goods back into the batches they left.
    second = await transfer(1000)
    assert (await _batches(client, s, milk, main))[2] == ("T-FAR", _day(9), 3000)
    cancel = await client.post(
        f"{TRANSFERS}/{second}/cancel", json={"reason": "خطأ في الطلب"}, headers=s.auth
    )
    assert cancel.status_code == 200, cancel.text
    assert (await _batches(client, s, milk, main))[2] == ("T-FAR", _day(9), 4000)
