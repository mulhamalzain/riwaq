"""M12.a for the assistant (PRD 10, op create_promotion; owner batch 2026-12-15). Promotions are
built, so «خصم 20٪ على لاتيه من 15:00 إلى 17:00» becomes an automatic promotion. Same flow as
every edit: a preview from server templates, «تطبيق», then «تراجع» within 15 s (refused once a
sale used it). Applying needs the permission the owner needs by hand (settings.edit). A product
or category it cannot find is refused, never guessed."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient

from tests.api_helpers import FakeSms, signup_tenant
from tests.test_ai_api import _staff_auth
from tests.test_ai_loyalty import AI, _apply, _propose
from tests.test_pos_api import catalog, key, open_shift, product

PROMOS = "/api/v1/promotions"


async def test_a_promotion_from_a_sentence_preview_apply_undo(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى عروض المساعد", business_type="cafe")
    proposal = await _propose(client, s.auth, "سوّ خصم 20% على لاتيه من 15:00 إلى 17:00")
    assert proposal["kind"] == "catalog"
    assert proposal["lines"] == [
        "إضافة عرض تلقائي «خصم لاتيه»: خصم 20٪ على «لاتيه» من 15:00 إلى 17:00."
    ]
    assert (await client.get(PROMOS, headers=s.auth)).json()["items"] == []

    done = await _apply(client, s, proposal)
    items = (await client.get(PROMOS, headers=s.auth)).json()["items"]
    assert [(p["name"], p["kind"], p["value"], p["target"], p["start_time"], p["end_time"],
             p["active"]) for p in items] == [
        ("خصم لاتيه", "percent", 20, "لاتيه", "15:00", "17:00", True)
    ]  # fmt: skip
    undone = await client.post(f"{AI}/undo", json={"token": done["undo_token"]}, headers=s.auth)
    assert undone.status_code == 200, undone.text
    assert (await client.get(PROMOS, headers=s.auth)).json()["items"] == []


async def test_an_amount_on_a_category_and_on_everything(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى المبالغ", business_type="cafe")
    on_category = await _propose(client, s.auth, "خصم 3 ريال على الحلا")
    assert on_category["lines"] == [
        "إضافة عرض تلقائي «خصم الحلا»: خصم 3.00 ر.س للقطعة على «الحلا»."
    ]
    everything = await _propose(client, s.auth, "خصم 10% على كل المنتجات")
    assert everything["lines"] == ["إضافة عرض تلقائي «خصم كل المنتجات»: خصم 10٪ على كل المنتجات."]


async def test_undo_is_refused_once_a_sale_used_the_promotion(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى العرض المستخدم", business_type="cafe")
    done = await _apply(client, s, await _propose(client, s.auth, "خصم 10% على كل المنتجات"))
    promo: dict[str, Any] = (await client.get(PROMOS, headers=s.auth)).json()["items"][0]
    latte = product(await catalog(client, s), "لاتيه")
    await open_shift(client, s)
    off = (latte["price"] * 10 + 50) // 100
    sale = await client.post(
        "/api/v1/sales",
        json={
            "idempotency_key": key(),
            "items": [{"product_id": latte["id"], "qty_milli": 1000, "promotion_id": promo["id"]}],
            "payments": [{"method": "cash", "amount": latte["price"] - off}],
        },
        headers=s.auth,
    )
    assert sale.status_code == 201, sale.text
    undone = await client.post(f"{AI}/undo", json={"token": done["undo_token"]}, headers=s.auth)
    assert (undone.status_code, undone.json()["message"]) == (
        409,
        "لا يمكن التراجع لأن العرض استُخدم في عملية بيع.",
    )
    assert len((await client.get(PROMOS, headers=s.auth)).json()["items"]) == 1


async def test_unknown_target_is_refused_and_apply_needs_settings_permission(
    client: AsyncClient, sms: FakeSms
) -> None:
    owner = await signup_tenant(client, name="مقهى رفض العروض", business_type="cafe")
    unknown = await _propose(client, owner.auth, "خصم 20% على بيتزا")
    assert unknown == {"kind": "refusal", "message": "لم أجد منتجًا أو فئة بهذا الاسم للعرض."}
    res = await client.post(
        "/api/v1/roles",
        json={"key": "pricer", "name": "مسعّر", "permissions": ["ai.use", "catalog.edit"]},
        headers=owner.auth,
    )
    assert res.status_code == 201, res.text
    pricer = await _staff_auth(client, sms, owner, "pricer")
    proposal = await _propose(client, pricer, "خصم 20% على لاتيه")
    res = await client.post(
        f"{AI}/apply", json={"proposal_id": proposal["proposal_id"]}, headers=pricer
    )
    assert res.status_code == 403
    assert (await client.get(PROMOS, headers=owner.auth)).json()["items"] == []


async def test_today_only_and_afternoon_hours(client: AsyncClient) -> None:
    from datetime import UTC, datetime
    from zoneinfo import ZoneInfo

    s = await signup_tenant(client, name="مقهى اليوم", business_type="cafe")
    today = datetime.now(UTC).astimezone(ZoneInfo("Asia/Riyadh")).date().isoformat()
    proposal = await _propose(client, s.auth, "خصم ريالين على الحلا اليوم")
    assert proposal["lines"] == [
        "إضافة عرض تلقائي «خصم الحلا»: خصم 2.00 ر.س للقطعة على «الحلا» اليوم فقط."
    ]
    await _apply(client, s, proposal)
    made = (await client.get(PROMOS, headers=s.auth)).json()["items"][0]
    assert (made["starts_on"], made["ends_on"]) == (today, today)
    afternoon = await _propose(client, s.auth, "خصم 10٪ على الحلا من 4 إلى 6 العصر")
    assert afternoon["lines"] == [
        "إضافة عرض تلقائي «خصم الحلا»: خصم 10٪ على «الحلا» من 16:00 إلى 18:00."
    ]
