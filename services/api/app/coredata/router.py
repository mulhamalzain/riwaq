"""Data of the core entities (products, customers, invoices) in the same shape as custom records,
so the designer's fields, lists and forms work on them too (UX-1.1, PRD 9.1 and 13).

Columns the product owns (money, tax, barcode) stay real columns; fields the owner adds in the
designer live in `attrs`. Delete is soft and can be undone for 30 days. Invoices are read-only."""

from __future__ import annotations

import json
import uuid
from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config_engine.models import Entity
from app.config_engine.records_validate import validate_record
from app.config_engine.router import published_config
from app.config_engine.templates import is_service
from app.config_engine.validate import live
from app.core import audit
from app.core.deps import TenantContext, member, require
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.messages import PAYMENT_LABELS
from app.pos.loyalty import after_credit_payment
from app.pos.router import add_credit, barcode_free, open_session, resolve_branch, seed_catalog

router = APIRouter(prefix="/api/v1/data", tags=["data"])
Member = Annotated[TenantContext, Depends(member())]
CatalogEditor = Annotated[TenantContext, Depends(require("catalog.edit"))]
CustomersView = Annotated[TenantContext, Depends(require("customers.view"))]
CustomersEdit = Annotated[TenantContext, Depends(require("customers.edit"))]
InvoicesView = Annotated[TenantContext, Depends(require("invoices.issue"))]
Seller = Annotated[TenantContext, Depends(require("pos.sell"))]

MAX_ROWS = 1000
# designer field key -> column. Anything else in the entity is a custom field in attrs.
PRODUCT_COLUMNS = {"name": "name", "price": "price", "sku": "sku", "barcode": "barcode"}
CUSTOMER_COLUMNS = {"name": "name", "phone": "phone", "birthday": "birthday", "notes": "notes"}


class DataIn(BaseModel):
    data: dict[str, Any] = Field(max_length=200)


class ProductDataIn(DataIn):
    category: str | None = Field(default=None, max_length=80)
    available: bool | None = None
    by_weight: bool | None = None  # M9.5: price per kilo, quantity in grams


async def _entity(db: AsyncSession, key: str) -> Entity:
    config = await published_config(db)
    entity: Entity | None = next((e for e in live(config.entities) if e.key == key), None)
    if entity is None:
        raise AppError("NOT_FOUND", status_code=404)
    return entity


def _split(
    cleaned: dict[str, Any], columns: dict[str, str]
) -> tuple[dict[str, Any], dict[str, Any]]:
    cols = {columns[k]: v for k, v in cleaned.items() if k in columns}
    attrs = {k: v for k, v in cleaned.items() if k not in columns}
    return cols, attrs


async def _row(db: AsyncSession, table: str, row_id: uuid.UUID, deleted: bool = False) -> Any:
    state = (
        "deleted_at > now() - interval '30 days'"
        if deleted
        else "deleted_at is null"
    )  # fmt: skip
    row = (
        await db.execute(
            text(f"select * from {table} where id=:id and {state}"),  # noqa: S608 - fixed names
            {"id": row_id},
        )
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    return row


async def _write(
    ctx: TenantContext, table: str, row_id: uuid.UUID, cols: dict[str, Any], attrs: dict[str, Any]
) -> None:
    """Update real columns (names come from this module) and merge custom fields."""
    for column, value in cols.items():
        await ctx.db.execute(
            text(f"update {table} set {column}=:v, updated_at=now() where id=:id"),  # noqa: S608
            {"v": value, "id": row_id},
        )
    if attrs:
        await ctx.db.execute(
            text(
                f"update {table} set attrs = attrs || cast(:a as jsonb), "  # noqa: S608
                "updated_at=now() where id=:id"
            ),
            {"a": json.dumps(attrs, ensure_ascii=False), "id": row_id},
        )


async def _audit(
    ctx: TenantContext, entity: str, verb: str, row_id: uuid.UUID, **change: Any
) -> None:
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action=f"{entity}.{verb}",
        entity=entity,
        entity_id=row_id,
        **change,
    )


async def _set_deleted(
    ctx: TenantContext, table: str, entity: str, row_id: uuid.UUID, deleted: bool
) -> None:
    await _row(ctx.db, table, row_id, deleted=not deleted)
    value = "now()" if deleted else "null"
    await ctx.db.execute(
        text(f"update {table} set deleted_at={value} where id=:id"),  # noqa: S608
        {"id": row_id},
    )
    await _audit(ctx, entity, "deleted" if deleted else "restored", row_id)


# -------------------------------------------------------------------------- products


def _tax(cols_attrs: dict[str, Any]) -> int | None:
    rate = cols_attrs.pop("tax_rate", None)
    return None if rate is None else round(float(rate) * 100)


