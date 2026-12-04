"""M11.5 (PRD 13.5 «أوامر الإنتاج: دفعة تخصم المكونات وتضيف المنتج»). A product made ahead in
batches (bread, sweets) is marked «يُحضَّر دفعات» in its recipe: a production order takes the
ingredients out and puts the made pieces in; selling it then takes the product itself, so the
ingredients are never deducted twice."""

from __future__ import annotations

from httpx import AsyncClient

from tests.api_helpers import FakeSms, Session, signup_tenant
from tests.test_ai_api import _staff_auth
from tests.test_pos_api import catalog, open_shift, product, sell
from tests.test_recipes import _ingredient, _qty

PRODUCTION = "/api/v1/production"


async def _bread(client: AsyncClient, s: Session, batch: bool) -> tuple[str, str]:
    flour = await _ingredient(client, s, "دقيق", "weighed", 300, 10000)
    bread = product(await catalog(client, s), "خبز تميس")["id"]
    res = await client.put(
        f"/api/v1/recipes/{bread}",
        json={
            "lines": [{"ingredient_id": flour, "qty_milli": 100000, "unit": "g"}],
            "batch": batch,
        },
        headers=s.auth,
    )
    assert res.status_code == 200, res.text
    assert res.json()["batch"] is batch
    return flour, bread


async def test_a_batch_takes_ingredients_and_adds_the_product(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مخبز الإنتاج", business_type="bakery")
    _, bread = await _bread(client, s, batch=True)
    made = await client.post(
        PRODUCTION, json={"product_id": bread, "qty_milli": 20000}, headers=s.auth
    )
    assert made.status_code == 201, made.text
    assert (made.json()["number"], made.json()["cost"]) == (1, 600)
    assert (await _qty(client, s, "دقيق"), await _qty(client, s, "خبز تميس")) == (8000, 20000)

    await open_shift(client, s)
    sale = await sell(
        client, s, [{"product_id": bread, "qty_milli": 2000}], [{"method": "cash", "amount": 400}]
    )
    assert sale.status_code == 201, sale.text
    # The bread was made already: the sale takes bread, not flour again.
    assert (await _qty(client, s, "دقيق"), await _qty(client, s, "خبز تميس")) == (8000, 18000)
    listed = (await client.get(PRODUCTION, headers=s.auth)).json()["items"]
    assert [(o["number"], o["name"], o["qty_milli"]) for o in listed] == [(1, "خبز تميس", 20000)]
    recipes = (await client.get("/api/v1/recipes", headers=s.auth)).json()["items"]
    assert next(r for r in recipes if r["name"] == "خبز تميس")["batch"] is True


async def test_only_batch_recipes_can_be_produced(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مخبز بلا دفعات", business_type="bakery")
    _, bread = await _bread(client, s, batch=False)
    res = await client.post(
        PRODUCTION, json={"product_id": bread, "qty_milli": 5000}, headers=s.auth
    )
    assert (res.status_code, res.json()["message"]) == (
        422,
        "فعّل «يُحضَّر دفعات» في وصفة هذا الصنف أولًا.",
    )
    other = product(await catalog(client, s), "صامولي")["id"]
    res = await client.post(
        PRODUCTION, json={"product_id": other, "qty_milli": 5000}, headers=s.auth
    )
    assert res.status_code == 422


async def test_production_rights_and_other_shops(client: AsyncClient, sms: FakeSms) -> None:
    a = await signup_tenant(client, name="مخبز أ", business_type="bakery")
    b = await signup_tenant(client, name="مخبز ب", business_type="bakery")
    _, bread = await _bread(client, a, batch=True)
    body = {"product_id": bread, "qty_milli": 1000}
    assert (await client.post(PRODUCTION, json=body, headers=b.auth)).status_code == 404
    cashier = await _staff_auth(client, sms, a, "cashier")
    assert (await client.post(PRODUCTION, json=body, headers=cashier)).status_code == 403
    assert (await client.get(PRODUCTION, headers=b.auth)).json()["items"] == []
