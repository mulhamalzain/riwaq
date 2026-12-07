"""Bulk edit and Excel import/export of products (M11.10, PRD 13.5 «تعديل جماعي (أسعار/فئات/ضريبة)
واستيراد/تصدير Excel»). The file uses fixed Arabic headings (the exported file is the template).
Import previews first (counts and one Arabic error per bad row) and changes nothing until
`apply=true`; a row updates the product with the same name, or adds a new one."""

from __future__ import annotations

import csv
import io
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import Response
from openpyxl import Workbook, load_workbook
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.core import audit
from app.core.deps import TenantContext, require
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.messages import MESSAGES

router = APIRouter(prefix="/api/v1", tags=["catalog-tools"])

Editor = Annotated[TenantContext, Depends(require("catalog.edit"))]

HEAD = ["الاسم", "السعر", "الفئة", "الضريبة ٪", "الباركود", "يُباع بالوزن"]
YES = {"نعم", "1", "true", "yes"}
MAX_ROWS = 2000
MAX_BYTES = 5 * 1024 * 1024
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class BulkIn(BaseModel):
    product_ids: list[uuid.UUID] = Field(min_length=1, max_length=500)
    price_percent: int | None = Field(default=None, ge=-90, le=500)
    category_id: uuid.UUID | None = None
    clear_category: bool = False
    tax_bp: int | None = Field(default=None, ge=0, le=10_000)


@router.post("/products/bulk")
async def bulk_edit(body: BulkIn, ctx: Editor) -> dict[str, Any]:
    if (
        body.price_percent is None
        and body.category_id is None
        and not body.clear_category
        and body.tax_bp is None
    ):
        raise AppError("BULK_NOTHING", status_code=422)
    if body.category_id is not None:
        found = (
            await ctx.db.execute(
                text("select 1 from categories where id=:c and deleted_at is null"),
                {"c": body.category_id},
            )
        ).first()
        if not found:
            raise AppError("NOT_FOUND", status_code=404)
    result = await ctx.db.execute(
        text(
            "update products set "
            "price = case when cast(:pct as int) is null then price "
            "  else greatest(0, round(price * (100 + cast(:pct as int)) / 100.0))::int end, "
            "category_id = case when cast(:clear as boolean) then null "
            "  when cast(:cat as uuid) is null then category_id else cast(:cat as uuid) end, "
            "tax_bp = coalesce(cast(:tax as int), tax_bp), updated_at = now() "
            "where id = any(cast(:ids as uuid[])) and deleted_at is null"
        ),
        {
            "pct": body.price_percent,
            "clear": body.clear_category,
            "cat": body.category_id,
            "tax": body.tax_bp,
            "ids": [str(i) for i in body.product_ids],
        },
    )
    updated = int(getattr(result, "rowcount", 0) or 0)
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="product.bulk_edit",
        entity="product",
        entity_id=None,
        after={**body.model_dump(mode="json"), "updated": updated},
    )
    return {"updated": updated}


@router.get("/products/export")
async def export_products(ctx: Editor) -> Response:
    rows = await ctx.db.execute(
        text(
            "select p.name, p.price, c.name as category, p.tax_bp, p.barcode, p.kind "
            "from products p left join categories c on c.id = p.category_id "
            "where p.deleted_at is null and p.kind <> 'service' order by p.sort, p.name"
        )
    )
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.sheet_view.rightToLeft = True
    sheet.append(HEAD)
    for r in rows:
        sheet.append(
            [
                r.name,
                int(r.price) / 100,
                r.category or "",
                int(r.tax_bp) / 100,
                r.barcode or "",
                "نعم" if r.kind == "weighed" else "لا",
            ]
        )
    out = io.BytesIO()
    book.save(out)
    return Response(
        content=out.getvalue(),
        media_type=XLSX,
        headers={"Content-Disposition": "attachment; filename*=UTF-8''products.xlsx"},
    )


def _read(name: str, data: bytes) -> list[list[Any]]:
    """Rows after the heading row; refuses any file without our headings."""
    rows: list[list[Any]]
    try:
        if name.lower().endswith(".csv"):
            reader = csv.reader(io.StringIO(data.decode("utf-8-sig")))
            rows = [list[Any](r) for r in reader]
        else:
            sheet = load_workbook(io.BytesIO(data), read_only=True, data_only=True).active
            rows = [list(r) for r in sheet.iter_rows(values_only=True)] if sheet else []
    except Exception as exc:  # noqa: BLE001 - any unreadable file gets the same Arabic answer
        raise AppError("IMPORT_BAD_FILE", status_code=422) from exc
    if not rows or [str(c or "").strip() for c in rows[0][: len(HEAD)]] != HEAD:
        raise AppError("IMPORT_BAD_FILE", status_code=422)
    return rows[1 : MAX_ROWS + 1]