async def _category_id(ctx: TenantContext, name: str | None) -> uuid.UUID | None:
    name = (name or "").strip()
    if not name:
        return None
    found = (
        await ctx.db.execute(
            text("select id from categories where name=:n and deleted_at is null limit 1"),
            {"n": name},
        )
    ).first()
    if found:
        return uuid.UUID(str(found.id))
    cid = uuid7()
    await ctx.db.execute(
        text(
            "insert into categories (id, tenant_id, name, sort) values (:id, :t, :n, "
            "(select coalesce(max(sort), -1) + 1 from categories))"
        ),
        {"id": cid, "t": ctx.principal.tenant_id, "n": name},
    )
    return cid


def _product_item(row: Any, categories: dict[str, str]) -> dict[str, Any]:
    rate = row.tax_bp / 100
    return {
        "id": str(row.id),
        "data": {
            **row.attrs,
            "name": row.name,
            "price": row.price,
            "tax_rate": int(rate) if rate == int(rate) else rate,
            "sku": row.sku,
            "barcode": row.barcode,
        },
        "category": categories.get(str(row.category_id)),
        "available": row.available,
        "by_weight": row.kind == "weighed",
        "is_sample": row.is_sample,
    }


async def _categories(db: AsyncSession) -> dict[str, str]:
    rows = await db.execute(text("select id, name from categories where deleted_at is null"))
    return {str(r.id): r.name for r in rows}


@router.get("/products")
async def list_products(ctx: Member) -> dict[str, Any]:
    cats = await _categories(ctx.db)
    rows = await ctx.db.execute(
        text(
            "select * from products where deleted_at is null "
            "order by sort, created_at limit :n"
        ),
        {"n": MAX_ROWS},
    )  # fmt: skip
    return {"items": [_product_item(r, cats) for r in rows], "categories": list(cats.values())}


@router.post("/products/add-samples")
async def add_samples(ctx: CatalogEditor) -> dict[str, int]:
    """Starter items for the shop's business type, for a shop whose list is empty."""
    any_row = (
        await ctx.db.execute(text("select 1 from products where deleted_at is null limit 1"))
    ).first()
    if any_row:
        raise AppError("LIST_NOT_EMPTY", status_code=409)
    tenant = ctx.principal.tenant_id
    kind = (
        await ctx.db.execute(text("select business_type from tenants where id=:t"), {"t": tenant})
    ).scalar_one()
    await seed_catalog(ctx.db, tenant, kind, ctx.principal.user_id)
    added = (
        await ctx.db.execute(text("select count(*) from products where deleted_at is null"))
    ).scalar_one()
    return {"added": int(added)}


@router.get("/products/{product_id}")
async def get_product(product_id: uuid.UUID, ctx: Member) -> dict[str, Any]:
    row = await _row(ctx.db, "products", product_id)
    return _product_item(row, await _categories(ctx.db))


@router.post("/products", status_code=201)
async def create_product(body: ProductDataIn, ctx: CatalogEditor) -> dict[str, Any]:
    entity = await _entity(ctx.db, "product")
    cleaned = validate_record(entity, body.data, partial=False)
    tax = _tax(cleaned)
    cols, attrs = _split(cleaned, PRODUCT_COLUMNS)
    await barcode_free(ctx.db, cols.get("barcode"))
    service = is_service((await published_config(ctx.db)).business_type)
    pid = uuid7()
    await ctx.db.execute(
        text(
            "insert into products (id, tenant_id, category_id, name, price, tax_bp, sku, "
            "barcode, available, attrs, kind, track_stock, sort, created_by) "
            "values (:id, :t, :c, :n, :p, :tax, "
            ":sku, :bc, :av, cast(:a as jsonb), :k, :ts, "
            "(select coalesce(max(sort), -1) + 1 from products), :u)"
        ),
        {
            "id": pid,
            "t": ctx.principal.tenant_id,
            "c": await _category_id(ctx, body.category),
            "n": cols["name"],
            "p": cols["price"],
            "tax": 1500 if tax is None else tax,
            "sku": cols.get("sku"),
            "bc": cols.get("barcode"),
            "av": True if body.available is None else body.available,
            "a": json.dumps(attrs, ensure_ascii=False),
            "k": "service" if service else ("weighed" if body.by_weight else "item"),
            "ts": not service,
            "u": ctx.principal.user_id,
        },
    )
    await _audit(ctx, "product", "created", pid, after=body.model_dump(mode="json"))
    return await get_product(pid, ctx)


