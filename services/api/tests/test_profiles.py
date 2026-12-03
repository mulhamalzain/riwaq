"""UX-1.2 to 1.4: everything a shop sees fits its business type, and nothing unbuilt is offered."""

from __future__ import annotations

import json
from typing import Any

import pytest
from httpx import AsyncClient

from app.config_engine.templates import business_types, template_catalog, template_config
from app.config_engine.templates import templates_dir as tdir
from app.config_engine.validate import validate_config
from tests.api_helpers import signup_tenant
from tests.test_pos_api import catalog

TYPES = sorted(business_types())
PROFILES: dict[str, Any] = json.loads((tdir() / "profiles.json").read_text("utf-8"))["types"]
GALLERY = {
    i["id"] for i in json.loads((tdir() / "gallery.json").read_text("utf-8"))["items"]
}  # fmt: skip
SAMPLE = ["restaurant", "barber", "tailor_men", "car_wash", "grocery"]


def _entity(cfg: dict[str, Any], key: str) -> dict[str, Any]:
    return next(e for e in cfg["entities"] if e["key"] == key)


@pytest.mark.parametrize("key", TYPES)
def test_every_type_has_a_valid_config_and_fitting_starter_items(key: str) -> None:
    cfg = template_config(key)
    validate_config(cfg)
    product = _entity(cfg, "product")
    service = PROFILES[key]["kind"] == "service"
    assert product["label"] == ("خدمة" if service else "منتج")
    assert product["label_plural"] == ("الخدمات" if service else "المنتجات")
    assert next(f for f in product["fields"] if f["key"] == "name")["label"] == (
        "اسم الخدمة" if service else "اسم المنتج"
    )
    view = next(v for v in cfg["views"] if v["key"] == "products")
    assert view["label"] == product["label_plural"]
    products = template_catalog(key).get("products", [])
    assert (len(products) >= 4) == (key != "other")
    assert set(PROFILES[key]["screens"]) <= GALLERY


def test_screens_belong_to_the_right_businesses_only() -> None:
    owners = {g: {k for k in TYPES if g in PROFILES[k]["screens"]} for g in GALLERY}
    assert owners["measurements"] == {"tailor_men", "tailor_women"}
    assert owners["car_queue"] == {"car_wash"}
    assert owners["chair_booking"] == {"barber", "ladies_salon"}
    assert owners["tailor_orders"] == {"tailor_men", "tailor_women"}
    assert owners["laundry_orders"] == {"laundry"}
    assert owners["car_repairs"] == {"car_workshop"}
    assert owners["device_repairs"] == {"phone_repair"}
    assert owners["memberships"] == {"gym"}
    assert owners["rentals"] == {"equipment_rental"}
    assert "restaurant" in owners["deliveries"] and "barber" not in owners["deliveries"]
    assert "grocery" in owners["expiry"] and "car_wash" not in owners["expiry"]


ITEMS = {i["id"]: i for i in json.loads((tdir() / "gallery.json").read_text("utf-8"))["items"]}


@pytest.mark.parametrize("key", [k for k in TYPES if k != "cafe"])  # cafe has its own template
def test_a_new_shop_starts_with_its_screens(key: str) -> None:
    """M9.1: the screens that fit the business are ready from the first day, in the menu."""
    cfg = template_config(key)
    views = {v["key"]: v for v in cfg["views"]}
    menu = [n["view"] for n in cfg["navigation"]]
    for screen in PROFILES[key]["screens"]:
        item = ITEMS[screen]
        assert _entity(cfg, item["entity"]["key"])["fields"]
        for view in item["views"]:
            assert views[view["key"]]["entity"] == item["entity"]["key"]
            assert (view["key"] in menu) == (view["type"] != "form")
    allowed = {"products", "customers", "invoices"} | {
        v["key"] for s in PROFILES[key]["screens"] for v in ITEMS[s]["views"]
    }
    assert set(menu) <= allowed  # nothing of another business


