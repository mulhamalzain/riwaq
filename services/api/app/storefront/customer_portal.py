"""M13.5 Part B: Optional Customer Account (Phone OTP, loyalty, orders, saved addresses).

Security invariants:
- Customer tokens are issued with `typ='customer_access'` and `aud='customer'`, so every
  merchant endpoint (`decode_access`) rejects them with 401.
- Every customer route declares `public()` for `check_permissions.py` and enforces
  `CustomerCtx` (`decode_customer_access` + slug tenant match + `bind_tenant`).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import UserDb, limiter_of, public, settings_of
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.ratelimit import enforce
from app.core.security import (
    CustomerClaims,
    decode_customer_access,
    hash_otp,
    issue_customer_access,
    new_otp,
    same,
)
from app.core.types import Phone
from app.pos.loyalty import balance as points_balance
from app.pos.rewards import customer_cards as stamp_cards
from app.storefront.router import clean_text, resolve_public_tenant

router = APIRouter(prefix="/api/v1/public/s", tags=["customer-portal"])

OTP_TTL = timedelta(minutes=5)
OTP_MAX_ATTEMPTS = 5


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


class CustomerOtpRequestIn(BaseModel):
    phone: Phone


class CustomerOtpVerifyIn(BaseModel):
    phone: Phone
    code: str = Field(pattern=r"^\d{6}$")
    name: str | None = Field(default=None, max_length=120)


class AddressIn(BaseModel):
    label: str = Field(min_length=1, max_length=60)
    address: str = Field(min_length=3, max_length=300)
    notes: str = Field(default="", max_length=200)


@dataclass(frozen=True)
class CustomerContext:
    claims: CustomerClaims
    db: AsyncSession


async def customer_ctx(slug: str, request: Request, db: UserDb) -> CustomerContext:
    auth = request.headers.get("authorization", "")
    if not auth.startswith("Bearer "):
        raise AppError("SESSION_EXPIRED", status_code=401)
    claims = decode_customer_access(settings_of(request), auth[7:].strip())
    tenant_id, _, _ = await resolve_public_tenant(db, slug)
    if claims.tenant_id != tenant_id:
        raise AppError("NOT_FOUND", status_code=404)
    return CustomerContext(claims=claims, db=db)


Customer = Annotated[CustomerContext, Depends(customer_ctx)]


@router.post("/{slug}/customer/auth/request-otp", status_code=204, dependencies=[Depends(public())])
async def request_customer_otp(
    slug: str, body: CustomerOtpRequestIn, request: Request, db: UserDb
) -> None:
    await enforce(limiter_of(request), f"sf_otp_req:{_client_ip(request)}", limit=10, window_s=300)
    tenant_id, tenant, _ = await resolve_public_tenant(db, slug)
    code = new_otp()
    await db.execute(
        text(
            "insert into customer_otp_codes (id, tenant_id, phone, code_hash, expires_at) "
            "values (:id, :t, :p, :h, :e)"
        ),
        {
            "id": uuid7(),
            "t": tenant_id,
            "p": body.phone,
            "h": hash_otp(settings_of(request), body.phone, code),
            "e": datetime.now(UTC) + OTP_TTL,
        },
    )
    await request.app.state.sms.send(
        body.phone, f"رمز التحقق لحسابك في {clean_text(str(tenant.name))}: {code}"
    )


@router.post("/{slug}/customer/auth/verify-otp", dependencies=[Depends(public())])
async def verify_customer_otp(
    slug: str, body: CustomerOtpVerifyIn, request: Request, db: UserDb
) -> dict[str, Any]:
    await enforce(limiter_of(request), f"sf_otp_ver:{_client_ip(request)}", limit=20, window_s=300)
    tenant_id, _, _ = await resolve_public_tenant(db, slug)
    row = (
        await db.execute(
            text(
                "select id, code_hash, attempts, expires_at, used_at "
                "from customer_otp_codes where phone=:p order by created_at desc limit 1"
            ),
            {"p": body.phone},
        )
    ).first()
    if row is None or row.used_at is not None or row.expires_at < datetime.now(UTC):
        raise AppError("OTP_EXPIRED", status_code=401)
    if row.attempts >= OTP_MAX_ATTEMPTS:
        raise AppError("OTP_EXPIRED", status_code=401)
    if not same(row.code_hash, hash_otp(settings_of(request), body.phone, body.code)):
        await db.execute(
            text("update customer_otp_codes set attempts = attempts + 1 where id=:id"),
            {"id": row.id},
        )
        raise AppError("INVALID_OTP", status_code=401)

    await db.execute(
        text("update customer_otp_codes set used_at = now() where id=:id"), {"id": row.id}
    )

    cust = (
        await db.execute(
            text("select id, name, phone from customers where phone=:p and deleted_at is null"),
            {"p": body.phone},
        )
    ).first()
    if cust is None:
        cid = uuid7()
        cname = clean_text(body.name) or body.phone
        await db.execute(
            text("insert into customers (id, tenant_id, name, phone) values (:id, :t, :n, :p)"),
            {"id": cid, "t": tenant_id, "n": cname, "p": body.phone},
        )
        cust = (
            await db.execute(
                text("select id, name, phone from customers where id=:id"), {"id": cid}
            )
        ).one()

    token = issue_customer_access(
        settings_of(request), uuid.UUID(str(cust.id)), tenant_id, str(cust.phone)
    )
    return {
        "access_token": token,
        "customer": {"id": str(cust.id), "name": cust.name, "phone": cust.phone},
    }


@router.get("/{slug}/customer/me", dependencies=[Depends(public())])
async def get_customer_me(ctx: Customer) -> dict[str, Any]:
    cust = (
        await ctx.db.execute(
            text("select id, name, phone from customers where id=:id and deleted_at is null"),
            {"id": ctx.claims.customer_id},
        )
    ).first()
    if cust is None:
        raise AppError("NOT_FOUND", status_code=404)

    bal = await points_balance(ctx.db, ctx.claims.customer_id)
    cards = await stamp_cards(ctx.db, ctx.claims.customer_id)
    orders = (
        await ctx.db.execute(
            text(
                "select id, order_number, status, fulfillment, gross, created_at "
                "from online_orders where customer_id=:c or customer_phone=:p "
                "order by created_at desc limit 20"
            ),
            {"c": ctx.claims.customer_id, "p": ctx.claims.phone},
        )
    ).all()

    return {
        "customer": {"id": str(cust.id), "name": cust.name, "phone": cust.phone},
        "loyalty": {
            "points": bal.points,
            "next_expiry": bal.next_expiry.isoformat() if bal.next_expiry else None,
            "cards": cards,
        },
        "orders": [
            {
                "id": str(o.id),
                "order_number": int(o.order_number),
                "status": o.status,
                "fulfillment": o.fulfillment,
                "gross": int(o.gross),
                "created_at": o.created_at.isoformat(),
            }
            for o in orders
        ],
    }


@router.get("/{slug}/customer/addresses", dependencies=[Depends(public())])
async def list_customer_addresses(ctx: Customer) -> dict[str, Any]:
    rows = (
        await ctx.db.execute(
            text(
                "select id, label, address, notes from customer_addresses "
                "where customer_id=:c order by created_at desc"
            ),
            {"c": ctx.claims.customer_id},
        )
    ).all()
    return {
        "items": [
            {"id": str(r.id), "label": r.label, "address": r.address, "notes": r.notes}
            for r in rows
        ]
    }


@router.post("/{slug}/customer/addresses", status_code=201, dependencies=[Depends(public())])
async def create_customer_address(body: AddressIn, ctx: Customer) -> dict[str, Any]:
    label = clean_text(body.label)
    addr = clean_text(body.address)
    if not label or len(addr) < 3:
        raise AppError("VALIDATION_ERROR", status_code=422)
    aid = uuid7()
    await ctx.db.execute(
        text(
            "insert into customer_addresses (id, tenant_id, customer_id, label, address, notes) "
            "values (:id, :t, :c, :l, :a, :n)"
        ),
        {
            "id": aid,
            "t": ctx.claims.tenant_id,
            "c": ctx.claims.customer_id,
            "l": label,
            "a": addr,
            "n": clean_text(body.notes),
        },
    )
    return {"id": str(aid), "label": label, "address": addr, "notes": clean_text(body.notes)}


@router.delete(
    "/{slug}/customer/addresses/{address_id}", status_code=204, dependencies=[Depends(public())]
)
async def delete_customer_address(address_id: uuid.UUID, ctx: Customer) -> None:
    res = await ctx.db.execute(
        text("delete from customer_addresses where id=:id and customer_id=:c"),
        {"id": address_id, "c": ctx.claims.customer_id},
    )
    if res.rowcount == 0:  # type: ignore[attr-defined]
        raise AppError("NOT_FOUND", status_code=404)
