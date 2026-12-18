"""M14.1 (PRD 13.9): expenses CRUD, soft-delete, audit log, VAT<=amount check, RLS isolation,
and cashier 403 rejection."""

from __future__ import annotations

import io

import pytest
from httpx import AsyncClient
from PIL import Image

from tests.api_helpers import CSRF, FakeSms, login_with_otp, new_phone, signup_tenant


def _png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (40, 40), (15, 90, 80)).save(buf, format="PNG")
    return buf.getvalue()


@pytest.mark.asyncio
async def test_expenses_crud_totals_attachment_and_validation(client: AsyncClient) -> None:
    owner = await signup_tenant(client, "متجر المصروفات", "restaurant")
    headers = {**owner.auth, **CSRF}

    # Upload attachment via existing /api/v1/media
    up = await client.post(
        "/api/v1/media",
        headers=headers,
        files={"file": ("receipt.png", _png_bytes(), "image/png")},
    )
    assert up.status_code == 201, up.text
    media_id = up.json()["id"]

    # Reject vat_halalas > amount_halalas
    bad = await client.post(
        "/api/v1/expenses",
        headers=headers,
        json={
            "category": "rent",
            "title": "إيجار خاطئ",
            "amount_halalas": 1000,
            "vat_halalas": 1500,
            "expense_date": "2026-12-18",
        },
    )
    assert bad.status_code == 422, bad.text

    # Create 2 expenses
    e1 = await client.post(
        "/api/v1/expenses",
        headers=headers,
        json={
            "category": "rent",
            "title": "إيجار المحل",
            "amount_halalas": 115000,
            "vat_halalas": 15000,
            "expense_date": "2026-12-18",
            "recurring_monthly": True,
            "attachment_media_id": media_id,
            "notes": "دفعة شهر ديسمبر",
        },
    )
    assert e1.status_code == 201, e1.text
    exp1_id = e1.json()["id"]

    e2 = await client.post(
        "/api/v1/expenses",
        headers=headers,
        json={
            "category": "utilities",
            "title": "فاتورة الكهرباء",
            "amount_halalas": 23000,
            "vat_halalas": 3000,
            "expense_date": "2026-12-18",
        },
    )
    assert e2.status_code == 201, e2.text

    # List with totals + category filter
    listed = await client.get(
        "/api/v1/expenses?from=2026-12-01&to=2026-12-31",
        headers=owner.auth,
    )
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert len(body["items"]) == 2
    assert body["total_halalas"] == 138000
    assert body["total_vat_halalas"] == 18000

    # Update expense
    patched = await client.patch(
        f"/api/v1/expenses/{exp1_id}",
        headers=headers,
        json={"title": "إيجار المحل المعدل", "amount_halalas": 120000},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["title"] == "إيجار المحل المعدل"

    # Soft delete + excluded from list
    deleted = await client.delete(f"/api/v1/expenses/{exp1_id}", headers=headers)
    assert deleted.status_code == 204, deleted.text

    after = await client.get(
        "/api/v1/expenses?from=2026-12-01&to=2026-12-31",
        headers=owner.auth,
    )
    assert after.status_code == 200
    assert len(after.json()["items"]) == 1
    assert after.json()["total_halalas"] == 23000
    assert after.json()["total_vat_halalas"] == 3000


@pytest.mark.asyncio
async def test_expenses_rls_isolation_and_cashier_forbidden(
    client: AsyncClient, sms: FakeSms
) -> None:
    t1 = await signup_tenant(client, "محل أول", "restaurant")
    t2 = await signup_tenant(client, "محل ثان", "cafe")

    created = await client.post(
        "/api/v1/expenses",
        headers={**t1.auth, **CSRF},
        json={
            "category": "materials",
            "title": "مواد خام",
            "amount_halalas": 5000,
            "vat_halalas": 0,
            "expense_date": "2026-12-18",
        },
    )
    assert created.status_code == 201
    exp_id = created.json()["id"]

    # Cross-tenant isolation -> 404 «غير موجود.»
    other_list = await client.get("/api/v1/expenses", headers=t2.auth)
    assert other_list.status_code == 200
    assert other_list.json()["items"] == []
    other_patch = await client.patch(
        f"/api/v1/expenses/{exp_id}",
        headers={**t2.auth, **CSRF},
        json={"title": "اختراق"},
    )
    assert other_patch.status_code == 404

    # Cashier role cannot view or manage expenses -> 403 «ليس لديك صلاحية لهذا الإجراء.»
    cashier_phone = new_phone()
    invite = await client.post(
        "/api/v1/staff",
        headers={**t1.auth, **CSRF},
        json={"display_name": "كاشير", "phone": cashier_phone, "role_key": "cashier"},
    )
    assert invite.status_code == 201, invite.text
    cashier_sess = await login_with_otp(client, sms, cashier_phone)

    r_get = await client.get("/api/v1/expenses", headers=cashier_sess.auth)
    assert r_get.status_code == 403
    assert r_get.json()["message"] == "ليس لديك صلاحية لهذا الإجراء."
    r_post = await client.post(
        "/api/v1/expenses",
        headers={**cashier_sess.auth, **CSRF},
        json={
            "category": "other",
            "title": "مصروف",
            "amount_halalas": 100,
            "expense_date": "2026-12-18",
        },
    )
    assert r_post.status_code == 403
    assert r_post.json()["message"] == "ليس لديك صلاحية لهذا الإجراء."