@router.patch("/products/{product_id}")
async def update_product(
    product_id: uuid.UUID, body: ProductDataIn, ctx: CatalogEditor
) -> dict[str, Any]:
    row = await _row(ctx.db, "products", product_id)
    before, before_kind = _product_item(row, {}), row.kind
    entity = await _entity(ctx.db, "product")
    cleaned = validate_record(entity, body.data, partial=True)
    tax = _tax(cleaned)
    cols, attrs = _split(cleaned, PRODUCT_COLUMNS)
    if cols.get("barcode"):
        await barcode_free(ctx.db, cols["barcode"], product_id)
    if tax is not None:
        cols["tax_bp"] = tax
    if "category" in body.model_fields_set:
        cols["category_id"] = await _category_id(ctx, body.category)
    if body.available is not None:
        cols["available"] = body.available
    if body.by_weight is not None and before_kind != "service":
        cols["kind"] = "weighed" if body.by_weight else "item"
    await _write(ctx, "products", product_id, cols, attrs)
    await _audit(
        ctx,
        "product",
        "updated",
        product_id,
        before=before,
        after=body.model_dump(mode="json", exclude_unset=True),
    )
    return await get_product(product_id, ctx)


@router.delete("/products/{product_id}", status_code=204)
async def delete_product(product_id: uuid.UUID, ctx: CatalogEditor) -> None:
    await _set_deleted(ctx, "products", "product", product_id, True)


@router.post("/products/{product_id}/restore")
async def restore_product(product_id: uuid.UUID, ctx: CatalogEditor) -> dict[str, Any]:
    row = await _row(ctx.db, "products", product_id, deleted=True)
    await barcode_free(ctx.db, row.barcode, product_id)
    await _set_deleted(ctx, "products", "product", product_id, False)
    return await get_product(product_id, ctx)


# ------------------------------------------------------------------------- customers


def _customer_item(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "data": {
            **row.attrs,
            "name": row.name,
            "phone": row.phone,
            "birthday": row.birthday.isoformat() if row.birthday else None,
            "notes": row.notes,
        },
        "balance": int(getattr(row, "balance", 0) or 0),
    }


def _customer_columns(cols: dict[str, Any]) -> dict[str, Any]:
    if cols.get("birthday"):
        cols["birthday"] = date.fromisoformat(cols["birthday"])
    return cols


@router.get("/customers")
async def list_customers(ctx: CustomersView) -> dict[str, Any]:
    rows = await ctx.db.execute(
        text(
            "select customers.*, "
            "coalesce((select sum(case when l.kind = 'sale' then l.amount else -l.amount end) "
            "from credit_ledger l where l.customer_id = customers.id), 0) as balance "
            "from customers where deleted_at is null order by id desc limit :n"
        ),
        {"n": MAX_ROWS},
    )
    return {"items": [_customer_item(r) for r in rows]}


@router.get("/customers/{customer_id}")
async def get_customer(customer_id: uuid.UUID, ctx: CustomersView) -> dict[str, Any]:
    return _customer_item(await _row(ctx.db, "customers", customer_id))


class CreditPaymentIn(BaseModel):
    amount: int = Field(gt=0, le=100_000_000)
    method: Literal["cash", "card", "transfer"]


async def _ledger(db: AsyncSession, customer_id: uuid.UUID) -> list[Any]:
    rows = await db.execute(
        text(
            "select id, kind, amount, method, order_id, created_at from credit_ledger "
            "where customer_id=:c order by id"
        ),
        {"c": customer_id},
    )
    return list(rows)


@router.get("/customers/{customer_id}/statement")
async def customer_statement(customer_id: uuid.UUID, ctx: CustomersView) -> dict[str, Any]:
    """M9.5c: every credit movement with a running balance (PRD 13.9 «كشف حساب»)."""
    customer = _customer_item(await _row(ctx.db, "customers", customer_id))
    balance = 0
    lines: list[dict[str, Any]] = []
    for r in await _ledger(ctx.db, customer_id):
        debit = r.amount if r.kind == "sale" else 0
        credit = 0 if r.kind == "sale" else r.amount
        balance += debit - credit
        lines.append(
            {
                "id": str(r.id),
                "at": r.created_at.isoformat(),
                "kind": r.kind,
                "method": r.method,
                "debit": debit,
                "credit": credit,
                "balance": balance,
            }
        )
    return {"customer": customer["data"], "balance": balance, "lines": lines}


