"""M11.3 (PRD 13.5 «الجرد: جرد كامل/جزئي، الفروقات وقيمتها، اعتماد المدير»). A count takes a
snapshot of what the system expects, staff enter what they find, and only someone allowed to
approve («اعتماد الجرد») turns the differences into stock movements, valued at the cost."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient

from tests.api_helpers import FakeSms, Session, signup_tenant
from tests.test_ai_api import _staff_auth
from tests.test_pos_api import catalog, product

STOCK = "/api/v1/stock"
COUNTS = f"{STOCK}/counts"


async def _receive(client: AsyncClient, s: Session, pid: str, qty: int, cost: int) -> None:
    await client.patch(f"{STOCK}/{pid}", json={"cost": cost}, headers=s.auth)
    res = await client.post(
        f"{STOCK}/moves",
        json={"product_id": pid, "kind": "receive", "qty_milli": qty},
        headers=s.auth,
    )
    assert res.status_code == 201, res.text


async def _qty(client: AsyncClient, s: Session, name: str) -> int:
    rows = (await client.get(STOCK, headers=s.auth)).json()["items"]
    return int(next(r for r in rows if r["name"] == name)["qty_milli"])


def _line(count: dict[str, Any], name: str) -> dict[str, Any]:
    return next(line for line in count["lines"] if line["name"] == name)


async def test_partial_count_differences_and_approval(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة الجرد", business_type="grocery")
    cat = await catalog(client, s)
    milk, tuna = product(cat, "حليب لتر")["id"], product(cat, "تونة")["id"]
    await _receive(client, s, milk, 10000, 450)
    await _receive(client, s, tuna, 6000, 700)

    started = await client.post(COUNTS, json={"product_ids": [milk, tuna]}, headers=s.auth)
    assert started.status_code == 201, started.text
    count = started.json()
    assert (count["status"], len(count["lines"])) == ("open", 2)
    assert _line(count, "حليب لتر")["expected_milli"] == 10000

    for pid, found in ((milk, 8000), (tuna, 7000)):
        res = await client.put(
            f"{COUNTS}/{count['id']}/lines/{pid}", json={"counted_milli": found}, headers=s.auth
        )
        assert res.status_code == 200, res.text
    sent = await client.post(f"{COUNTS}/{count['id']}/submit", headers=s.auth)
    assert sent.status_code == 200, sent.text
    view = sent.json()
    assert view["status"] == "submitted"
    assert (_line(view, "حليب لتر")["difference_milli"], _line(view, "حليب لتر")["value"]) == (
        -2000,
        -900,
    )
    assert (_line(view, "تونة")["difference_milli"], _line(view, "تونة")["value"]) == (1000, 700)
    assert view["total_value"] == -200
    assert await _qty(client, s, "حليب لتر") == 10000  # nothing moves before approval

    approved = await client.post(f"{COUNTS}/{count['id']}/approve", headers=s.auth)
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    assert (await _qty(client, s, "حليب لتر"), await _qty(client, s, "تونة")) == (8000, 7000)
    again = await client.post(f"{COUNTS}/{count['id']}/approve", headers=s.auth)
    assert (again.status_code, again.json()["message"]) == (409, "هذا الجرد اعتُمد من قبل.")


async def test_full_count_and_unfinished_lines(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة الجرد الكامل", business_type="grocery")
    count = (await client.post(COUNTS, json={}, headers=s.auth)).json()
    assert len(count["lines"]) >= 10  # every product whose stock is followed
    early = await client.post(f"{COUNTS}/{count['id']}/submit", headers=s.auth)
    assert (early.status_code, early.json()["message"]) == (
        422,
        "أدخل الكمية الموجودة لكل منتج في الجرد.",
    )


async def test_only_approvers_approve_and_other_shops_see_nothing(
    client: AsyncClient, sms: FakeSms
) -> None:
    a = await signup_tenant(client, name="بقالة أ", business_type="grocery")
    b = await signup_tenant(client, name="بقالة ب", business_type="grocery")
    milk = product(await catalog(client, a), "حليب لتر")["id"]
    count = (await client.post(COUNTS, json={"product_ids": [milk]}, headers=a.auth)).json()
    await client.put(
        f"{COUNTS}/{count['id']}/lines/{milk}", json={"counted_milli": 3000}, headers=a.auth
    )
    await client.post(f"{COUNTS}/{count['id']}/submit", headers=a.auth)

    assert (await client.get(f"{COUNTS}/{count['id']}", headers=b.auth)).status_code == 404
    assert (await client.post(f"{COUNTS}/{count['id']}/approve", headers=b.auth)).status_code == 404
    cashier = await _staff_auth(client, sms, a, "cashier")
    res = await client.post(f"{COUNTS}/{count['id']}/approve", headers=cashier)
    assert res.status_code == 403
