"""M11.10 (PRD 13.5 «تعديل جماعي (أسعار/فئات/ضريبة) واستيراد/تصدير Excel»). Bulk edit changes
many products at once; export gives an Excel file with Arabic headings; import reads the same
headings (Excel or CSV), shows a preview with an Arabic error per bad row, and applies only on
confirmation: existing names are updated, new names are added."""

from __future__ import annotations

import io

from httpx import AsyncClient
from openpyxl import Workbook, load_workbook

from tests.api_helpers import FakeSms, signup_tenant
from tests.test_ai_api import _staff_auth
from tests.test_pos_api import catalog, product

TOOLS = "/api/v1/products"
HEAD = ["الاسم", "السعر", "الفئة", "الضريبة ٪", "الباركود", "يُباع بالوزن"]


def _xlsx(rows: list[list[object]]) -> bytes:
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    for row in [HEAD, *rows]:
        sheet.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


async def test_bulk_edit_prices_category_and_tax(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة الجماعي", business_type="grocery")
    cat = await catalog(client, s)
    milk, tuna = product(cat, "حليب لتر"), product(cat, "تونة")
    res = await client.post(
        f"{TOOLS}/bulk",
        json={"product_ids": [milk["id"], tuna["id"]], "price_percent": 10, "tax_bp": 0},
        headers=s.auth,
    )
    assert res.status_code == 200, res.text
    assert res.json()["updated"] == 2
    after = await catalog(client, s)
    assert product(after, "حليب لتر")["price"] == round(milk["price"] * 1.1)
    assert product(after, "تونة")["tax_bp"] == 0
    nothing = await client.post(f"{TOOLS}/bulk", json={"product_ids": [milk["id"]]}, headers=s.auth)
    assert (nothing.status_code, nothing.json()["message"]) == (422, "اختر تغييرًا واحدًا على الأقل.")


async def test_export_then_import_with_preview_and_errors(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة الاستيراد", business_type="grocery")
    exported = await client.get(f"{TOOLS}/export", headers=s.auth)
    assert exported.status_code == 200, exported.text
    assert "spreadsheetml" in exported.headers["content-type"]
    sheet = load_workbook(io.BytesIO(exported.content)).active
    assert sheet is not None
    rows = list(sheet.iter_rows(values_only=True))
    assert list(rows[0]) == HEAD
    assert any(r[0] == "حليب لتر" for r in rows[1:])

    data = _xlsx(
        [
            ["حليب لتر", 7.5, "", 15, "", "لا"],
            ["عسل سدر", 120, "", 15, "6281000000099", "لا"],
            ["", 5, "", 15, "", "لا"],
            ["أرز", "غالي", "", 15, "", "لا"],
        ]
    )
    files = {
        "file": (
            "منتجات.xlsx",
            data,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    }
    preview = await client.post(f"{TOOLS}/import?apply=false", files=files, headers=s.auth)
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert (body["create"], body["update"]) == (1, 1)
    assert body["errors"] == ["السطر 4: اكتب اسم المنتج.", "السطر 5: السعر غير صالح."]
    assert product(await catalog(client, s), "حليب لتر")["price"] != 750  # preview changes nothing

    applied = await client.post(f"{TOOLS}/import?apply=true", files=files, headers=s.auth)
    assert applied.status_code == 200, applied.text
    after = await catalog(client, s)
    assert product(after, "حليب لتر")["price"] == 750
    honey = product(after, "عسل سدر")
    assert (honey["price"], honey["barcode"]) == (12000, "6281000000099")

    csv_body = "﻿الاسم,السعر,الفئة,الضريبة ٪,الباركود,يُباع بالوزن\nتمر خلاص,35,,15,,نعم\n"
    res = await client.post(
        f"{TOOLS}/import?apply=true",
        files={"file": ("منتجات.csv", csv_body.encode("utf-8"), "text/csv")},
        headers=s.auth,
    )
    assert res.status_code == 200, res.text
    dates = product(await catalog(client, s), "تمر خلاص")
    assert (dates["price"], dates["kind"]) == (3500, "weighed")

    bad = await client.post(
        f"{TOOLS}/import?apply=false",
        files={"file": ("x.txt", b"hello", "text/plain")},
        headers=s.auth,
    )
    assert (bad.status_code, bad.json()["message"]) == (
        422,
        "الملف يجب أن يكون Excel أو CSV بأعمدة القالب.",
    )


async def test_tools_rights_and_other_shops(client: AsyncClient, sms: FakeSms) -> None:
    a = await signup_tenant(client, name="بقالة أ", business_type="grocery")
    b = await signup_tenant(client, name="بقالة ب", business_type="grocery")
    milk = product(await catalog(client, a), "حليب لتر")["id"]
    res = await client.post(
        f"{TOOLS}/bulk", json={"product_ids": [milk], "tax_bp": 0}, headers=b.auth
    )
    assert res.json()["updated"] == 0  # another shop's ids match nothing (RLS)
    cashier = await _staff_auth(client, sms, a, "cashier")
    assert (
        await client.post(
            f"{TOOLS}/bulk", json={"product_ids": [milk], "tax_bp": 0}, headers=cashier
        )
    ).status_code == 403
    assert (await client.get(f"{TOOLS}/export", headers=cashier)).status_code == 403