def _money(value: Any) -> int | None:
    try:
        number = float(str(value).replace(",", "").strip())
    except ValueError:
        return None
    return round(number * 100) if 0 <= number <= 1_000_000 else None


@router.post("/products/import")
async def import_products(
    ctx: Editor, file: Annotated[UploadFile, File()], apply: bool = False
) -> dict[str, Any]:
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise AppError("IMPORT_BAD_FILE", status_code=422)
    rows = _read(file.filename or "", data)
    existing = {
        r.name: r.id
        for r in await ctx.db.execute(
            text("select id, name from products where deleted_at is null")
        )
    }
    categories = {
        r.name: r.id
        for r in await ctx.db.execute(
            text("select id, name from categories where deleted_at is null")
        )
    }
    errors: list[str] = []
    good: list[dict[str, Any]] = []
    for index, raw in enumerate(rows, start=2):  # line 1 is the heading
        cells = [*raw, *[None] * len(HEAD)][: len(HEAD)]
        if all(c in (None, "") for c in cells):
            continue
        name = str(cells[0] or "").strip()[:120]
        if not name:
            errors.append(MESSAGES["IMPORT_ROW_NAME"].format(row=index))
            continue
        price = _money(cells[1])
        if price is None:
            errors.append(MESSAGES["IMPORT_ROW_PRICE"].format(row=index))
            continue
        tax_text = "" if cells[3] in (None, "") else cells[3]
        tax = 1500 if tax_text == "" else _money(tax_text)
        if tax is None or tax > 10_000:
            errors.append(MESSAGES["IMPORT_ROW_TAX"].format(row=index))
            continue
        category = str(cells[2] or "").strip()
        good.append(
            {
                "name": name,
                "price": price,
                "category": category,
                "tax_bp": tax,
                "barcode": str(cells[4] or "").strip()[:60] or None,
                "weighed": str(cells[5] or "").strip().lower() in YES,
            }
        )
    create = sum(1 for g in good if g["name"] not in existing)
    if apply:
        for g in good:
            cat_id = None
            if g["category"]:
                cat_id = categories.get(g["category"])
                if cat_id is None:
                    cat_id = uuid7()
                    await ctx.db.execute(
                        text("insert into categories (id, tenant_id, name) values (:id, :t, :n)"),
                        {"id": cat_id, "t": ctx.principal.tenant_id, "n": g["category"][:60]},
                    )
                    categories[g["category"]] = cat_id
            params = {
                "n": g["name"],
                "p": g["price"],
                "c": cat_id,
                "tax": g["tax_bp"],
                "bc": g["barcode"],
                "k": "weighed" if g["weighed"] else "item",
            }
            if g["name"] in existing:
                await ctx.db.execute(
                    text(
                        "update products set price=:p, category_id=coalesce(:c, category_id), "
                        "tax_bp=:tax, barcode=coalesce(:bc, barcode), "
                        "kind = case when kind = 'service' then kind else :k end, "
                        "updated_at=now() where id=:id"
                    ),
                    {**params, "id": existing[g["name"]]},
                )
            else:
                new_id = uuid7()
                await ctx.db.execute(
                    text(
                        "insert into products (id, tenant_id, category_id, name, kind, price, "
                        "tax_bp, barcode, created_by) "
                        "values (:id, :t, :c, :n, :k, :p, :tax, :bc, :u)"
                    ),
                    {
                        **params,
                        "id": new_id,
                        "t": ctx.principal.tenant_id,
                        "u": ctx.principal.user_id,
                    },
                )
                existing[g["name"]] = new_id
        await audit.record(
            ctx.db,
            tenant_id=ctx.principal.tenant_id,
            actor=ctx.principal.user_id,
            action="product.imported",
            entity="product",
            entity_id=None,
            after={"rows": len(good), "errors": len(errors)},
        )
    return {
        "applied": apply,
        "create": create,
        "update": len(good) - create,
        "errors": errors,
    }
