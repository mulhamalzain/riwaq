"""M9.5b (PRD 13.3, 18.2 path 5): the home screen warns about items that expired or expire within
the days set on the entity («متابعة الصلاحية»: 7). Counted by the server in Riyadh dates."""

from __future__ import annotations

from datetime import timedelta

from httpx import AsyncClient

from app.reports.service import riyadh_today
from tests.api_helpers import Session, signup_tenant

ITEMS = "/api/v1/records/expiry_item"


async def _item(client: AsyncClient, s: Session, name: str, in_days: int) -> None:
    day = (riyadh_today() + timedelta(days=in_days)).isoformat()
    res = await client.post(
        ITEMS, json={"data": {"item_name": name, "expires_on": day}}, headers=s.auth
    )
    assert res.status_code == 201, res.text


async def _alerts(client: AsyncClient, s: Session) -> list[dict[str, object]]:
    res = await client.get("/api/v1/reports/home", headers=s.auth)
    assert res.status_code == 200, res.text
    return list(res.json()["alerts"])


async def test_home_counts_items_expired_or_expiring_soon(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة الصلاحية", business_type="grocery")
    assert await _alerts(client, s) == []  # nothing to warn about: no card
    await _item(client, s, "زبادي", -1)  # already expired
    await _item(client, s, "حليب", 3)
    await _item(client, s, "تونة", 7)  # the last day still counts
    await _item(client, s, "أرز", 30)
    assert await _alerts(client, s) == [
        {"entity": "expiry_item", "view": "expiry_list", "days": 7, "count": 3}
    ]


async def test_other_shops_items_are_not_counted(client: AsyncClient) -> None:
    a = await signup_tenant(client, name="بقالة أ", business_type="grocery")
    b = await signup_tenant(client, name="بقالة ب", business_type="grocery")
    await _item(client, a, "زبادي", 1)
    assert await _alerts(client, b) == []


async def test_expiry_needs_a_date_field(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة الإعداد", business_type="grocery")
    draft = (await client.get("/api/v1/config/draft", headers=s.auth)).json()
    item = next(e for e in draft["config"]["entities"] if e["key"] == "expiry_item")
    item["expiry"]["date_field"] = "item_name"
    res = await client.put(
        "/api/v1/config/draft",
        json={"config": draft["config"], "draft_version": draft["draft_version"]},
        headers=s.auth,
    )
    assert res.status_code == 422
    assert "تاريخ الانتهاء" in res.text
