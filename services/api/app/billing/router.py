"""Platform subscription billing, tax invoices + Arabic PDF, and webhook (M16.4)."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.billing.adapter import get_subscription_adapter, verify_webhook_signature
from app.core.deps import TenantContext, public, require, settings_of
from app.core.errors import AppError
from app.core.ids import uuid7
from app.db.tenancy import bind_tenant
from app.reports.export import export_pdf

router = APIRouter(prefix="/api/v1/billing", tags=["billing"])

BRAND_LABELS = {
    "mada": "مدى",
    "visa": "فيزا",
    "mastercard": "ماستركارد",
    "apple_pay": "أبل باي",
}

PLAN_LABELS = {
    "start": "البداية",
    "growth": "النمو",
}

CYCLE_LABELS = {
    "monthly": "شهري",
    "annual": "سنوي",
}


class PaymentMethodIn(BaseModel):
    brand: str = Field(pattern="^(mada|visa|mastercard|apple_pay)$")
    last4: str = Field(default="4242", min_length=4, max_length=4)
    payment_token: str = Field(min_length=2, max_length=120)


class PaySubscriptionIn(BaseModel):
    plan_key: str = Field(pattern="^(start|growth)$")
    cycle: str = Field(default="monthly", pattern="^(monthly|annual)$")
    branches_count: int = Field(default=1, ge=1, le=100)


class WebhookPayloadIn(BaseModel):
    event_key: str = Field(min_length=1, max_length=160)
    tenant_id: uuid.UUID
    event_type: str = Field(pattern="^(payment_succeeded|payment_failed)$")
    plan_key: str = Field(default="start", pattern="^(start|growth)$")
    cycle: str = Field(default="monthly", pattern="^(monthly|annual)$")
    branches_count: int = Field(default=1, ge=1, le=100)
    amount_halalas: int = Field(default=0, ge=0)


async def _ensure_subscription(db: AsyncSession, tenant_id: uuid.UUID) -> Any:
    row = (
        await db.execute(
            text("select * from tenant_subscriptions where tenant_id = :tid"),
            {"tid": tenant_id},
        )
    ).first()
    if row is not None:
        if (
            row.status == "past_due"
            and row.grace_until is not None
            and row.grace_until < datetime.now(UTC)
        ):
            await db.execute(
                text(
                    "update tenant_subscriptions set status = 'read_only', updated_at = now() "
                    "where tenant_id = :tid"
                ),
                {"tid": tenant_id},
            )
            await db.execute(
                text("update tenants set status = 'read_only', updated_at = now() where id = :tid"),
                {"tid": tenant_id},
            )
            return (
                await db.execute(
                    text("select * from tenant_subscriptions where tenant_id = :tid"),
                    {"tid": tenant_id},
                )
            ).one()
        return row
    t_row = (
        await db.execute(
            text("select plan_key from tenants where id = :tid"),
            {"tid": tenant_id},
        )
    ).one()
    await db.execute(
        text(
            """
            insert into tenant_subscriptions (tenant_id, plan_key)
            values (:tid, :pk)
            """
        ),
        {"tid": tenant_id, "pk": t_row.plan_key},
    )
    return (
        await db.execute(
            text("select * from tenant_subscriptions where tenant_id = :tid"),
            {"tid": tenant_id},
        )
    ).one()


async def _plan_total_halalas(
    db: AsyncSession, plan_key: str, cycle: str, branches_count: int
) -> int:
    plan = (
        await db.execute(
            text(
                "select monthly_halalas, annual_halalas, extra_branch_halalas "
                "from plans where key = :k"
            ),
            {"k": plan_key},
        )
    ).first()
    if plan is None:
        raise AppError("NOT_FOUND", status_code=404)
    base = int(plan.annual_halalas) if cycle == "annual" else int(plan.monthly_halalas)
    extra_mult = 10 if cycle == "annual" else 1
    extra = max(0, branches_count - 1) * int(plan.extra_branch_halalas) * extra_mult
    return base + extra


def _split_vat_from_gross(gross_halalas: int) -> tuple[int, int]:
    net = round(gross_halalas / 1.15)
    vat = gross_halalas - net
    return net, vat


async def _issue_invoice(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    plan_key: str,
    cycle: str,
    branches_count: int,
    gross_halalas: int,
    payment_ref: str,
) -> dict[str, Any]:
    await db.execute(
        text("select pg_advisory_xact_lock(hashtext('sub_inv_' || :tid))"),
        {"tid": str(tenant_id)},
    )
    seq = (
        await db.execute(
            text(
                "select coalesce(max(seq), 0) + 1 from subscription_invoices where tenant_id = :tid"
            ),
            {"tid": tenant_id},
        )
    ).scalar_one()
    inv_id = uuid7()
    number = f"RWQ-SUB-{int(seq):05d}"
    net, vat = _split_vat_from_gross(gross_halalas)
    await db.execute(
        text(
            """
            insert into subscription_invoices (
              id, tenant_id, seq, invoice_number, plan_key, cycle, branches_count,
              net_halalas, vat_halalas, gross_halalas, payment_ref
            )
            values (:id, :tid, :seq, :num, :pk, :cyc, :br, :net, :vat, :gross, :ref)
            """
        ),
        {
            "id": inv_id,
            "tid": tenant_id,
            "seq": seq,
            "num": number,
            "pk": plan_key,
            "cyc": cycle,
            "br": branches_count,
            "net": net,
            "vat": vat,
            "gross": gross_halalas,
            "ref": payment_ref,
        },
    )
    return {
        "id": str(inv_id),
        "invoice_number": number,
        "plan_key": plan_key,
        "cycle": cycle,
        "branches_count": branches_count,
        "net_halalas": net,
        "vat_halalas": vat,
        "gross_halalas": gross_halalas,
        "payment_ref": payment_ref,
    }


@router.get("/subscription")
async def get_subscription(
    ctx: Annotated[TenantContext, Depends(require("settings.edit"))],
) -> dict[str, Any]:
    sub = await _ensure_subscription(ctx.db, ctx.principal.tenant_id)
    invs = (
        await ctx.db.execute(
            text(
                """
                select id, invoice_number, plan_key, cycle, branches_count,
                       net_halalas, vat_halalas, gross_halalas, payment_ref, issued_at
                from subscription_invoices
                order by seq desc
                limit 50
                """
            )
        )
    ).all()
    return {
        "subscription": {
            "plan_key": sub.plan_key,
            "cycle": sub.cycle,
            "branches_count": int(sub.branches_count),
            "status": sub.status,
            "provider": sub.provider,
            "payment_method_label": sub.payment_method_label,
            "grace_until": sub.grace_until.isoformat() if sub.grace_until else None,
            "current_period_end": sub.current_period_end.isoformat(),
            "cancel_reason": sub.cancel_reason,
        },
        "invoices": [
            {
                "id": str(r.id),
                "invoice_number": r.invoice_number,
                "plan_key": r.plan_key,
                "cycle": r.cycle,
                "branches_count": int(r.branches_count),
                "net_halalas": int(r.net_halalas),
                "vat_halalas": int(r.vat_halalas),
                "gross_halalas": int(r.gross_halalas),
                "payment_ref": r.payment_ref,
                "issued_at": r.issued_at.isoformat(),
            }
            for r in invs
        ],
    }


@router.post("/payment-method")
async def save_payment_method(
    body: PaymentMethodIn,
    ctx: Annotated[TenantContext, Depends(require("settings.edit"))],
) -> dict[str, str]:
    await _ensure_subscription(ctx.db, ctx.principal.tenant_id)
    label = (
        BRAND_LABELS[body.brand]
        if body.brand == "apple_pay"
        else f"{BRAND_LABELS[body.brand]} •••• {body.last4}"
    )
    await ctx.db.execute(
        text(
            """
            update tenant_subscriptions
            set payment_method_label = :lbl, payment_token = :tok, updated_at = now()
            where tenant_id = :tid
            """
        ),
        {"lbl": label, "tok": body.payment_token, "tid": ctx.principal.tenant_id},
    )
    return {"payment_method_label": label}


@router.post("/pay", status_code=201)
async def pay_subscription(
    body: PaySubscriptionIn,
    ctx: Annotated[TenantContext, Depends(require("settings.edit"))],
) -> dict[str, Any]:
    sub = await _ensure_subscription(ctx.db, ctx.principal.tenant_id)
    gross = await _plan_total_halalas(ctx.db, body.plan_key, body.cycle, body.branches_count)
    adapter = get_subscription_adapter()
    result = await adapter.charge(
        amount_halalas=gross,
        currency="SAR",
        payment_token=sub.payment_token or "tok_default",
        idempotency_key=str(uuid7()),
    )
    if not result.ok:
        grace = datetime.now(UTC) + timedelta(days=7)
        await ctx.db.execute(
            text(
                """
                update tenant_subscriptions
                set status = 'past_due', grace_until = :grace, updated_at = now()
                where tenant_id = :tid
                """
            ),
            {"grace": grace, "tid": ctx.principal.tenant_id},
        )
        raise AppError("BILLING_PAYMENT_FAILED", status_code=402)

    days = 365 if body.cycle == "annual" else 30
    period_end = datetime.now(UTC) + timedelta(days=days)
    await ctx.db.execute(
        text(
            """
            update tenant_subscriptions
            set plan_key = :pk, cycle = :cyc, branches_count = :br,
                status = 'active', grace_until = null,
                current_period_start = now(), current_period_end = :pend,
                updated_at = now()
            where tenant_id = :tid
            """
        ),
        {
            "pk": body.plan_key,
            "cyc": body.cycle,
            "br": body.branches_count,
            "pend": period_end,
            "tid": ctx.principal.tenant_id,
        },
    )
    await ctx.db.execute(
        text(
            "update tenants set plan_key = :pk, status = 'active', updated_at = now() "
            "where id = :tid"
        ),
        {"pk": body.plan_key, "tid": ctx.principal.tenant_id},
    )
    inv = await _issue_invoice(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        plan_key=body.plan_key,
        cycle=body.cycle,
        branches_count=body.branches_count,
        gross_halalas=gross,
        payment_ref=result.ref,
    )
    return {"status": "active", "invoice": inv}


@router.post("/webhook/{provider}", dependencies=[Depends(public())])
async def billing_webhook(
    provider: str,
    request: Request,
    x_riwaq_signature: Annotated[str, Header()] = "",
) -> dict[str, Any]:
    if provider not in {"moyasar", "tap", "fake"}:
        raise AppError("NOT_FOUND", status_code=404)
    raw = await request.body()
    settings = settings_of(request)
    if not verify_webhook_signature(settings.jwt_secret, raw, x_riwaq_signature):
        raise AppError("BILLING_WEBHOOK_INVALID", status_code=401)

    payload = WebhookPayloadIn.model_validate_json(raw)
    maker = request.app.state.sessionmaker
    async with maker() as session, session.begin():
        await bind_tenant(session, payload.tenant_id)
        existing = (
            await session.execute(
                text("select id from subscription_events where event_key = :ek"),
                {"ek": payload.event_key},
            )
        ).first()
        if existing is not None:
            return {"ok": True, "duplicate": True}

        await session.execute(
            text(
                """
                insert into subscription_events
                  (id, tenant_id, event_key, provider, event_type, amount_halalas, payload)
                values (:id, :tid, :ek, :prov, :et, :amt, cast(:pl as jsonb))
                """
            ),
            {
                "id": uuid7(),
                "tid": payload.tenant_id,
                "ek": payload.event_key,
                "prov": provider,
                "et": payload.event_type,
                "amt": payload.amount_halalas,
                "pl": json.dumps(payload.model_dump(mode="json"), ensure_ascii=False),
            },
        )
        await _ensure_subscription(session, payload.tenant_id)

        if payload.event_type == "payment_succeeded":
            days = 365 if payload.cycle == "annual" else 30
            await session.execute(
                text(
                    """
                    update tenant_subscriptions
                    set plan_key = :pk, cycle = :cyc, branches_count = :br,
                        provider = :prov, status = 'active', grace_until = null,
                        current_period_start = now(),
                        current_period_end = now() + make_interval(days => :days),
                        updated_at = now()
                    where tenant_id = :tid
                    """
                ),
                {
                    "pk": payload.plan_key,
                    "cyc": payload.cycle,
                    "br": payload.branches_count,
                    "prov": provider,
                    "days": days,
                    "tid": payload.tenant_id,
                },
            )
            await session.execute(
                text(
                    "update tenants set plan_key = :pk, status = 'active', updated_at = now() "
                    "where id = :tid"
                ),
                {"pk": payload.plan_key, "tid": payload.tenant_id},
            )
            gross = payload.amount_halalas or await _plan_total_halalas(
                session, payload.plan_key, payload.cycle, payload.branches_count
            )
            await _issue_invoice(
                session,
                tenant_id=payload.tenant_id,
                plan_key=payload.plan_key,
                cycle=payload.cycle,
                branches_count=payload.branches_count,
                gross_halalas=gross,
                payment_ref=payload.event_key,
            )
        else:
            await session.execute(
                text(
                    """
                    update tenant_subscriptions
                    set status = 'past_due', grace_until = now() + interval '7 days',
                        updated_at = now()
                    where tenant_id = :tid
                    """
                ),
                {"tid": payload.tenant_id},
            )

    return {"ok": True, "duplicate": False}


def _render_invoice_pdf(inv: Any, tenant_name: str) -> bytes:
    issued_riyadh = inv.issued_at.astimezone(ZoneInfo("Asia/Riyadh")).strftime("%Y-%m-%d %H:%M")
    headers = ["البند", "الصافي (ر.س)", "الضريبة 15% (ر.س)", "الإجمالي (ر.س)"]
    plan_label = PLAN_LABELS.get(inv.plan_key, inv.plan_key)
    cycle_label = CYCLE_LABELS.get(inv.cycle, inv.cycle)
    row = [
        f"اشتراك رِواق ({plan_label} - {cycle_label} - {inv.branches_count} فرع)",
        f"{inv.net_halalas / 100:.2f}",
        f"{inv.vat_halalas / 100:.2f}",
        f"{inv.gross_halalas / 100:.2f}",
    ]
    return export_pdf(
        title=f"فاتورة اشتراك ضريبية - {inv.invoice_number}",
        subtitle=f"النشاط: {tenant_name} | التاريخ: {issued_riyadh}",
        headers=headers,
        rows=[row],
        summary_lines=[
            f"رقم المرجع: {inv.payment_ref}",
            f"الإجمالي شامل الضريبة: {inv.gross_halalas / 100:.2f} ر.س",
        ],
    )


@router.get("/invoices/{invoice_id}/pdf")
async def download_invoice_pdf(
    invoice_id: uuid.UUID,
    ctx: Annotated[TenantContext, Depends(require("settings.edit"))],
) -> Response:
    inv = (
        await ctx.db.execute(
            text("select * from subscription_invoices where id = :id"),
            {"id": invoice_id},
        )
    ).first()
    if inv is None:
        raise AppError("NOT_FOUND", status_code=404)
    tenant_name = (
        await ctx.db.execute(
            text("select name from tenants where id = :tid"),
            {"tid": ctx.principal.tenant_id},
        )
    ).scalar_one()
    pdf_bytes = _render_invoice_pdf(inv, tenant_name)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{inv.invoice_number}.pdf"'},
    )


class CancelSubscriptionIn(BaseModel):
    reason: str = Field(default="", max_length=300)


async def _compute_proration(
    db: AsyncSession,
    sub: Any,
    target_plan: str,
    target_cycle: str,
    target_branches: int,
) -> dict[str, int]:
    period_days = 365 if sub.cycle == "annual" else 30
    remaining_days = max(0, min(period_days, (sub.current_period_end - datetime.now(UTC)).days + 1))
    old_total = await _plan_total_halalas(db, sub.plan_key, sub.cycle, int(sub.branches_count))
    new_total = await _plan_total_halalas(db, target_plan, target_cycle, target_branches)
    unused_credit = (old_total * remaining_days) // period_days
    new_charge = (new_total * remaining_days) // period_days
    delta = max(0, new_charge - unused_credit)
    return {
        "old_total_halalas": old_total,
        "new_total_halalas": new_total,
        "remaining_days": remaining_days,
        "delta_halalas": delta,
    }


@router.get("/proration-preview")
async def proration_preview(
    ctx: Annotated[TenantContext, Depends(require("settings.edit"))],
    plan_key: str = Query(pattern="^(start|growth)$"),
    cycle: str = Query(default="monthly", pattern="^(monthly|annual)$"),
    branches_count: int = Query(default=1, ge=1, le=100),
) -> dict[str, int]:
    sub = await _ensure_subscription(ctx.db, ctx.principal.tenant_id)
    return await _compute_proration(ctx.db, sub, plan_key, cycle, branches_count)


@router.post("/change-plan")
async def change_plan(
    body: PaySubscriptionIn,
    ctx: Annotated[TenantContext, Depends(require("settings.edit"))],
) -> dict[str, Any]:
    sub = await _ensure_subscription(ctx.db, ctx.principal.tenant_id)
    proration = await _compute_proration(
        ctx.db, sub, body.plan_key, body.cycle, body.branches_count
    )
    delta = proration["delta_halalas"]
    invoice: dict[str, Any] | None = None
    if delta > 0:
        adapter = get_subscription_adapter()
        result = await adapter.charge(
            amount_halalas=delta,
            currency="SAR",
            payment_token=sub.payment_token or "tok_default",
            idempotency_key=str(uuid7()),
        )
        if not result.ok:
            raise AppError("BILLING_PAYMENT_FAILED", status_code=402)
        invoice = await _issue_invoice(
            ctx.db,
            tenant_id=ctx.principal.tenant_id,
            plan_key=body.plan_key,
            cycle=body.cycle,
            branches_count=body.branches_count,
            gross_halalas=delta,
            payment_ref=result.ref,
        )

    await ctx.db.execute(
        text(
            """
            update tenant_subscriptions
            set plan_key = :pk, cycle = :cyc, branches_count = :br,
                status = 'active', updated_at = now()
            where tenant_id = :tid
            """
        ),
        {
            "pk": body.plan_key,
            "cyc": body.cycle,
            "br": body.branches_count,
            "tid": ctx.principal.tenant_id,
        },
    )
    await ctx.db.execute(
        text(
            "update tenants set plan_key = :pk, status = 'active', updated_at = now() "
            "where id = :tid"
        ),
        {"pk": body.plan_key, "tid": ctx.principal.tenant_id},
    )
    return {
        "plan_key": body.plan_key,
        "cycle": body.cycle,
        "branches_count": body.branches_count,
        "delta_halalas": delta,
        "invoice": invoice,
    }


@router.post("/cancel")
async def cancel_subscription(
    body: CancelSubscriptionIn,
    ctx: Annotated[TenantContext, Depends(require("settings.edit"))],
) -> dict[str, str]:
    await _ensure_subscription(ctx.db, ctx.principal.tenant_id)
    await ctx.db.execute(
        text(
            """
            update tenant_subscriptions
            set status = 'canceled', cancel_reason = :reason, canceled_at = now(),
                updated_at = now()
            where tenant_id = :tid
            """
        ),
        {"reason": body.reason.strip(), "tid": ctx.principal.tenant_id},
    )
    return {"status": "canceled"}
