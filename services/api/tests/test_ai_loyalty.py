"""M12.b (PRD 10, op update_loyalty_rule; owner batch 2026-12-14). Loyalty is built (M12.1,
M12.2), so the assistant now turns «كل N من المنتج والتالي مجانًا» into a stamp card and
«N نقطة لكل ريال» into the points program. Same flow as every edit: a preview from server
templates, «تطبيق», then «تراجع» within 15 s. Applying needs the permission the owner needs by
hand (settings.edit). A product name it cannot find is refused, never guessed."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient

from tests.api_helpers import FakeSms, Session, signup_tenant
from tests.test_ai_api import _staff_auth

AI = "/api/v1/ai"


async def _propose(client: AsyncClient, headers: dict[str, str], text: str) -> dict[str, Any]:
    res = await client.post(f"{AI}/propose", json={"text": text}, headers=headers)
    assert res.status_code == 200, res.text
    return dict(res.json())


async def _apply(client: AsyncClient, s: Session, proposal: dict[str, Any]) -> dict[str, Any]:
    res = await client.post(
        f"{AI}/apply", json={"proposal_id": proposal["proposal_id"]}, headers=s.auth
    )
    assert res.status_code == 200, res.text
    return dict(res.json())


async def test_a_stamp_card_from_a_sentence_preview_apply_undo(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى ولاء المساعد", business_type="cafe")
    proposal = await _propose(client, s.auth, "فعّل الولاء: كل 6 لاتيه والسابع مجانًا")
    assert proposal["kind"] == "catalog"
    assert proposal["lines"] == ["إضافة بطاقة أختام: كل 6 من «لاتيه» والتالي مجانًا."]
    assert (await client.get("/api/v1/loyalty/rewards", headers=s.auth)).json()["items"] == []

    done = await _apply(client, s, proposal)
    cards = (await client.get("/api/v1/loyalty/rewards", headers=s.auth)).json()["items"]
    assert [(c["name"], c["stamps_needed"], c["active"]) for c in cards] == [
        ("كل 6 من «لاتيه» والتالي مجانًا", 6, True)
    ]
    undone = await client.post(f"{AI}/undo", json={"token": done["undo_token"]}, headers=s.auth)
    assert undone.status_code == 200, undone.text
    cards = (await client.get("/api/v1/loyalty/rewards", headers=s.auth)).json()["items"]
    assert [c["active"] for c in cards] == [False]


async def test_points_from_a_sentence_and_undo_restores_the_old_program(
    client: AsyncClient,
) -> None:
    s = await signup_tenant(client, name="بقالة نقاط المساعد", business_type="grocery")
    proposal = await _propose(client, s.auth, "فعّل نقاط الولاء: 2 نقطة لكل ريال")
    assert proposal["lines"] == ["تفعيل نقاط الولاء: 2 نقطة لكل ريال."]
    done = await _apply(client, s, proposal)
    program = (await client.get("/api/v1/loyalty", headers=s.auth)).json()
    assert (program["enabled"], program["points_per_riyal"]) == (True, 2)
    await client.post(f"{AI}/undo", json={"token": done["undo_token"]}, headers=s.auth)
    program = (await client.get("/api/v1/loyalty", headers=s.auth)).json()
    assert (program["enabled"], program["points_per_riyal"]) == (False, 1)


async def test_unknown_product_is_refused_and_apply_needs_settings_permission(
    client: AsyncClient, sms: FakeSms
) -> None:
    owner = await signup_tenant(client, name="مقهى رفض الولاء", business_type="cafe")
    unknown = await _propose(client, owner.auth, "فعّل نظام الولاء: كل 6 أكواب السابع مجانًا")
    assert unknown == {
        "kind": "refusal",
        "message": "لم أجد منتجًا أو فئة بهذا الاسم لبطاقة الأختام.",
    }
    res = await client.post(
        "/api/v1/roles",
        json={"key": "pricer", "name": "مسعّر", "permissions": ["ai.use", "catalog.edit"]},
        headers=owner.auth,
    )
    assert res.status_code == 201, res.text
    pricer = await _staff_auth(client, sms, owner, "pricer")
    proposal = await _propose(client, pricer, "فعّل الولاء: كل 6 لاتيه والسابع مجانًا")
    res = await client.post(
        f"{AI}/apply", json={"proposal_id": proposal["proposal_id"]}, headers=pricer
    )
    assert res.status_code == 403
    assert (await client.get("/api/v1/loyalty/rewards", headers=owner.auth)).json()["items"] == []