def test_prd_business_details() -> None:
    """PRD 11.2 mandatory examples (what can be built from today's parts)."""

    def labels(key: str, entity: str) -> list[str]:
        return [f["label"] for f in _entity(template_config(key), entity)["fields"]]

    def stages(key: str, entity: str) -> list[str]:
        fields = _entity(template_config(key), entity)["fields"]
        return [o["label"] for f in fields if f["key"] == "stage" for o in f["options"]]

    assert {"رقم اللوحة", "نوع السيارة", "اللون"} <= set(labels("car_wash", "car_visit"))
    wash = ["في الانتظار", "قيد الغسيل", "جاهزة", "سُلّمت"]
    assert stages("car_wash", "car_visit") == wash
    assert stages("tailor_men", "tailor_order") == ["قص", "خياطة", "تشطيب", "جاهز", "سُلّم"]
    assert {"العربون", "المتبقي", "تاريخ التسليم", "صورة القماش"} <= set(
        labels("tailor_women", "tailor_order")
    )


def test_every_service_business_has_a_screen_of_its_own() -> None:
    bare = [k for k in TYPES if PROFILES[k]["kind"] == "service" and not PROFILES[k]["screens"]]
    assert bare in ([], ["key_cutting"])  # keys are cut on the spot: the cashier is enough


async def test_unknown_type_gets_the_base_and_never_reads_another_file(client: AsyncClient) -> None:
    for odd in ("gallery", "profiles", "business_types", "spaceship"):
        s = await signup_tenant(client, name="محل", business_type=odd)
        cfg = (await client.get("/api/v1/config", headers=s.auth)).json()["config"]
        assert [e["key"] for e in cfg["entities"]] == ["product", "customer", "invoice"], odd
        assert (await catalog(client, s))["products"] == []


@pytest.mark.parametrize("key", SAMPLE)
async def test_new_shop_sees_its_own_items_and_working_suggestions(
    client: AsyncClient, key: str
) -> None:
    s = await signup_tenant(client, name="محل التجربة", business_type=key)
    names = {p["name"] for p in (await catalog(client, s))["products"]}
    assert names == {p["name"] for p in PROFILES[key]["catalog"]["products"]}
    for ask in PROFILES[key]["ask"]:
        res = await client.post("/api/v1/ai/propose", json={"text": ask}, headers=s.auth)
        assert res.status_code == 200, res.text
        assert res.json()["kind"] in ("preview", "catalog", "report"), (ask, res.json())
    # Services are never «low on stock».
    home = (await client.get("/api/v1/reports/home", headers=s.auth)).json()["metrics"]
    low = next((m for m in home if m["key"] == "low_stock"), None)
    if PROFILES[key]["kind"] == "service":
        assert low is None
    else:
        assert low is not None and low["items"] == []  # nothing recorded yet: unknown, not low


async def test_me_lists_the_users_shops(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="الأول", business_type="barber")
    res = await client.post(
        "/api/v1/tenants", json={"name": "الثاني", "business_type": "grocery"}, headers=s.auth
    )
    auth = {"Authorization": f"Bearer {res.json()['access_token']}"}
    me = (await client.get("/api/v1/me", headers=auth)).json()
    assert {t["name"] for t in me["tenants"]} == {"الأول", "الثاني"}
    assert {t["business_type"] for t in me["tenants"]} == {"barber", "grocery"}
    assert me["tenant"]["business_type_name"] == "بقالة وتموينات"


async def test_starter_items_can_be_added_later_once(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="خياط", business_type="tailor_men")
    await client.post("/api/v1/products/delete-samples", headers=s.auth)
    res = await client.post("/api/v1/data/products/add-samples", headers=s.auth)
    # M9.8b: the tailor's starter list grew to 10 items; the count comes from the template.
    from app.config_engine.templates import template_catalog

    expected = len(template_catalog("tailor_men")["products"])
    assert expected == 10
    assert res.status_code == 200 and res.json()["added"] == expected
    items = (await client.get("/api/v1/data/products", headers=s.auth)).json()["items"]
    assert "تفصيل ثوب رسمي" in {i["data"]["name"] for i in items}
    again = await client.post("/api/v1/data/products/add-samples", headers=s.auth)
    assert again.status_code == 409  # only for an empty list
