"""M9.6 (PRD 11.3, 18.2 path 7): «نشاط آخر». The owner describes the business and picks what they
need; the system is built from existing parts only, by fixed rules (no model), shown for review,
then created. Needs that are not built yet are not accepted."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient

from tests.api_helpers import FakeSms, login_with_otp, new_phone

HONEY = "نبيع العسل ونوصّله للبيوت، وعندنا اشتراك شهري"


async def _user(client: AsyncClient) -> dict[str, str]:
    sms: FakeSms = client._riwaq_sms  # type: ignore[attr-defined]
    return (await login_with_otp(client, sms, new_phone())).auth


async def test_preview_lists_the_parts_for_the_needs(client: AsyncClient) -> None:
    auth = await _user(client)
    res = await client.post(
        "/api/v1/tenants/preview",
        json={"needs": ["pos", "delivery", "subscriptions", "credit"]},
        headers=auth,
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert [s["title"] for s in body["screens"]] == ["طلبات التوصيل", "الاشتراكات"]
    assert body["modules"] == ["pos", "catalog"]
    assert body["payment_methods"] == ["cash", "card", "transfer", "credit"]


async def test_the_shop_is_built_from_the_needs(client: AsyncClient) -> None:
    auth = await _user(client)
    res = await client.post(
        "/api/v1/tenants",
        json={
            "name": "عسل الجبل",
            "business_type": "other",
            "description": HONEY,
            "needs": ["pos", "delivery", "subscriptions", "credit"],
        },
        headers=auth,
    )
    assert res.status_code == 201, res.text
    owner = {"Authorization": f"Bearer {res.json()['access_token']}"}
    config: dict[str, Any] = (await client.get("/api/v1/config", headers=owner)).json()["config"]
    entities = {e["key"] for e in config["entities"]}
    assert {"delivery", "membership"} <= entities
    assert "expiry_item" not in entities  # not asked for
    assert config["pos"]["payment_methods"] == ["cash", "card", "transfer", "credit"]
    assert "inventory" not in config["modules"]


async def test_needs_that_are_not_built_are_refused(client: AsyncClient) -> None:
    auth = await _user(client)
    for need in ("loyalty", "storefront", "quotations"):
        res = await client.post("/api/v1/tenants/preview", json={"needs": [need]}, headers=auth)
        assert res.status_code == 422, need


async def test_needs_belong_to_other_only(client: AsyncClient) -> None:
    auth = await _user(client)
    res = await client.post(
        "/api/v1/tenants",
        json={"name": "مقهى", "business_type": "cafe", "needs": ["delivery"]},
        headers=auth,
    )
    assert res.status_code == 422
