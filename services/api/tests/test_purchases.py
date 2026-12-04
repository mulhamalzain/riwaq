"""M11.6 (PRD 13.5 «الموردون وفواتير الشراء: استلام جزئي، مدفوع ومتبقٍ، متوسط تكلفة مرجّح»).
A purchase order lists what is bought from a supplier and at what cost. Goods may arrive in
parts; each receipt enters stock and updates the product's cost as a weighted average. Payments
reduce what is still owed to the supplier."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient

from tests.api_helpers import FakeSms, Session, signup_tenant
from tests.test_ai_api import _staff_auth
from tests.test_pos_api import catalog, product
from tests.test_recipes import _qty

SUPPLIERS = "/api/v1/suppliers"
PURCHASES = "/api/v1/purchases"


async def _supplier(client: AsyncClient, s: Session) -> str:
    res = await client.post(
        SUPPLIERS, json={"name": "مؤسسة الألبان", "phone": "0551234567"}, headers=s.auth
    )
    assert res.status_code == 201, res.text
    return str(res.json()["id"])


async def _cost(client: AsyncClient, s: Session, name: str) -> Any:
    rows = (await client.get("/api/v1/stock", headers=s.auth)).json()["items"]
    return next(r for r in rows if r["name"] == name)["cost"]


async def test_order_partial_receipt_average_cost_and_payments(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة المشتريات", business_type="grocery")
    cat = await catalog(client, s)
    milk, tuna = product(cat, "حليب لتر")["id"], product(cat, "تونة")["id"]
    await client.patch(f"/api/v1/stock/{milk}", json={"cost": 450}, headers=s.auth)
    await client.post(
        "/api/v1/stock/moves",
        json={"product_id": milk, "kind": "receive", "qty_milli": 10000},
        headers=s.auth,
    )
    supplier = await _supplier(client, s)
    made = await client.post(
        PURCHASES,
        json={
            "supplier_id": supplier,
            "lines": [
                {"product_id": milk, "qty_milli": 20000, "unit_cost": 550},
                {"product_id": tuna, "qty_milli": 12000, "unit_cost": 700},
            ],
        },
        headers=s.auth,
    )
    assert made.status_code == 201, made.text
    order = made.json()
    assert (order["number"], order["status"], order["total"], order["remaining"]) == (
        1,
        "open",
        19400,
        19400,
    )

    part = await client.post(
        f"{PURCHASES}/{order['id']}/receive",
        json={"lines": [{"product_id": milk, "qty_milli": 10000}]},
        headers=s.auth,
    )
    assert part.status_code == 200, part.text
    assert part.json()["status"] == "partial"
    assert await _qty(client, s, "حليب لتر") == 20000
    assert await _cost(client, s, "حليب لتر") == 500  # (10 x 4.50 + 10 x 5.50) / 20

    too_much = await client.post(
        f"{PURCHASES}/{order['id']}/receive",
        json={"lines": [{"product_id": milk, "qty_milli": 11000}]},
        headers=s.auth,
    )
    assert (too_much.status_code, too_much.json()["message"]) == (
        422,
        "الكمية المستلمة أكثر من المتبقي في الطلب.",
    )
    rest = await client.post(
        f"{PURCHASES}/{order['id']}/receive",
        json={
            "lines": [
                {"product_id": milk, "qty_milli": 10000},
                {"product_id": tuna, "qty_milli": 12000},
            ]
        },
        headers=s.auth,
    )
    assert rest.json()["status"] == "received"
    assert await _cost(client, s, "تونة") == 700

    paid = await client.post(
        f"{PURCHASES}/{order['id']}/payments", json={"amount": 15000}, headers=s.auth
    )
    assert paid.status_code == 200, paid.text
    assert (paid.json()["paid"], paid.json()["remaining"]) == (15000, 4400)
    over = await client.post(
        f"{PURCHASES}/{order['id']}/payments", json={"amount": 5000}, headers=s.auth
    )
    assert (over.status_code, over.json()["message"]) == (422, "المبلغ أكبر من المتبقي للمورّد.")

    suppliers = (await client.get(SUPPLIERS, headers=s.auth)).json()["items"]
    assert [(x["name"], x["owed"]) for x in suppliers] == [("مؤسسة الألبان", 4400)]


async def test_purchase_rights_and_other_shops(client: AsyncClient, sms: FakeSms) -> None:
    a = await signup_tenant(client, name="بقالة أ", business_type="grocery")
    b = await signup_tenant(client, name="بقالة ب", business_type="grocery")
    supplier = await _supplier(client, a)
    milk = product(await catalog(client, a), "حليب لتر")["id"]
    body = {
        "supplier_id": supplier,
        "lines": [{"product_id": milk, "qty_milli": 1000, "unit_cost": 100}],
    }
    order = (await client.post(PURCHASES, json=body, headers=a.auth)).json()

    assert (await client.post(PURCHASES, json=body, headers=b.auth)).status_code == 404
    assert (await client.get(f"{PURCHASES}/{order['id']}", headers=b.auth)).status_code == 404
    assert (await client.get(SUPPLIERS, headers=b.auth)).json()["items"] == []
    cashier = await _staff_auth(client, sms, a, "cashier")
    assert (await client.post(PURCHASES, json=body, headers=cashier)).status_code == 403
    assert (
        await client.post(
            f"{PURCHASES}/{order['id']}/payments", json={"amount": 10}, headers=cashier
        )
    ).status_code == 403
