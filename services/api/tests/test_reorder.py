"""M11.8 (PRD 13.5 «اقتراح إعادة الطلب من متوسط المبيعات + أرسل الطلب للمورّد عبر واتساب»).
Suggested quantity = max(average daily sale x days to cover, the low level) - what is in stock,
for products that were ever stocked. Products are grouped by the supplier they were last bought
from, each group with a wa.me link carrying an Arabic order message (no WhatsApp API)."""

from __future__ import annotations

from urllib.parse import unquote

from httpx import AsyncClient

from tests.api_helpers import FakeSms, signup_tenant
from tests.test_ai_api import _staff_auth
from tests.test_pos_api import catalog, open_shift, product, sell
from tests.test_purchases import PURCHASES, _supplier

REORDER = "/api/v1/stock/reorder"


async def test_suggestion_from_sales_grouped_by_supplier(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة الطلب", business_type="grocery")
    cat = await catalog(client, s)
    milk, tuna = product(cat, "حليب لتر"), product(cat, "تونة")
    supplier = await _supplier(client, s)
    order = (
        await client.post(
            PURCHASES,
            json={
                "supplier_id": supplier,
                "lines": [{"product_id": milk["id"], "qty_milli": 20000, "unit_cost": 550}],
            },
            headers=s.auth,
        )
    ).json()
    await client.post(
        f"{PURCHASES}/{order['id']}/receive",
        json={"lines": [{"product_id": milk["id"], "qty_milli": 20000}]},
        headers=s.auth,
    )
    await client.post(
        "/api/v1/stock/moves",
        json={"product_id": tuna["id"], "kind": "receive", "qty_milli": 3000},
        headers=s.auth,
    )
    await open_shift(client, s)
    sale = await sell(
        client,
        s,
        [{"product_id": milk["id"], "qty_milli": 14000}],
        [{"method": "cash", "amount": milk["price"] * 14}],
    )
    assert sale.status_code == 201, sale.text

    res = await client.get(f"{REORDER}?days=14&cover=14", headers=s.auth)
    assert res.status_code == 200, res.text
    groups = {g["supplier"]: g for g in res.json()["groups"]}
    dairy = groups["مؤسسة الألبان"]
    assert [
        (i["name"], i["qty_milli"], i["avg_daily_milli"], i["suggested_milli"])
        for i in dairy["items"]
    ] == [("حليب لتر", 6000, 1000, 8000)]
    assert dairy["whatsapp_url"].startswith("https://wa.me/966551234567?text=")
    message = unquote(dairy["whatsapp_url"].split("text=", 1)[1])
    assert "حليب لتر: 8" in message and "بقالة الطلب" in message
    loose = groups[None]
    assert [(i["name"], i["suggested_milli"]) for i in loose["items"]] == [("تونة", 2000)]
    assert loose["whatsapp_url"] is None
    names = [i["name"] for g in res.json()["groups"] for i in g["items"]]
    assert "زبادي" not in names  # never stocked: no suggestion


async def test_reorder_rights_and_other_shops(client: AsyncClient, sms: FakeSms) -> None:
    a = await signup_tenant(client, name="بقالة أ", business_type="grocery")
    b = await signup_tenant(client, name="بقالة ب", business_type="grocery")
    tuna = product(await catalog(client, a), "تونة")["id"]
    await client.post(
        "/api/v1/stock/moves",
        json={"product_id": tuna, "kind": "receive", "qty_milli": 1000},
        headers=a.auth,
    )
    assert (await client.get(REORDER, headers=b.auth)).json()["groups"] == []
    kitchen = await _staff_auth(client, sms, a, "kitchen")
    assert (await client.get(REORDER, headers=kitchen)).status_code == 403
