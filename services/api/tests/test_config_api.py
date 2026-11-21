"""Config engine API: template at signup, draft -> publish, versions, restore, conflicts,
locked fields, and custom records validated against the config (PRD 9, 11.1)."""

from __future__ import annotations

import copy
from typing import Any

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.api_helpers import FakeSms, Session, login_with_otp, new_phone, signup_tenant


async def _draft(client: AsyncClient, s: Session) -> tuple[dict[str, Any], int]:
    body = (await client.get("/api/v1/config/draft", headers=s.auth)).json()
    return body["config"], body["draft_version"]


async def _save(client: AsyncClient, s: Session, cfg: dict[str, Any], version: int):  # type: ignore[no-untyped-def]
    return await client.put(
        "/api/v1/config/draft", json={"config": cfg, "draft_version": version}, headers=s.auth
    )


def _entity(cfg: dict[str, Any], key: str) -> dict[str, Any]:
    return next(e for e in cfg["entities"] if e["key"] == key)


async def test_signup_applies_cafe_template_as_version_1(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى القالب", business_type="cafe")
    res = await client.get("/api/v1/config", headers=s.auth)
    assert res.status_code == 200
    body = res.json()
    assert body["version"] == 1
    assert body["config"]["business_type"] == "cafe"
    assert "kds" in body["config"]["modules"]
    versions = (await client.get("/api/v1/config/versions", headers=s.auth)).json()["items"]
    assert [(v["version"], v["source"]) for v in versions] == [(1, "template")]


async def test_unknown_business_type_gets_base_template(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="محل عسل", business_type="honey_shop")
    cfg = (await client.get("/api/v1/config", headers=s.auth)).json()["config"]
    assert cfg["business_type"] == "honey_shop"
    assert [e["key"] for e in cfg["entities"]] == ["product", "customer", "invoice"]


async def test_draft_then_publish_with_arabic_change_list(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى المسودة", business_type="cafe")
    cfg, version = await _draft(client, s)
    _entity(cfg, "external_order")["fields"].append(
        {"key": "plate", "label": "رقم اللوحة", "type": "plate_sa", "show_in": ["list"]}
    )
    res = await _save(client, s, cfg, version)
    assert res.status_code == 200, res.text
    assert res.json()["draft_version"] == version + 1
    published = (await client.get("/api/v1/config", headers=s.auth)).json()
    assert "plate" not in [
        f["key"] for f in _entity(published["config"], "external_order")["fields"]
    ]
    diff = (await client.get("/api/v1/config/diff", headers=s.auth)).json()["changes"]
    assert "إضافة حقل «رقم اللوحة» إلى «طلب خارجي»" in diff
    res = await client.post(
        "/api/v1/config/publish", json={"draft_version": version + 1}, headers=s.auth
    )
    assert res.status_code == 200
    assert res.json()["version"] == 2
    published = (await client.get("/api/v1/config", headers=s.auth)).json()
    assert published["version"] == 2
    assert "plate" in [f["key"] for f in _entity(published["config"], "external_order")["fields"]]


async def test_stale_draft_is_a_conflict(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى التعارض", business_type="cafe")
    cfg, version = await _draft(client, s)
    assert (await _save(client, s, cfg, version)).status_code == 200
    res = await _save(client, s, cfg, version)
    assert res.status_code == 409
    assert res.json() == {
        "code": "DRAFT_CONFLICT",
        "message": "عدّل شخص آخر هذه المسودة قبل قليل. حدّث الصفحة لترى آخر نسخة.",
    }


async def test_invalid_draft_lists_arabic_problems(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى الخطأ", business_type="cafe")
    cfg, version = await _draft(client, s)
    cfg["navigation"].append({"view": "nowhere", "icon": "x"})
    res = await _save(client, s, cfg, version)
    assert res.status_code == 422
    body = res.json()
    assert body["code"] == "CONFIG_INVALID"
    assert body["problems"][0]["message"] == "القائمة تشير إلى شاشة غير موجودة."


async def test_locked_field_cannot_be_removed(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى الضريبة", business_type="cafe")
    cfg, version = await _draft(client, s)
    invoice = _entity(cfg, "invoice")
    invoice["fields"] = [f for f in invoice["fields"] if f["key"] != "vat_number"]
    res = await _save(client, s, cfg, version)
    assert res.status_code == 422
    assert res.json()["problems"][0]["message"] == (
        "هذا الحقل مطلوب نظاميًا ولا يمكن حذفه. تستطيع إخفاءه من هذه الشاشة فقط."
    )


async def test_restore_and_reset_create_new_versions(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى النسخ", business_type="cafe")
    original = (await client.get("/api/v1/config", headers=s.auth)).json()["config"]
    cfg, version = await _draft(client, s)
    cfg["navigation"] = cfg["navigation"][:1]
    await _save(client, s, cfg, version)
    await client.post("/api/v1/config/publish", json={"draft_version": version + 1}, headers=s.auth)
    res = await client.post("/api/v1/config/versions/1/restore", headers=s.auth)
    assert res.status_code == 200 and res.json()["version"] == 3
    assert (await client.get("/api/v1/config", headers=s.auth)).json()["config"] == original
    res = await client.post("/api/v1/config/reset-template", headers=s.auth)
    assert res.status_code == 200 and res.json()["version"] == 4
    versions = (await client.get("/api/v1/config/versions", headers=s.auth)).json()["items"]
    assert [v["source"] for v in versions] == ["template", "user", "restore", "template"]


async def test_history_is_immutable_at_the_database_level(
    client: AsyncClient, app_engine: AsyncEngine
) -> None:
    s = await signup_tenant(client, name="مقهى السجل", business_type="cafe")
    import uuid as _uuid

    from sqlalchemy.exc import DBAPIError

    from app.db.tenancy import tenant_connection

    try:
        async with tenant_connection(app_engine, _uuid.UUID(s.tenant_id)) as conn:
            await conn.execute(text("update config_versions set source='user'"))
    except DBAPIError as exc:
        assert "permission denied" in str(exc)
    else:  # pragma: no cover - must not happen
        raise AssertionError("config_versions must not be updatable")


async def test_cashier_reads_config_but_cannot_edit(client: AsyncClient, sms: FakeSms) -> None:
    owner = await signup_tenant(client, name="مقهى الصلاحيات", business_type="cafe")
    phone = new_phone()
    await client.post(
        "/api/v1/staff",
        json={"phone": phone, "display_name": "نورة", "role_key": "cashier"},
        headers=owner.auth,
    )
    staff = await login_with_otp(client, sms, phone)
    token = (
        await client.post(
            "/api/v1/auth/select-tenant", json={"tenant_id": owner.tenant_id}, headers=staff.auth
        )
    ).json()["access_token"]
    auth = {"Authorization": f"Bearer {token}"}
    assert (await client.get("/api/v1/config", headers=auth)).status_code == 200
    for method, path in (("GET", "/api/v1/config/draft"), ("POST", "/api/v1/config/publish")):
        res = await client.request(method, path, json={"draft_version": 1}, headers=auth)
        assert res.status_code == 403, path


async def test_system_role_permissions_come_from_code(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    s = await signup_tenant(client, name="مقهى الترقية", business_type="cafe")
    async with owner_engine.begin() as conn:
        await conn.execute(
            text("update roles set permissions='{}' where tenant_id=:t and key='owner'"),
            {"t": s.tenant_id},
        )
    me = (await client.get("/api/v1/me", headers=s.auth)).json()
    assert "builder.publish" in me["permissions"] and "records.edit" in me["permissions"]


# ------------------------------------------------------------------------------ records


async def test_records_are_validated_against_the_config(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى السجلات", business_type="cafe")
    good = {
        "company": "شركة الأفق",
        "amount": 125000,
        "deliver_at": "2026-12-01T10:00:00+03:00",
        "stage": "new",
        "contact_phone": "0551234567",
    }
    res = await client.post("/api/v1/records/external_order", json={"data": good}, headers=s.auth)
    assert res.status_code == 201, res.text
    record_id = res.json()["id"]

    bad = {"amount": 10.5, "deliver_at": "غدًا", "stage": "lost", "contact_phone": "123"}
    res = await client.post("/api/v1/records/external_order", json={"data": bad}, headers=s.auth)
    assert res.status_code == 422
    fields = res.json()["fields"]
    assert fields["company"] == "هذا الحقل مطلوب."
    assert fields["amount"] == "المبلغ يجب أن يكون رقمًا صحيحًا بالهللة."
    assert fields["deliver_at"] == "القيمة غير صحيحة."
    assert fields["stage"] == "اختر قيمة من القائمة."
    assert fields["contact_phone"] == "صيغة رقم الجوال غير صحيحة. مثال: 05xxxxxxxx"

    items = (await client.get("/api/v1/records/external_order", headers=s.auth)).json()["items"]
    assert [i["id"] for i in items] == [record_id]
    res = await client.patch(
        f"/api/v1/records/external_order/{record_id}",
        json={"data": {"stage": "ready"}},
        headers=s.auth,
    )
    assert res.status_code == 200 and res.json()["data"]["stage"] == "ready"
    assert (
        await client.delete(f"/api/v1/records/external_order/{record_id}", headers=s.auth)
    ).status_code == 204
    items = (await client.get("/api/v1/records/external_order", headers=s.auth)).json()["items"]
    assert items == []


async def test_records_unknown_or_core_entity_is_not_found(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى الكيانات", business_type="cafe")
    for entity in ("ghost", "product"):
        res = await client.get(f"/api/v1/records/{entity}", headers=s.auth)
        assert res.status_code == 404, entity


async def test_records_of_other_tenant_are_not_found(client: AsyncClient) -> None:
    a = await signup_tenant(client, name="مقهى أ", business_type="cafe")
    b = await signup_tenant(client, name="مقهى ب", business_type="cafe")
    res = await client.post(
        "/api/v1/records/external_order",
        json={
            "data": {
                "company": "سري",
                "amount": 100,
                "deliver_at": "2026-12-01T10:00:00+03:00",
                "stage": "new",
            }
        },
        headers=a.auth,
    )
    rid = res.json()["id"]
    for method in ("GET", "PATCH", "DELETE"):
        res = await client.request(
            method,
            f"/api/v1/records/external_order/{rid}",
            json={"data": {"stage": "ready"}},
            headers=b.auth,
        )
        assert res.status_code == 404, method


async def test_unsafe_type_change_blocked_once_data_exists(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى الأنواع", business_type="cafe")
    cfg, version = await _draft(client, s)
    changed = copy.deepcopy(cfg)
    notes = next(f for f in _entity(changed, "external_order")["fields"] if f["key"] == "notes")
    notes["type"] = "number"
    assert (await _save(client, s, changed, version)).status_code == 200  # no data yet
    cfg, version = await _draft(client, s)  # draft holds notes:number, nothing published
    res = await client.post(
        "/api/v1/records/external_order",
        json={
            "data": {
                "company": "أ",
                "amount": 1,
                "deliver_at": "2026-12-01T10:00:00+03:00",
                "stage": "new",
                "notes": "بدون بصل",
            }
        },
        headers=s.auth,
    )
    assert res.status_code == 201  # records follow the published config (notes is text)
    # With data present, the same unsafe change is refused on save and on publish.
    res = await _save(client, s, cfg, version)
    assert res.status_code == 422
    assert res.json()["problems"][0]["code"] == "UNSAFE_TYPE_CHANGE"
    pub = await client.post(
        "/api/v1/config/publish", json={"draft_version": version}, headers=s.auth
    )
    assert pub.status_code == 422
    assert pub.json()["problems"][0]["code"] == "UNSAFE_TYPE_CHANGE"


async def test_recycle_bin_items_older_than_30_days_are_purged(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى السلة", business_type="cafe")
    cfg, version = await _draft(client, s)
    fields = _entity(cfg, "external_order")["fields"]
    notes = next(f for f in fields if f["key"] == "notes")
    notes["deleted_at"] = "2026-01-01T00:00:00Z"  # long ago
    contact = next(f for f in fields if f["key"] == "contact_phone")
    from datetime import UTC, datetime

    contact["deleted_at"] = datetime.now(UTC).isoformat()  # recent: stays restorable
    for view in cfg["views"]:
        if view["key"] == "external_form":
            for section in view["sections"]:
                section["fields"] = [
                    k for k in section["fields"] if k not in ("notes", "contact_phone")
                ]
    res = await _save(client, s, cfg, version)
    assert res.status_code == 200, res.text
    saved, _ = await _draft(client, s)
    remaining = {f["key"] for f in _entity(saved, "external_order")["fields"]}
    assert "notes" not in remaining
    assert "contact_phone" in remaining


async def test_cashier_layout_is_part_of_the_config(client: AsyncClient) -> None:
    """M7.7a (PRD 9.4): cashier layout lives in the published config (draft -> publish)."""
    s = await signup_tenant(client, name="مقهى الكاشير", business_type="cafe")
    cfg, version = await _draft(client, s)
    assert "pos" not in cfg  # optional: older configs keep working
    cfg["pos"] = {
        "card_size": "large",
        "category_order": ["c2", "c1"],
        "payment_methods": ["card", "cash"],
    }
    res = await _save(client, s, cfg, version)
    assert res.status_code == 200, res.text
    diff = (await client.get("/api/v1/config/diff", headers=s.auth)).json()["changes"]
    assert "تعديل إعدادات الكاشير" in diff
    res = await client.post(
        "/api/v1/config/publish", json={"draft_version": version + 1}, headers=s.auth
    )
    assert res.status_code == 200
    published = (await client.get("/api/v1/config", headers=s.auth)).json()["config"]
    assert published["pos"] == cfg["pos"]

    for bad in (
        {"card_size": "huge"},
        {"payment_methods": []},
        {"payment_methods": ["cash", "cash"]},
        {"payment_methods": ["bitcoin"]},
        {"other": 1},
    ):
        cfg2, v2 = await _draft(client, s)
        cfg2["pos"] = bad
        assert (await _save(client, s, cfg2, v2)).status_code == 422, bad
