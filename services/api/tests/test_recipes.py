"""M11.4 (PRD 13.5 «الوصفات»): a dish is made of ingredients with quantities and units (g, kg,
ml, l, piece). Selling the dish takes its ingredients out of stock, a refund puts them back, and
the recipe's cost is computed from the ingredients' costs."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient

from tests.api_helpers import FakeSms, Session, signup_tenant
from tests.test_ai_api import _staff_auth
from tests.test_pos_api import catalog, open_shift, product, sell

STOCK = "/api/v1/stock"
RECIPES = "/api/v1/recipes"


async def _ingredient(
    client: AsyncClient, s: Session, name: str, kind: str, cost: int, qty: int
) -> str:
    res = await client.post(
        "/api/v1/products",
        json={"name": name, "price": 0, "kind": kind, "available": False},
        headers=s.auth,
    )
    assert res.status_code == 201, res.text
    pid = str(res.json()["id"])
    await client.patch(f"{STOCK}/{pid}", json={"cost": cost}, headers=s.auth)
    got = await client.post(
        f"{STOCK}/moves",
        json={"product_id": pid, "kind": "receive", "qty_milli": qty},
        headers=s.auth,
    )
    assert got.status_code == 201, got.text
    return pid


async def _qty(client: AsyncClient, s: Session, name: str) -> int:
    rows = (await client.get(STOCK, headers=s.auth)).json()["items"]
    return int(next(r for r in rows if r["name"] == name)["qty_milli"])


async def _kebab_recipe(client: AsyncClient, s: Session) -> tuple[dict[str, Any], Any]:
    meat = await _ingredient(client, s, "لحم مفروم", "weighed", 6000, 5000)
    bread = await _ingredient(client, s, "خبز صاج", "item", 50, 20000)
    kebab = product(await catalog(client, s), "كباب لحم")
    res = await client.put(
        f"{RECIPES}/{kebab['id']}",
        json={
            "lines": [
                {"ingredient_id": meat, "qty_milli": 200000, "unit": "g"},
                {"ingredient_id": bread, "qty_milli": 1000, "unit": "piece"},
            ]
        },
        headers=s.auth,
    )
    return kebab, res


async def test_recipe_cost_and_units(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مطعم الوصفات", business_type="restaurant")
    kebab, res = await _kebab_recipe(client, s)
    assert res.status_code == 200, res.text
    recipe = res.json()
    assert [(line["name"], line["cost"]) for line in recipe["lines"]] == [
        ("لحم مفروم", 1200),
        ("خبز صاج", 50),
    ]
    assert (recipe["cost"], recipe["price"]) == (1250, kebab["price"])
    again = (await client.get(f"{RECIPES}/{kebab['id']}", headers=s.auth)).json()
    assert again["cost"] == 1250

    bread = next(line["ingredient_id"] for line in recipe["lines"] if line["name"] == "خبز صاج")
    bad = await client.put(
        f"{RECIPES}/{kebab['id']}",
        json={"lines": [{"ingredient_id": bread, "qty_milli": 100000, "unit": "g"}]},
        headers=s.auth,
    )
    assert (bad.status_code, bad.json()["message"]) == (422, "هذه الوحدة لا تناسب «خبز صاج».")
    itself = await client.put(
        f"{RECIPES}/{kebab['id']}",
        json={"lines": [{"ingredient_id": kebab["id"], "qty_milli": 1000, "unit": "piece"}]},
        headers=s.auth,
    )
    assert itself.status_code == 422


async def test_sale_takes_ingredients_and_refund_returns_them(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مطعم الخصم", business_type="restaurant")
    kebab, res = await _kebab_recipe(client, s)
    assert res.status_code == 200, res.text
    await open_shift(client, s)
    sale = await sell(
        client,
        s,
        [{"product_id": kebab["id"], "qty_milli": 2000}],
        [{"method": "cash", "amount": kebab["price"] * 2}],
    )
    assert sale.status_code == 201, sale.text
    assert (await _qty(client, s, "لحم مفروم"), await _qty(client, s, "خبز صاج")) == (4600, 18000)

    item_id = sale.json()["items"][0]["id"]
    refund = await client.post(
        f"/api/v1/sales/{sale.json()['id']}/refund",
        json={
            "reason": "طلب خاطئ",
            "method": "cash",
            "items": [{"order_item_id": item_id, "qty_milli": 1000}],
        },
        headers=s.auth,
    )
    assert refund.status_code == 201, refund.text
    assert (await _qty(client, s, "لحم مفروم"), await _qty(client, s, "خبز صاج")) == (4800, 19000)


async def test_recipe_rights_and_other_shops(client: AsyncClient, sms: FakeSms) -> None:
    a = await signup_tenant(client, name="مطعم أ", business_type="restaurant")
    b = await signup_tenant(client, name="مطعم ب", business_type="restaurant")
    kebab = product(await catalog(client, a), "كباب لحم")
    body: dict[str, Any] = {"lines": []}
    assert (await client.get(f"{RECIPES}/{kebab['id']}", headers=b.auth)).status_code == 404
    assert (
        await client.put(f"{RECIPES}/{kebab['id']}", json=body, headers=b.auth)
    ).status_code == 404
    cashier = await _staff_auth(client, sms, a, "cashier")
    assert (
        await client.put(f"{RECIPES}/{kebab['id']}", json=body, headers=cashier)
    ).status_code == 403


async def test_only_food_shops_get_recipes(client: AsyncClient) -> None:
    seen = {}
    for kind in ("restaurant", "cafe", "bakery", "grocery", "barber"):
        s = await signup_tenant(client, name=f"محل {kind}", business_type=kind)
        me = (await client.get("/api/v1/me", headers=s.auth)).json()
        seen[kind] = me["profile"]["recipes"]
    assert seen == {
        "restaurant": True,
        "cafe": True,
        "bakery": True,
        "grocery": False,
        "barber": False,
    }


async def test_recipes_list_shows_cost_per_dish(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مطعم القائمة", business_type="restaurant")
    kebab, res = await _kebab_recipe(client, s)
    assert res.status_code == 200, res.text
    items = (await client.get(RECIPES, headers=s.auth)).json()["items"]
    row = next(i for i in items if i["name"] == "كباب لحم")
    assert (row["cost"], row["lines"], row["price"]) == (1250, 2, kebab["price"])
    hummus = next(i for i in items if i["name"] == "حمص")
    assert (hummus["cost"], hummus["lines"]) == (None, 0)
