"""M11.2 (PRD 13.5 «الهدر: تسجيل مع السبب والقيمة»): waste leaves the stock with its reason, and is
valued at the product's cost at that moment (a later cost change does not rewrite the past)."""

from __future__ import annotations

from httpx import AsyncClient

from tests.api_helpers import FakeSms, signup_tenant
from tests.test_ai_api import _staff_auth
from tests.test_pos_api import catalog, product

STOCK = "/api/v1/stock"


async def test_waste_lowers_stock_and_keeps_its_value(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة الهدر", business_type="grocery")
    milk = product(await catalog(client, s), "حليب لتر")
    cost = await client.patch(f"{STOCK}/{milk['id']}", json={"cost": 450}, headers=s.auth)
    assert cost.status_code == 200, cost.text
    await client.post(
        f"{STOCK}/moves",
        json={"product_id": milk["id"], "kind": "receive", "qty_milli": 10000},
        headers=s.auth,
    )
    no_reason = await client.post(
        f"{STOCK}/moves",
        json={"product_id": milk["id"], "kind": "waste", "qty_milli": 2000},
        headers=s.auth,
    )
    assert (no_reason.status_code, no_reason.json()["message"]) == (422, "اكتب سبب الهدر.")
    wasted = await client.post(
        f"{STOCK}/moves",
        json={
            "product_id": milk["id"],
            "kind": "waste",
            "qty_milli": 2000,
            "reason": "انتهت صلاحيته",
        },
        headers=s.auth,
    )
    assert wasted.status_code == 201, wasted.text
    await client.patch(f"{STOCK}/{milk['id']}", json={"cost": 900}, headers=s.auth)

    rows = (await client.get(STOCK, headers=s.auth)).json()["items"]
    row = next(r for r in rows if r["name"] == "حليب لتر")
    assert (row["qty_milli"], row["cost"]) == (8000, 900)
    log = (await client.get(f"{STOCK}/waste", headers=s.auth)).json()
    assert [(w["name"], w["qty_milli"], w["reason"], w["value"]) for w in log["items"]] == [
        ("حليب لتر", 2000, "انتهت صلاحيته", 900)
    ]
    assert (log["total_value"], log["without_cost"]) == (900, 0)


async def test_waste_without_cost_is_counted_apart(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة بلا تكلفة", business_type="grocery")
    tuna = product(await catalog(client, s), "تونة")
    res = await client.post(
        f"{STOCK}/moves",
        json={
            "product_id": tuna["id"],
            "kind": "waste",
            "qty_milli": 1000,
            "reason": "علبة منفوخة",
        },
        headers=s.auth,
    )
    assert res.status_code == 201, res.text
    log = (await client.get(f"{STOCK}/waste", headers=s.auth)).json()
    assert [w["value"] for w in log["items"]] == [None]
    assert (log["total_value"], log["without_cost"]) == (0, 1)


async def test_waste_rights_and_other_shops(client: AsyncClient, sms: FakeSms) -> None:
    a = await signup_tenant(client, name="بقالة أ", business_type="grocery")
    b = await signup_tenant(client, name="بقالة ب", business_type="grocery")
    milk = product(await catalog(client, a), "حليب لتر")
    body = {"product_id": milk["id"], "kind": "waste", "qty_milli": 1000, "reason": "تلف"}
    assert (await client.post(f"{STOCK}/moves", json=body, headers=b.auth)).status_code == 404
    cashier = await _staff_auth(client, sms, a, "cashier")
    assert (await client.post(f"{STOCK}/moves", json=body, headers=cashier)).status_code == 403
    assert (await client.get(f"{STOCK}/waste", headers=cashier)).status_code == 200
    assert (await client.get(f"{STOCK}/waste", headers=b.auth)).json()["items"] == []
