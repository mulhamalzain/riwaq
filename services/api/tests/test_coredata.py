"""UX-1.1: products, customers and invoices have working data (no dead ends). Custom designer
fields live in attrs; delete is soft with a 30-day restore; tenants are isolated."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient

from tests.api_helpers import FakeSms, signup_tenant
from tests.test_ai_api import _staff_auth
from tests.test_pos_api import catalog, open_shift, sell

P = "/api/v1/data/products"
C = "/api/v1/data/customers"


async def _items(client: AsyncClient, url: str, auth: dict[str, str]) -> list[dict[str, Any]]:
    res = await client.get(url, headers=auth)
    assert res.status_code == 200, res.text
    return list(res.json()["items"])


async def test_add_sell_edit_delete_restore_product(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="ورشة تجربة", business_type="other")
    body = {"data": {"name": "منتجي الأول", "price": 2500}, "category": "قسم جديد"}
    res = await client.post(P, json=body, headers=s.auth)
    assert res.status_code == 201, res.text
    item = res.json()
    assert item["data"]["name"] == "منتجي الأول" and item["data"]["tax_rate"] == 15
    assert item["category"] == "قسم جديد"
    again = await client.post(
        P, json={"data": {"name": "ثان", "price": 100}, "category": " قسم جديد "}, headers=s.auth
    )
    cat = await catalog(client, s)
    assert [c["name"] for c in cat["categories"]].count("قسم جديد") == 1  # reused, not doubled
    assert {p["name"] for p in cat["products"]} >= {"منتجي الأول", "ثان"}

    await open_shift(client, s)
    sold = await sell(
        client,
        s,
        [{"product_id": item["id"], "qty_milli": 1000}],
        [{"method": "card", "amount": 2500}],
    )
    assert sold.status_code == 201, sold.text

    res = await client.patch(
        f"{P}/{item['id']}", json={"data": {"price": 3000, "barcode": "628"}}, headers=s.auth
    )
    assert res.status_code == 200 and res.json()["data"]["price"] == 3000
    assert res.json()["data"]["name"] == "منتجي الأول"
    dup = await client.patch(
        f"{P}/{again.json()['id']}", json={"data": {"barcode": "628"}}, headers=s.auth
    )
    assert dup.status_code == 409

    url = f"{P}/{item['id']}"
    assert (await client.delete(url, headers=s.auth)).status_code == 204
    assert item["id"] not in [i["id"] for i in await _items(client, P, s.auth)]
    assert (await client.post(f"{url}/restore", headers=s.auth)).status_code == 200
    assert item["id"] in [i["id"] for i in await _items(client, P, s.auth)]


async def test_product_validation_is_arabic_and_per_field(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="محل التحقق", business_type="other")
    res = await client.post(P, json={"data": {"name": "", "price": None}}, headers=s.auth)
    assert res.status_code == 422
    assert set(res.json()["fields"]) == {"name", "price"}
    res = await client.post(P, json={"data": {"name": "أ", "price": 1, "x": 1}}, headers=s.auth)
    assert res.status_code == 422 and "x" in res.json()["fields"]


async def test_custom_product_field_is_saved(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="محل الحقول", business_type="other")
    draft = (await client.get("/api/v1/config/draft", headers=s.auth)).json()
    cfg = draft["config"]
    entity = next(e for e in cfg["entities"] if e["key"] == "product")
    entity["fields"].append({"key": "shade", "label": "اللون", "type": "short_text"})
    v = draft["draft_version"]
    await client.put(
        "/api/v1/config/draft", json={"config": cfg, "draft_version": v}, headers=s.auth
    )
    res = await client.post("/api/v1/config/publish", json={"draft_version": v + 1}, headers=s.auth)
    assert res.status_code == 200, res.text
    res = await client.post(
        P, json={"data": {"name": "ثوب", "price": 1, "shade": "أبيض"}}, headers=s.auth
    )
    assert res.status_code == 201 and res.json()["data"]["shade"] == "أبيض"
    # A field that holds data may not silently change type.
    draft = (await client.get("/api/v1/config/draft", headers=s.auth)).json()
    cfg = draft["config"]
    entity = next(e for e in cfg["entities"] if e["key"] == "product")
    next(f for f in entity["fields"] if f["key"] == "shade")["type"] = "number"
    res = await client.put(
        "/api/v1/config/draft",
        json={"config": cfg, "draft_version": draft["draft_version"]},
        headers=s.auth,
    )
    assert res.status_code == 422, res.text


async def test_customers_crud_and_validation(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="محل العملاء", business_type="other")
    res = await client.post(
        C,
        json={"data": {"name": "سارة", "phone": "0512345678", "notes": "تفضل الصباح"}},
        headers=s.auth,
    )
    assert res.status_code == 201, res.text
    cid = res.json()["id"]
    res = await client.patch(f"{C}/{cid}", json={"data": {"name": "سارة محمد"}}, headers=s.auth)
    assert res.json()["data"]["name"] == "سارة محمد"
    bad = await client.post(C, json={"data": {"name": "خالد", "phone": "12"}}, headers=s.auth)
    assert bad.status_code == 422 and "phone" in bad.json()["fields"]
    assert (await client.delete(f"{C}/{cid}", headers=s.auth)).status_code == 204
    assert await _items(client, C, s.auth) == []
    assert (await client.post(f"{C}/{cid}/restore", headers=s.auth)).status_code == 200


async def test_invoices_are_listed_read_only(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="محل الفواتير", business_type="cafe")
    assert await _items(client, "/api/v1/data/invoices", s.auth) == []
    await open_shift(client, s)
    p = (await catalog(client, s))["products"][0]
    await sell(
        client,
        s,
        [{"product_id": p["id"], "qty_milli": 1000}],
        [{"method": "card", "amount": p["price"]}],
    )
    [inv] = await _items(client, "/api/v1/data/invoices", s.auth)
    assert inv["data"]["total"] == p["price"] and inv["data"]["number"] == "000001"
    assert inv["data"]["payment_method"] == "مدى أو بطاقة"
    res = await client.delete(f"/api/v1/data/invoices/{inv['id']}", headers=s.auth)
    assert res.status_code in (404, 405)


async def test_isolation_and_permissions(client: AsyncClient, sms: FakeSms) -> None:
    a = await signup_tenant(client, name="محل أ", business_type="other")
    b = await signup_tenant(client, name="محل ب", business_type="other")
    pid = (await client.post(P, json={"data": {"name": "سر", "price": 1}}, headers=a.auth)).json()[
        "id"
    ]
    cid = (await client.post(C, json={"data": {"name": "سري"}}, headers=a.auth)).json()["id"]
    for url in (f"{P}/{pid}", f"{C}/{cid}"):
        assert (await client.get(url, headers=b.auth)).status_code == 404
        res = await client.patch(url, json={"data": {"name": "x"}}, headers=b.auth)
        assert res.status_code == 404
        assert (await client.delete(url, headers=b.auth)).status_code == 404
        assert (await client.post(f"{url}/restore", headers=b.auth)).status_code == 404
    cashier = await _staff_auth(client, sms, a, "cashier")
    res = await client.post(P, json={"data": {"name": "س", "price": 1}}, headers=cashier)
    assert res.status_code == 403
    assert (await client.get(P, headers=cashier)).status_code == 200
    assert (await client.get("/api/v1/data/invoices", headers=cashier)).status_code == 403
    kitchen = await _staff_auth(client, sms, a, "kitchen")
    assert (await client.get(C, headers=kitchen)).status_code == 403


async def test_records_can_be_restored(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى السلة", business_type="cafe")
    data = {
        "company": "ج",
        "amount": 1,
        "deliver_at": "2026-12-01T10:00:00Z",
        "stage": "new",
    }
    r = await client.post("/api/v1/records/external_order", json={"data": data}, headers=s.auth)
    assert r.status_code == 201, r.text
    url = f"/api/v1/records/external_order/{r.json()['id']}"
    assert (await client.delete(url, headers=s.auth)).status_code == 204
    assert (await client.get(url, headers=s.auth)).status_code == 404
    assert (await client.post(f"{url}/restore", headers=s.auth)).status_code == 200
    assert (await client.get(url, headers=s.auth)).status_code == 200
