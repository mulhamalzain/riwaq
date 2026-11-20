"""M8.4 part 2: catalog operations through the assistant (owner decision 2026-11-20):
create_product and update_price go preview -> apply -> undo; promotions and loyalty rules are
recognised but answered with a fixed «not available yet» text (M12)."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient

from app.ai.assistant import propose
from app.config_engine.templates import template_config
from tests.api_helpers import signup_tenant

UNAVAILABLE = "هذه الميزة ستتوفر بعد تفعيل وحدة العروض والولاء."


async def _catalog(client: AsyncClient, auth: dict[str, str]) -> dict[str, Any]:
    body: dict[str, Any] = (await client.get("/api/v1/catalog", headers=auth)).json()
    return body


def _by_name(catalog: dict[str, Any], name: str) -> dict[str, Any] | None:
    return next((p for p in catalog["products"] if p["name"] == name), None)


async def _apply(client: AsyncClient, auth: dict[str, str], text: str) -> dict[str, Any]:
    proposal = (await client.post("/api/v1/ai/propose", json={"text": text}, headers=auth)).json()
    assert proposal["kind"] == "catalog", proposal
    res = await client.post(
        "/api/v1/ai/apply", json={"proposal_id": proposal["proposal_id"]}, headers=auth
    )
    assert res.status_code == 200, res.text
    out: dict[str, Any] = {"proposal": proposal, "applied": res.json()}
    return out


async def test_create_product_preview_apply_undo(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى الكرك", business_type="cafe")
    proposal = (
        await client.post(
            "/api/v1/ai/propose",
            json={"text": "أضف منتج كرك بـ 5 ريال في قسم المشروبات الحارة"},
            headers=s.auth,
        )
    ).json()
    assert proposal["kind"] == "catalog"
    assert proposal["title"] == "سأقوم بما يلي:"
    assert proposal["lines"] == ["إضافة منتج «كرك» بسعر 5.00 ر.س في قسم «المشروبات الحارة»."]
    assert _by_name(await _catalog(client, s.auth), "كرك") is None  # nothing applied yet

    res = await client.post(
        "/api/v1/ai/apply", json={"proposal_id": proposal["proposal_id"]}, headers=s.auth
    )
    assert res.status_code == 200 and res.json()["message"] == "تم التطبيق"
    catalog = await _catalog(client, s.auth)
    product = _by_name(catalog, "كرك")
    assert product is not None and product["price"] == 500
    category = next(c for c in catalog["categories"] if c["id"] == product["category_id"])
    assert category["name"] == "المشروبات الحارة"

    undo = await client.post(
        "/api/v1/ai/undo", json={"token": res.json()["undo_token"]}, headers=s.auth
    )
    assert undo.status_code == 200
    assert _by_name(await _catalog(client, s.auth), "كرك") is None


async def test_update_price_by_delta_then_undo(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى السعر", business_type="cafe")
    before = _by_name(await _catalog(client, s.auth), "لاتيه")  # template sample product
    assert before is not None
    old, new = before["price"], before["price"] + 200
    out = await _apply(client, s.auth, "ارفع سعر اللاتيه ريالين")
    fmt = lambda h: f"{h // 100}.{h % 100:02d} ر.س"  # noqa: E731
    assert out["proposal"]["lines"] == [f"تغيير سعر «لاتيه» من {fmt(old)} إلى {fmt(new)}."]
    assert _by_name(await _catalog(client, s.auth), "لاتيه")["price"] == new  # type: ignore[index]
    undo = await client.post(
        "/api/v1/ai/undo", json={"token": out["applied"]["undo_token"]}, headers=s.auth
    )
    assert undo.status_code == 200
    assert _by_name(await _catalog(client, s.auth), "لاتيه")["price"] == old  # type: ignore[index]


async def test_ambiguous_product_name_is_not_guessed(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى التكرار", business_type="cafe")
    await client.post("/api/v1/products", json={"name": "لاتيه", "price": 1500}, headers=s.auth)
    body = (
        await client.post(
            "/api/v1/ai/propose", json={"text": "ارفع سعر اللاتيه ريالين"}, headers=s.auth
        )
    ).json()
    assert body == {"kind": "refusal", "message": "لم أجد منتجًا بهذا الاسم في المنتجات."}


async def test_unknown_product_is_reported_not_guessed(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى المجهول", business_type="cafe")
    body = (
        await client.post(
            "/api/v1/ai/propose", json={"text": "ارفع سعر الزنجبيل ريال"}, headers=s.auth
        )
    ).json()
    assert body == {"kind": "refusal", "message": "لم أجد منتجًا بهذا الاسم في المنتجات."}


async def test_price_cannot_go_below_zero(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى الصفر", business_type="cafe")
    await client.post("/api/v1/products", json={"name": "موكا", "price": 50}, headers=s.auth)
    body = (
        await client.post(
            "/api/v1/ai/propose", json={"text": "نزل سعر الموكا ريال"}, headers=s.auth
        )
    ).json()
    assert body["kind"] == "refusal"
    assert body["message"] == "لا يمكن أن يكون السعر أقل من صفر."


async def test_promotion_and_loyalty_are_not_available_yet(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى العروض", business_type="cafe")
    for text in ("سوّ خصم 15 بالمية على كل العصيرات", "فعّل نظام الولاء: كل 6 أكواب السابع مجانًا"):
        body = (await client.post("/api/v1/ai/propose", json={"text": text}, headers=s.auth)).json()
        assert body == {"kind": "unavailable", "message": UNAVAILABLE}
    versions = (await client.get("/api/v1/config/versions", headers=s.auth)).json()["items"]
    assert len(versions) == 1  # nothing applied


class _Scripted:
    name = "scripted"

    def __init__(self, out: dict[str, Any]) -> None:
        self.out = out

    def model_for(self, role: str) -> str:
        return "scripted"

    async def complete_json(
        self, role: str, system: str, user: str, context: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        return dict(self.out)


async def test_mixed_promotion_with_product_is_still_unavailable() -> None:
    out = {"intent": "catalog", "ops": [
        {"op": "create_product", "name": "كرك", "price": 500},
        {"op": "create_promotion", "label": "خصم", "percent": 10},
    ]}  # fmt: skip
    result = await propose(_Scripted(out), template_config("cafe"), "أضف كرك وسوّ خصم")
    assert result["kind"] == "unavailable"
    assert result["message"] == UNAVAILABLE
