"""M8.4: assistant API — propose (nothing applied), apply (snapshot + publish with source
«ai»), undo within 15 seconds, tenant isolation of proposals (PRD 10.2 steps 4-6)."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.api_helpers import signup_tenant

TEXT = "أخفِ حقل الباركود من المنتجات"


async def _propose(client: AsyncClient, auth: dict[str, str], text: str = TEXT):  # type: ignore[no-untyped-def]
    return await client.post("/api/v1/ai/propose", json={"text": text}, headers=auth)


async def test_propose_returns_preview_and_changes_nothing(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى المساعد", business_type="cafe")
    res = await _propose(client, s.auth)
    assert res.status_code == 200
    body = res.json()
    assert body["kind"] == "preview"
    assert body["title"] == "سأقوم بما يلي:"
    assert body["proposal_id"]
    assert "invalid_outputs" not in body
    versions = (await client.get("/api/v1/config/versions", headers=s.auth)).json()["items"]
    assert len(versions) == 1  # nothing applied without «تطبيق»


async def test_apply_publishes_with_source_ai_then_undo(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى التطبيق", business_type="cafe")
    proposal = (await _propose(client, s.auth)).json()["proposal_id"]
    res = await client.post("/api/v1/ai/apply", json={"proposal_id": proposal}, headers=s.auth)
    assert res.status_code == 200
    body = res.json()
    assert body["message"] == "تم التطبيق"
    assert body["undo_seconds"] == 15 and body["undo_token"]
    config = (await client.get("/api/v1/config", headers=s.auth)).json()["config"]
    product = next(e for e in config["entities"] if e["key"] == "product")
    assert next(f for f in product["fields"] if f["key"] == "barcode")["hidden"] is True
    versions = (await client.get("/api/v1/config/versions", headers=s.auth)).json()["items"]
    assert [v["source"] for v in versions] == ["template", "ai"]

    again = await client.post("/api/v1/ai/apply", json={"proposal_id": proposal}, headers=s.auth)
    assert again.status_code == 404  # a proposal is applied once

    undo = await client.post("/api/v1/ai/undo", json={"token": body["undo_token"]}, headers=s.auth)
    assert undo.status_code == 200
    config = (await client.get("/api/v1/config", headers=s.auth)).json()["config"]
    product = next(e for e in config["entities"] if e["key"] == "product")
    assert not next(f for f in product["fields"] if f["key"] == "barcode").get("hidden")
    versions = (await client.get("/api/v1/config/versions", headers=s.auth)).json()["items"]
    assert [v["source"] for v in versions] == ["template", "ai", "restore"]


async def test_undo_after_window_is_refused(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.ai.router as ai_router

    monkeypatch.setattr(ai_router, "UNDO_SECONDS", 0)
    s = await signup_tenant(client, name="مقهى المهلة", business_type="cafe")
    proposal = (await _propose(client, s.auth)).json()["proposal_id"]
    token = (
        await client.post("/api/v1/ai/apply", json={"proposal_id": proposal}, headers=s.auth)
    ).json()["undo_token"]
    undo = await client.post("/api/v1/ai/undo", json={"token": token}, headers=s.auth)
    assert undo.status_code == 410
    assert undo.json()["message"] == "انتهت مهلة التراجع. تستطيع الاستعادة من النسخ السابقة."


async def test_proposals_are_isolated_between_tenants(client: AsyncClient) -> None:
    a = await signup_tenant(client, name="مقهى أ", business_type="cafe")
    b = await signup_tenant(client, name="مقهى ب", business_type="cafe")
    proposal = (await _propose(client, a.auth)).json()["proposal_id"]
    res = await client.post("/api/v1/ai/apply", json={"proposal_id": proposal}, headers=b.auth)
    assert res.status_code == 404
    versions = (await client.get("/api/v1/config/versions", headers=b.auth)).json()["items"]
    assert len(versions) == 1


async def test_apply_refused_when_designer_has_unpublished_changes(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى المسودة", business_type="cafe")
    draft = (await client.get("/api/v1/config/draft", headers=s.auth)).json()
    cfg = draft["config"]
    cfg["views"][0]["label"] = "الأصناف"
    saved = await client.put(
        "/api/v1/config/draft",
        json={"config": cfg, "draft_version": draft["draft_version"]},
        headers=s.auth,
    )
    assert saved.status_code == 200
    proposal = (await _propose(client, s.auth)).json()["proposal_id"]
    res = await client.post("/api/v1/ai/apply", json={"proposal_id": proposal}, headers=s.auth)
    assert res.status_code == 409
    assert res.json()["message"] == ("توجد تعديلات غير منشورة في المصمّم. انشرها أو تجاهلها أولًا.")


async def test_refusals_and_status_have_no_proposal(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى الرفض", business_type="cafe")
    body = (await _propose(client, s.auth, "رقّني للباقة المتقدمة")).json()
    assert body == {
        "kind": "refusal",
        "message": "لا أستطيع تعديل الصلاحيات أو الاشتراك. تستطيع ذلك من الإعدادات.",
    }


async def test_text_length_is_bounded(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى الطول", business_type="cafe")
    res = await _propose(client, s.auth, "أ" * 1001)
    assert res.status_code == 422


async def test_preview_has_before_and_after(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى المقارنة", business_type="cafe")
    body = (await _propose(client, s.auth)).json()  # hide «الباركود» from products
    compare = body["compare"]
    assert compare[0]["title"] == "منتج"
    assert "الباركود" in compare[0]["before"]
    assert "الباركود" not in compare[0]["after"]
    modules = (await _propose(client, s.auth, "فعّل وحدة المواعيد")).json()["compare"]
    assert modules[0]["title"] == "الوحدات المفعّلة"
    assert "المواعيد" not in modules[0]["before"] and "المواعيد" in modules[0]["after"]


async def _staff_auth(client: AsyncClient, sms, owner, role_key: str) -> dict[str, str]:  # type: ignore[no-untyped-def]
    from tests.api_helpers import login_with_otp, new_phone

    phone = new_phone()
    res = await client.post(
        "/api/v1/staff",
        json={"phone": phone, "display_name": "موظف", "role_key": role_key},
        headers=owner.auth,
    )
    assert res.status_code == 201
    staff = await login_with_otp(client, sms, phone)
    token = (
        await client.post(
            "/api/v1/auth/select-tenant", json={"tenant_id": owner.tenant_id}, headers=staff.auth
        )
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def test_apply_needs_the_same_permission_as_doing_it_by_hand(
    client: AsyncClient, sms
) -> None:  # type: ignore[no-untyped-def]
    """M8.12: «تطبيق» must not bypass roles. A manager (no builder.publish) cannot publish
    screens through the assistant; a role with only ai.use cannot change prices."""
    owner = await signup_tenant(client, name="مقهى الأدوار", business_type="cafe")
    manager = await _staff_auth(client, sms, owner, "manager")
    proposal = (await _propose(client, manager)).json()["proposal_id"]
    res = await client.post("/api/v1/ai/apply", json={"proposal_id": proposal}, headers=manager)
    assert res.status_code == 403
    assert res.json() == {"code": "PERMISSION_DENIED", "message": "ليس لديك صلاحية لهذا الإجراء."}
    versions = (await client.get("/api/v1/config/versions", headers=owner.auth)).json()["items"]
    assert [v["source"] for v in versions] == ["template"]

    res = await client.post(
        "/api/v1/roles",
        json={"key": "helper", "name": "مساعد", "permissions": ["ai.use", "reports.view"]},
        headers=owner.auth,
    )
    assert res.status_code == 201
    helper = await _staff_auth(client, sms, owner, "helper")
    proposal = (await _propose(client, helper, "ارفع سعر اللاتيه ريالين")).json()["proposal_id"]
    res = await client.post("/api/v1/ai/apply", json={"proposal_id": proposal}, headers=helper)
    assert res.status_code == 403

    # The owner (every permission) still applies normally.
    proposal = (await _propose(client, owner.auth)).json()["proposal_id"]
    res = await client.post("/api/v1/ai/apply", json={"proposal_id": proposal}, headers=owner.auth)
    assert res.status_code == 200
