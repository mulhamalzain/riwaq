"""Expenses CRUD + period totals (M14.1, PRD 13.9)."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.branding.router import MAX_BYTES, reencode
from app.core.audit import record as record_audit
from app.core.deps import TenantContext, require
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.storage import Storage, tenant_key

router = APIRouter(prefix="/api/v1/expenses", tags=["expenses"])

ViewExpenses = Annotated[TenantContext, Depends(require("expenses.view"))]
ManageExpenses = Annotated[TenantContext, Depends(require("expenses.manage"))]

ExpenseCategory = Literal[
    "rent",
    "salaries",
    "utilities",
    "materials",
    "maintenance",
    "marketing",
    "other",
]


class ExpenseCreate(BaseModel):
    branch_id: uuid.UUID | None = None
    category: ExpenseCategory
    title: str = Field(min_length=1, max_length=160)
    amount_halalas: int = Field(gt=0, le=1_000_000_000)
    vat_halalas: int = Field(default=0, ge=0, le=1_000_000_000)
    expense_date: date
    recurring_monthly: bool = False
    attachment_media_id: uuid.UUID | None = None
    notes: str = Field(default="", max_length=300)


class ExpensePatch(BaseModel):
    branch_id: uuid.UUID | None = None
    category: ExpenseCategory | None = None
    title: str | None = Field(default=None, min_length=1, max_length=160)
    amount_halalas: int | None = Field(default=None, gt=0, le=1_000_000_000)
    vat_halalas: int | None = Field(default=None, ge=0, le=1_000_000_000)
    expense_date: date | None = None
    recurring_monthly: bool | None = None
    attachment_media_id: uuid.UUID | None = None
    notes: str | None = Field(default=None, max_length=300)


class ExpenseOut(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID | None
    category: str
    title: str
    amount_halalas: int
    vat_halalas: int
    expense_date: date
    recurring_monthly: bool
    attachment_media_id: uuid.UUID | None
    notes: str


class ExpensesListOut(BaseModel):
    items: list[ExpenseOut]
    total_halalas: int
    total_vat_halalas: int


async def _check_branch(db: AsyncSession, ctx: TenantContext, branch_id: uuid.UUID | None) -> None:
    if branch_id is None:
        return
    if ctx.principal.branch_ids and branch_id not in ctx.principal.branch_ids:
        raise AppError("PERMISSION_DENIED", status_code=403)
    row = (
        await db.execute(
            text("select 1 from branches where id = :bid and tenant_id = :tid"),
            {"bid": branch_id, "tid": ctx.principal.tenant_id},
        )
    ).first()
    if row is None:
        raise AppError("EXPENSE_BRANCH_NOT_FOUND", status_code=422)


@router.get("", response_model=ExpensesListOut)
async def list_expenses(
    ctx: ViewExpenses,
    from_date: Annotated[date | None, Query(alias="from")] = None,
    to_date: Annotated[date | None, Query(alias="to")] = None,
    branch_id: uuid.UUID | None = None,
    category: ExpenseCategory | None = None,
) -> ExpensesListOut:
    allowed: list[uuid.UUID] | None = None
    if ctx.principal.branch_ids:
        allowed = list(ctx.principal.branch_ids)
        if branch_id is not None and branch_id not in allowed:
            raise AppError("PERMISSION_DENIED", status_code=403)

    rows = (
        (
            await ctx.db.execute(
                text(
                    """
                select id, branch_id, category, title, amount_halalas, vat_halalas,
                       expense_date, recurring_monthly, attachment_media_id, notes
                from expenses
                where tenant_id = :tid
                  and deleted_at is null
                  and (
                    cast(:from_date as date) is null
                    or expense_date >= cast(:from_date as date)
                  )
                  and (
                    cast(:to_date as date) is null
                    or expense_date <= cast(:to_date as date)
                  )
                  and (
                    cast(:category as text) is null
                    or category = cast(:category as text)
                  )
                  and (
                    cast(:branch_id as uuid) is null
                    or branch_id = cast(:branch_id as uuid)
                  )
                  and (
                    cast(:allowed_branches as uuid[]) is null
                    or branch_id = any(cast(:allowed_branches as uuid[]))
                  )
                order by expense_date desc, created_at desc
                limit 500
                """
                ),
                {
                    "tid": ctx.principal.tenant_id,
                    "from_date": from_date,
                    "to_date": to_date,
                    "category": category,
                    "branch_id": branch_id,
                    "allowed_branches": allowed,
                },
            )
        )
        .mappings()
        .all()
    )

    items = [
        ExpenseOut(
            id=r["id"],
            branch_id=r["branch_id"],
            category=r["category"],
            title=r["title"],
            amount_halalas=r["amount_halalas"],
            vat_halalas=r["vat_halalas"],
            expense_date=r["expense_date"],
            recurring_monthly=r["recurring_monthly"],
            attachment_media_id=r["attachment_media_id"],
            notes=r["notes"],
        )
        for r in rows
    ]
    return ExpensesListOut(
        items=items,
        total_halalas=sum(i.amount_halalas for i in items),
        total_vat_halalas=sum(i.vat_halalas for i in items),
    )


@router.post("", status_code=201, response_model=ExpenseOut)
async def create_expense(body: ExpenseCreate, ctx: ManageExpenses) -> ExpenseOut:
    if body.vat_halalas > body.amount_halalas:
        raise AppError("EXPENSE_VAT_EXCEEDS_AMOUNT", status_code=422)
    exp_id = uuid7()
    await _check_branch(ctx.db, ctx, body.branch_id)
    await ctx.db.execute(
        text(
            """
            insert into expenses (
              id, tenant_id, branch_id, category, title, amount_halalas, vat_halalas,
              expense_date, recurring_monthly, attachment_media_id, notes, created_by
            )
            values (
              :id, :tid, :branch_id, :category, :title, :amount_halalas, :vat_halalas,
              :expense_date, :recurring_monthly, :attachment_media_id, :notes, :uid
            )
            """
        ),
        {
            "id": exp_id,
            "tid": ctx.principal.tenant_id,
            "branch_id": body.branch_id,
            "category": body.category,
            "title": body.title.strip(),
            "amount_halalas": body.amount_halalas,
            "vat_halalas": body.vat_halalas,
            "expense_date": body.expense_date,
            "recurring_monthly": body.recurring_monthly,
            "attachment_media_id": body.attachment_media_id,
            "notes": body.notes.strip(),
            "uid": ctx.principal.user_id,
        },
    )
    await record_audit(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="expense.created",
        entity="expense",
        entity_id=exp_id,
        after={"category": body.category, "amount_halalas": body.amount_halalas},
    )
    return ExpenseOut(
        id=exp_id,
        branch_id=body.branch_id,
        category=body.category,
        title=body.title.strip(),
        amount_halalas=body.amount_halalas,
        vat_halalas=body.vat_halalas,
        expense_date=body.expense_date,
        recurring_monthly=body.recurring_monthly,
        attachment_media_id=body.attachment_media_id,
        notes=body.notes.strip(),
    )


@router.patch("/{expense_id}", response_model=ExpenseOut)
async def update_expense(
    expense_id: uuid.UUID, body: ExpensePatch, ctx: ManageExpenses
) -> ExpenseOut:
    existing = (
        (
            await ctx.db.execute(
                text(
                    """
                select id, branch_id, category, title, amount_halalas, vat_halalas,
                       expense_date, recurring_monthly, attachment_media_id, notes
                from expenses
                where id = :id and tenant_id = :tid and deleted_at is null
                for update
                """
                ),
                {"id": expense_id, "tid": ctx.principal.tenant_id},
            )
        )
        .mappings()
        .first()
    )
    if existing is None:
        raise AppError("NOT_FOUND", status_code=404)

    fields_set = body.model_fields_set
    new_branch = body.branch_id if "branch_id" in fields_set else existing["branch_id"]
    await _check_branch(ctx.db, ctx, new_branch)

    new_amount = (
        body.amount_halalas if body.amount_halalas is not None else existing["amount_halalas"]
    )
    new_vat = body.vat_halalas if body.vat_halalas is not None else existing["vat_halalas"]
    if new_vat > new_amount:
        raise AppError("EXPENSE_VAT_EXCEEDS_AMOUNT", status_code=422)

    new_category = body.category if body.category is not None else existing["category"]
    new_title = body.title.strip() if body.title is not None else existing["title"]
    new_date = body.expense_date if body.expense_date is not None else existing["expense_date"]
    new_recurring = (
        body.recurring_monthly
        if body.recurring_monthly is not None
        else existing["recurring_monthly"]
    )
    new_media = (
        body.attachment_media_id
        if "attachment_media_id" in fields_set
        else existing["attachment_media_id"]
    )
    new_notes = body.notes.strip() if body.notes is not None else existing["notes"]

    await ctx.db.execute(
        text(
            """
            update expenses
            set branch_id = :branch_id,
                category = :category,
                title = :title,
                amount_halalas = :amount_halalas,
                vat_halalas = :vat_halalas,
                expense_date = :expense_date,
                recurring_monthly = :recurring_monthly,
                attachment_media_id = :attachment_media_id,
                notes = :notes,
                updated_at = now()
            where id = :id and tenant_id = :tid
            """
        ),
        {
            "id": expense_id,
            "tid": ctx.principal.tenant_id,
            "branch_id": new_branch,
            "category": new_category,
            "title": new_title,
            "amount_halalas": new_amount,
            "vat_halalas": new_vat,
            "expense_date": new_date,
            "recurring_monthly": new_recurring,
            "attachment_media_id": new_media,
            "notes": new_notes,
        },
    )
    await record_audit(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="expense.updated",
        entity="expense",
        entity_id=expense_id,
        after={"amount_halalas": new_amount},
    )

    return ExpenseOut(
        id=expense_id,
        branch_id=new_branch,
        category=new_category,
        title=new_title,
        amount_halalas=new_amount,
        vat_halalas=new_vat,
        expense_date=new_date,
        recurring_monthly=new_recurring,
        attachment_media_id=new_media,
        notes=new_notes,
    )


@router.delete("/{expense_id}", status_code=204)
async def delete_expense(expense_id: uuid.UUID, ctx: ManageExpenses) -> None:
    row = (
        await ctx.db.execute(
            text(
                """
                update expenses
                set deleted_at = now(), updated_at = now()
                where id = :id and tenant_id = :tid and deleted_at is null
                returning id
                """
            ),
            {"id": expense_id, "tid": ctx.principal.tenant_id},
        )
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    await record_audit(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="expense.deleted",
        entity="expense",
        entity_id=expense_id,
    )


@router.post("/attachments", status_code=201)
async def upload_expense_attachment(
    file: UploadFile, ctx: ManageExpenses, request: Request
) -> dict[str, str]:
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise AppError("IMAGE_TOO_BIG", status_code=413)
    try:
        png = reencode(data, max_side=1024)
    except AppError as exc:
        raise AppError("IMAGE_INVALID", status_code=422) from exc
    media_id = uuid7()
    storage: Storage = request.app.state.storage
    await storage.put(
        tenant_key(ctx.principal.tenant_id, f"media/{media_id}.png"),
        png,
        "image/png",
    )
    return {"id": str(media_id)}