@router.post("/customers/{customer_id}/credit-payments", status_code=201)
async def record_credit_payment(
    customer_id: uuid.UUID, body: CreditPaymentIn, ctx: Seller
) -> dict[str, Any]:
    """M9.5c: the customer pays part of what they owe; cash goes into the open drawer."""
    await _row(ctx.db, "customers", customer_id)  # 404 for another shop's customer
    await ctx.db.execute(
        text("select id from customers where id=:c for update"), {"c": customer_id}
    )  # two payments at once cannot both pass the balance check
    owed = sum(
        r.amount if r.kind == "sale" else -r.amount for r in await _ledger(ctx.db, customer_id)
    )
    if body.amount > owed:
        raise AppError("OVER_BALANCE", status_code=422)
    session = None
    if body.method == "cash":
        session = await open_session(ctx.db, await resolve_branch(ctx, None))
        if session is None:
            raise AppError("SHIFT_REQUIRED", status_code=409)
    row_id = await add_credit(ctx, customer_id, "payment", body.amount, method=body.method)
    await after_credit_payment(ctx, customer_id, body.amount)  # M12.5b: points when paid
    if session is not None:
        await ctx.db.execute(
            text(
                "insert into cash_movements (id, tenant_id, session_id, kind, amount, reason, "
                "created_by) values (:id, :t, :s, 'in', :a, :r, :u)"
            ),
            {
                "id": uuid7(),
                "t": ctx.principal.tenant_id,
                "s": session.id,
                "a": body.amount,
                "r": f"credit:{row_id}",
                "u": ctx.principal.user_id,
            },
        )
    await _audit(ctx, "customer", "credit_paid", customer_id, after=body.model_dump(mode="json"))
    return {"id": str(row_id), "balance": owed - body.amount}


@router.post("/customers", status_code=201)
async def create_customer(body: DataIn, ctx: CustomersEdit) -> dict[str, Any]:
    entity = await _entity(ctx.db, "customer")
    cols, attrs = _split(validate_record(entity, body.data, partial=False), CUSTOMER_COLUMNS)
    cols = _customer_columns(cols)
    cid = uuid7()
    await ctx.db.execute(
        text(
            "insert into customers (id, tenant_id, name, phone, birthday, notes, attrs, "
            "created_by) values (:id, :t, :n, :p, :b, :no, cast(:a as jsonb), :u)"
        ),
        {
            "id": cid,
            "t": ctx.principal.tenant_id,
            "n": cols["name"],
            "p": cols.get("phone"),
            "b": cols.get("birthday"),
            "no": cols.get("notes"),
            "a": json.dumps(attrs, ensure_ascii=False),
            "u": ctx.principal.user_id,
        },
    )
    await _audit(ctx, "customer", "created", cid, after={"fields": sorted(body.data)})
    return _customer_item(await _row(ctx.db, "customers", cid))


@router.patch("/customers/{customer_id}")
async def update_customer(
    customer_id: uuid.UUID, body: DataIn, ctx: CustomersEdit
) -> dict[str, Any]:
    await _row(ctx.db, "customers", customer_id)
    entity = await _entity(ctx.db, "customer")
    cols, attrs = _split(validate_record(entity, body.data, partial=True), CUSTOMER_COLUMNS)
    await _write(ctx, "customers", customer_id, _customer_columns(cols), attrs)
    await _audit(ctx, "customer", "updated", customer_id, after={"fields": sorted(body.data)})
    return _customer_item(await _row(ctx.db, "customers", customer_id))


@router.delete("/customers/{customer_id}", status_code=204)
async def delete_customer(customer_id: uuid.UUID, ctx: CustomersEdit) -> None:
    await _set_deleted(ctx, "customers", "customer", customer_id, True)


@router.post("/customers/{customer_id}/restore")
async def restore_customer(customer_id: uuid.UUID, ctx: CustomersEdit) -> dict[str, Any]:
    await _set_deleted(ctx, "customers", "customer", customer_id, False)
    return _customer_item(await _row(ctx.db, "customers", customer_id))


# -------------------------------------------------------------------------- invoices


@router.get("/invoices")
async def list_invoices(ctx: InvoicesView) -> dict[str, Any]:
    """Issued documents, newest first. Read-only: corrections are credit notes only."""
    rows = await ctx.db.execute(
        text(
            "select i.id, i.number, i.kind, i.issued_at, i.seller, i.net, i.vat, i.gross, "
            "(select string_agg(distinct p.method, ',') from payments p "
            " where p.order_id = i.order_id) as methods "
            "from invoices i order by i.issued_at desc, i.id desc limit :n"
        ),
        {"n": MAX_ROWS},
    )
    items = []
    for r in rows:
        sign = -1 if r.kind == "credit_note" else 1
        methods = [PAYMENT_LABELS[m] for m in (r.methods or "").split(",") if m in PAYMENT_LABELS]
        items.append(
            {
                "id": str(r.id),
                "data": {
                    "number": r.number,
                    "issued_at": r.issued_at.isoformat(),
                    "vat_number": r.seller.get("vat_number"),
                    "cr_number": r.seller.get("cr_number"),
                    "payment_method": "، ".join(methods),
                    "subtotal": sign * r.net,
                    "vat_total": sign * r.vat,
                    "total": sign * r.gross,
                },
            }
        )
    return {"items": items}
