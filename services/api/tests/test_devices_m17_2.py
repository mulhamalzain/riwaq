from __future__ import annotations

import base64
import hashlib
from pathlib import Path

import pytest
from httpx import AsyncClient

from tests.api_helpers import CSRF, FakeSms, login_with_otp, new_phone, signup_tenant


@pytest.mark.asyncio
async def test_arabic_raster_receipt_matches_reference_snapshot() -> None:
    from app.devices.raster import (
        ReceiptLine,
        ReceiptRenderData,
        render_receipt_bitmap,
        to_escpos_raster_bytes,
    )

    data = ReceiptRenderData(
        shop_name="مقهى رِواق التجريبي",
        branch_name="الفرع الرئيسي",
        vat_number="300000000000003",
        invoice_number="INV-2026-0001",
        issued_at="2026-12-20 12:30 م",
        lines=[
            ReceiptLine(name="قهوة عربية", qty_label="2", total_label="30.00 ر.س"),
            ReceiptLine(name="تمر خلاص", qty_label="1.250 كغ", total_label="50.00 ر.س"),
        ],
        subtotal_label="69.57 ر.س",
        vat_label="10.43 ر.س",
        total_label="80.00 ر.س",
        qr_payload="ARZATCA_TEST_QR_PAYLOAD_001",
        footer="شكرًا لزيارتكم",
    )
    img80 = render_receipt_bitmap(data, paper_width_mm=80)
    assert img80.mode == "1"
    assert img80.width == 576
    assert img80.height > 200

    escpos = to_escpos_raster_bytes(img80)
    assert escpos.startswith(b"\x1d\x76\x30\x00")

    img58 = render_receipt_bitmap(data, paper_width_mm=58)
    assert img58.mode == "1"
    assert img58.width == 384

    snap_path = Path(__file__).parent / "snapshots" / "receipt_80mm_ar_ref.png"
    assert snap_path.exists(), f"Missing reference snapshot: {snap_path}"
    from PIL import Image

    ref_img = Image.open(snap_path).convert("1")
    assert img80.size == ref_img.size
    assert (
        hashlib.sha256(img80.tobytes()).hexdigest() == hashlib.sha256(ref_img.tobytes()).hexdigest()
    )


@pytest.mark.asyncio
async def test_test_print_receipt_print_and_offline(client: AsyncClient) -> None:
    t1 = await signup_tenant(client, "مقهى الطباعة", "cafe")
    h1 = {**t1.auth, **CSRF}

    dev = (
        await client.post(
            "/api/v1/devices",
            headers=h1,
            json={
                "name": "طابعة 80",
                "kind": "receipt_printer",
                "connection_type": "fake",
                "address": "fake://printer-ok",
                "paper_width_mm": 80,
                "is_default": True,
            },
        )
    ).json()

    tp = await client.post(f"/api/v1/devices/{dev['id']}/test-print", headers=h1)
    assert tp.status_code == 200
    tp_body = tp.json()
    assert tp_body["ok"] is True
    assert tp_body["bytes_sent"] > 100
    raw_png = base64.b64decode(tp_body["preview_png_b64"])
    assert raw_png.startswith(b"\x89PNG")

    pr = await client.post(
        "/api/v1/devices/print-receipt",
        headers=h1,
        json={
            "device_id": dev["id"],
            "invoice_number": "INV-100",
            "lines": [{"name": "لاتيه", "qty_label": "1", "total_label": "18.00 ر.س"}],
            "subtotal_label": "15.65 ر.س",
            "vat_label": "2.35 ر.س",
            "total_label": "18.00 ر.س",
        },
    )
    assert pr.status_code == 200
    assert pr.json()["ok"] is True

    # Offline printer returns 502 with Arabic message
    off = (
        await client.post(
            "/api/v1/devices",
            headers=h1,
            json={
                "name": "طابعة مقطوعة",
                "kind": "receipt_printer",
                "connection_type": "fake",
                "address": "offline://printer-down",
                "paper_width_mm": 80,
            },
        )
    ).json()
    fail = await client.post(f"/api/v1/devices/{off['id']}/test-print", headers=h1)
    assert fail.status_code == 502


@pytest.mark.asyncio
async def test_open_drawer_permissions_and_scale_read(client: AsyncClient, sms: FakeSms) -> None:
    t1 = await signup_tenant(client, "محل الدرج والميزان", "grocery")
    h1 = {**t1.auth, **CSRF}

    drawer = (
        await client.post(
            "/api/v1/devices",
            headers=h1,
            json={
                "name": "درج الكاشير",
                "kind": "cash_drawer",
                "connection_type": "fake",
                "address": "fake://drawer-1",
                "is_default": True,
            },
        )
    ).json()
    scale = (
        await client.post(
            "/api/v1/devices",
            headers=h1,
            json={
                "name": "ميزان الفواكه",
                "kind": "scale",
                "connection_type": "fake",
                "address": "fake://scale-1",
                "is_default": True,
            },
        )
    ).json()

    # Owner can open drawer without sale
    od = await client.post(
        "/api/v1/devices/open-drawer",
        headers=h1,
        json={"device_id": drawer["id"], "reason": "عدّ الصندوق"},
    )
    assert od.status_code == 200
    assert od.json()["ok"] is True

    # Cashier cannot open drawer without sale (403)
    cashier_phone = new_phone()
    inv = await client.post(
        "/api/v1/staff",
        headers=h1,
        json={"display_name": "كاشير", "phone": cashier_phone, "role_key": "cashier"},
    )
    assert inv.status_code == 201
    cs = await login_with_otp(client, sms, cashier_phone)
    sel = await client.post(
        "/api/v1/auth/select-tenant",
        headers={**cs.auth, **CSRF},
        json={"tenant_id": t1.tenant_id},
    )
    assert sel.status_code == 200
    hc = {"Authorization": f"Bearer {sel.json()['access_token']}", **CSRF}

    od_cashier = await client.post(
        "/api/v1/devices/open-drawer",
        headers=hc,
        json={"device_id": drawer["id"]},
    )
    assert od_cashier.status_code == 403

    # Cashier CAN read scale (pos.sell) and get exact deterministic halalas
    sc = await client.post(
        "/api/v1/devices/scale/read",
        headers=hc,
        json={"device_id": scale["id"], "unit_price_halalas": 4000},
    )
    assert sc.status_code == 200
    sc_body = sc.json()
    assert sc_body["weight_grams"] == 1250
    assert sc_body["qty_milli"] == 1250
    assert sc_body["total_halalas"] == 5000
