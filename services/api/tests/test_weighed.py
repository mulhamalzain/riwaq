"""M9.5a (PRD 18.2 path 5, 13.2, 13.3): a grocery sells by the kilo. The price of a weighed
product is per kilo and its quantity is in grams; other products sell in whole pieces only.
The owner marks a product «يُباع بالوزن» on its screen."""

from __future__ import annotations

from httpx import AsyncClient

from tests.api_helpers import signup_tenant
from tests.test_pos_api import catalog, open_shift, product, sell

P = "/api/v1/data/products"


async def test_grocery_starts_with_items_sold_by_the_kilo(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة الوزن", business_type="grocery")
    cat = await catalog(client, s)
    tomato = product(cat, "طماطم")
    assert (tomato["kind"], tomato["price"]) == ("weighed", 500)
    assert product(cat, "حليب لتر")["kind"] == "item"


async def test_weighed_sale_charges_by_the_gram(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة البيع", business_type="grocery")
    tomato = product(await catalog(client, s), "طماطم")
    await open_shift(client, s)
    res = await sell(
        client,
        s,
        [{"product_id": tomato["id"], "qty_milli": 1250}],
        [{"method": "cash", "amount": 625}],
    )
    assert res.status_code == 201, res.text
    line = res.json()["items"][0]
    assert (line["qty_milli"], line["gross"]) == (1250, 625)


async def test_pieces_cannot_be_sold_in_fractions(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة القطع", business_type="grocery")
    milk = product(await catalog(client, s), "حليب لتر")
    await open_shift(client, s)
    res = await sell(
        client,
        s,
        [{"product_id": milk["id"], "qty_milli": 1500}],
        [{"method": "cash", "amount": 900}],
    )
    assert res.status_code == 422
    assert res.json()["message"] == "هذا المنتج يُباع بالقطعة. أدخل عددًا صحيحًا."


async def test_owner_marks_a_product_as_sold_by_weight(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة التعديل", business_type="grocery")
    res = await client.post(
        P, json={"data": {"name": "تفاح", "price": 900}, "by_weight": True}, headers=s.auth
    )
    assert res.status_code == 201, res.text
    assert res.json()["by_weight"] is True
    assert product(await catalog(client, s), "تفاح")["kind"] == "weighed"
    res = await client.patch(
        f"{P}/{res.json()['id']}", json={"data": {}, "by_weight": False}, headers=s.auth
    )
    assert res.json()["by_weight"] is False
    assert product(await catalog(client, s), "تفاح")["kind"] == "item"
