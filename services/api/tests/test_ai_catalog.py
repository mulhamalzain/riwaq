"""M8.4 part 2: catalog operations through the assistant (owner decision 2026-11-20):
create_product and update_price go preview -> apply -> undo; promotions and loyalty rules are
recognised but answered with a fixed «not available yet» text (M12)."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient

from app.ai.assistant import propose
from app.config_engine.templates import template_config
from tests.api_helpers import signup_tenant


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


async def test_a_promotion_on_an_unknown_name_and_loyalty_on_an_unknown_name_are_refused(
    client: AsyncClient,
) -> None:
    s = await signup_tenant(client, name="مقهى العروض", business_type="cafe")
    # M12.a: promotions are built; «كل العصيرات» is not a product or category here.
    text = "سوّ خصم 15 بالمية على كل العصيرات"
    body = (await client.post("/api/v1/ai/propose", json={"text": text}, headers=s.auth)).json()
    assert body == {"kind": "refusal", "message": "لم أجد منتجًا أو فئة بهذا الاسم للعرض."}
    # M12.b: loyalty is built; «أكواب» is not a product or category here, so it is refused.
    text = "فعّل نظام الولاء: كل 6 أكواب السابع مجانًا"
    body = (await client.post("/api/v1/ai/propose", json={"text": text}, headers=s.auth)).json()
    assert body == {
        "kind": "refusal",
        "message": "لم أجد منتجًا أو فئة بهذا الاسم لبطاقة الأختام.",
    }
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


async def test_a_product_and_a_promotion_in_one_request_go_to_one_preview() -> None:
    out = {"intent": "catalog", "ops": [
        {"op": "create_product", "name": "كرك", "price": 500},
        {"op": "create_promotion", "label": "خصم", "percent": 10},
    ]}  # fmt: skip
    result = await propose(_Scripted(out), template_config("cafe"), "أضف كرك وسوّ خصم")
    assert result["kind"] == "catalog"
    assert [op["op"] for op in result["ops"]] == ["create_product", "create_promotion"]


# ------------------------------------------- name normalisation (owner, 2026-11-20)


def test_name_key_normalises_article_hamza_taa_alef_and_diacritics() -> None:
    from app.ai.catalog import name_key

    assert name_key("اللاتيه") == name_key("لاتيه")
    assert name_key("الكرك") == name_key("كرك")
    assert name_key("آيس لاتيه") == name_key("ايس لاتيه")
    assert name_key("كيكة") == name_key("كيكه")
    assert name_key("حلوى") == name_key("حلوي")
    assert name_key("قَهْوَة") == name_key("قهوه")
    assert name_key("أمريكانو") == name_key("امريكانو")
    assert name_key("لاتيه") != name_key("آيس لاتيه")


async def test_exact_name_wins_over_a_longer_name(client: AsyncClient) -> None:
    """«اللاتيه» -> «لاتيه», never «آيس لاتيه» (both exist in the cafe template)."""
    s = await signup_tenant(client, name="مقهى التطبيع", business_type="cafe")
    cat = await _catalog(client, s.auth)
    assert _by_name(cat, "لاتيه") and _by_name(cat, "آيس لاتيه")
    body = (
        await client.post(
            "/api/v1/ai/propose", json={"text": "ارفع سعر اللاتيه ريالين"}, headers=s.auth
        )
    ).json()
    assert body["kind"] == "catalog"
    assert body["lines"][0].startswith("تغيير سعر «لاتيه» من")


async def test_article_is_ignored_karak(client: AsyncClient) -> None:
    """«الكرك» finds «كرك» even though «شاي كرك» also exists."""
    s = await signup_tenant(client, name="مقهى الكرك٢", business_type="cafe")
    await client.post("/api/v1/products", json={"name": "كرك", "price": 300}, headers=s.auth)
    body = (
        await client.post(
            "/api/v1/ai/propose", json={"text": "ارفع سعر الكرك ريال"}, headers=s.auth
        )
    ).json()
    assert body["kind"] == "catalog"
    assert body["lines"] == ["تغيير سعر «كرك» من 3.00 ر.س إلى 4.00 ر.س."]


# ------------------------------- undo refused once the new product was sold


async def test_undo_create_refused_after_the_product_was_sold(client: AsyncClient) -> None:
    import secrets

    s = await signup_tenant(client, name="مقهى البيع", business_type="cafe")
    out = await _apply(client, s.auth, "أضف منتج سحلب بـ 8 ريال")
    sahlab = _by_name(await _catalog(client, s.auth), "سحلب")
    assert sahlab is not None
    opened = await client.post("/api/v1/shifts/open", json={"opening_float": 0}, headers=s.auth)
    assert opened.status_code == 201
    sale = await client.post(
        "/api/v1/sales",
        json={
            "idempotency_key": secrets.token_hex(8),
            "order_type": "takeaway",
            "items": [{"product_id": sahlab["id"], "qty_milli": 1000}],
            "payments": [{"method": "cash", "amount": sahlab["price"]}],
        },
        headers=s.auth,
    )
    assert sale.status_code == 201, sale.text
    undo = await client.post(
        "/api/v1/ai/undo", json={"token": out["applied"]["undo_token"]}, headers=s.auth
    )
    assert undo.status_code == 409
    assert undo.json()["message"] == "لا يمكن التراجع لأن المنتج استُخدم في عملية بيع."
    assert _by_name(await _catalog(client, s.auth), "سحلب") is not None
