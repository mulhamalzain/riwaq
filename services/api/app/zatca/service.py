"""ZATCA integration with invoicing (PRD 14.2): one EGS per branch, every invoice and credit
note signed inside the sale's transaction (so the hash chain cannot fork), reporting with
retries, and a health summary for the home screen."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import segno
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import uuid7
from app.zatca.invoice_xml import INITIAL_PIH, DocLine, InvoiceDoc, sign
from app.zatca.keys import (
    build_csr,
    decrypt_private_key,
    encrypt_private_key,
    new_private_key,
    simulator_certificate,
)
from app.zatca.simulator import validate

REPORT_DEADLINE = timedelta(hours=24)  # simplified invoices: report within 24h
WARN_AFTER = timedelta(hours=20)

ERRORS_AR = {
    "HASH_MISMATCH": "بصمة الفاتورة لا تطابق محتواها.",
    "BAD_SIGNATURE": "توقيع الفاتورة غير صحيح.",
    "PIH_MISMATCH": "تسلسل الفواتير غير متصل.",
    "ICV_OUT_OF_SEQUENCE": "عدّاد الفواتير غير متسلسل.",
}


async def _device(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    branch_id: uuid.UUID,
    master_key: str,
    seller: dict[str, Any],
) -> Any:
    row = (
        await db.execute(
            text("select * from zatca_devices where branch_id=:b for update"), {"b": branch_id}
        )
    ).first()
    if row:
        return row
    key = new_private_key()
    serial = f"1-riwaq|2-1.0|3-{branch_id}"
    csr = build_csr(
        key,
        common_name=f"EGS-{str(branch_id)[:8]}",
        org=seller["name"],
        org_unit=seller["branch"],
        vat_number=seller["vat_number"],
        egs_serial=serial,
        address=seller.get("address") or seller["name"],
        category="retail",
        production=False,
    )
    # Simulator certificate until the owner completes ZATCA onboarding (OTP -> CSID).
    cert = simulator_certificate(key, f"EGS-{str(branch_id)[:8]}")
    await db.execute(
        text(
            "insert into zatca_devices (id, tenant_id, branch_id, egs_serial, environment, "
            "private_key_enc, csr, certificate, icv, last_hash) values (:id, :t, :b, :s, "
            "'simulator', "
            ":k, :csr, :cert, 0, :h)"
        ),
        {
            "id": uuid7(),
            "t": tenant_id,
            "b": branch_id,
            "s": serial,
            "k": encrypt_private_key(key, master_key),
            "csr": csr,
            "cert": cert,
            "h": INITIAL_PIH,
        },
    )
    return (
        await db.execute(
            text("select * from zatca_devices where branch_id=:b for update"), {"b": branch_id}
        )
    ).one()


async def sign_invoice(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    branch_id: uuid.UUID,
    invoice_id: uuid.UUID,
    master_key: str,
    number: str,
    kind: str,
    issued_at: datetime,
    seller: dict[str, Any],
    lines: list[dict[str, Any]],
    net: int,
    vat: int,
    gross: int,
    payment_method: str,
    original_number: str | None = None,
    reason: str | None = None,
) -> None:
    doc_uuid = uuid.uuid4()
    if not seller.get("vat_number"):
        # No VAT registration yet: nothing to sign or report; shown on the health card.
        await db.execute(
            text(
                "insert into zatca_documents (invoice_id, tenant_id, uuid, status) "
                "values (:i, :t, :u, 'not_registered')"
            ),
            {"i": invoice_id, "t": tenant_id, "u": doc_uuid},
        )
        return
    device = await _device(db, tenant_id, branch_id, master_key, seller)
    icv = int(device.icv) + 1
    doc = InvoiceDoc(
        number=number,
        uuid=str(doc_uuid),
        issued_at=issued_at,
        kind=kind,
        seller_name=seller["name"],
        vat_number=seller["vat_number"],
        cr_number=seller.get("cr_number"),
        address=seller.get("address"),
        lines=[
            DocLine(
                line["name"],
                line["qty_milli"],
                line["net"],
                line["vat"],
                line["gross"],
                line["tax_bp"],
            )
            for line in lines
        ],
        net=net,
        vat=vat,
        gross=gross,
        icv=icv,
        pih=device.last_hash,
        payment_method=payment_method,
        original_number=original_number,
        reason=reason,
    )
    signed = sign(
        doc, decrypt_private_key(bytes(device.private_key_enc), master_key), device.certificate
    )
    await db.execute(
        text("update zatca_devices set icv=:icv, last_hash=:h where id=:id"),
        {"icv": icv, "h": signed.hash, "id": device.id},
    )
    await db.execute(
        text(
            "insert into zatca_documents (invoice_id, tenant_id, device_id, icv, uuid, hash, "
            "pih, xml, qr, "
            "status) values (:i, :t, :d, :icv, :u, :h, :pih, :xml, :qr, 'pending')"
        ),
        {
            "i": invoice_id,
            "t": tenant_id,
            "d": device.id,
            "icv": icv,
            "u": doc_uuid,
            "h": signed.hash,
            "pih": device.last_hash,
            "xml": signed.xml,
            "qr": signed.qr,
        },
    )


def qr_svg(qr_b64: str) -> str:
    """QR image for the receipt (SVG). Always black on white so scanners read it, including
    when the app is in dark mode."""
    return segno.make(qr_b64, error="m").svg_inline(scale=3, dark="black", light="white")


async def report_pending(db: AsyncSession, limit: int = 100) -> dict[str, int]:
    """Report pending documents in chain order. Simulator adapter now; the sandbox/production
    adapter (owner's CSID) replaces the validate() call (PRD 14.3)."""
    rows = (
        await db.execute(
            text(
                "select d.*, dev.id as dev from zatca_documents d join zatca_devices dev on "
                "dev.id = d.device_id "
                "where d.status = 'pending' order by d.device_id, d.icv limit :n"
            ),
            {"n": limit},
        )
    ).all()
    accepted = rejected = 0
    for row in rows:
        problems = validate(row.xml, expected_pih=row.pih, expected_icv=row.icv)
        status = "accepted" if not problems else "rejected"
        message = " ".join(ERRORS_AR.get(p, "خطأ في بيانات الفاتورة.") for p in problems) or None
        await db.execute(
            text(
                "update zatca_documents set status=:s, attempts=attempts+1, last_error=:e, "
                "reported_at=now() where invoice_id=:i"
            ),
            {"s": status, "e": message, "i": row.invoice_id},
        )
        accepted += status == "accepted"
        rejected += status == "rejected"
    return {"accepted": accepted, "rejected": rejected}


async def health(db: AsyncSession) -> dict[str, Any]:
    row = (
        await db.execute(
            text(
                "select count(*) filter (where status='pending') as pending, "
                "count(*) filter (where status='rejected') as rejected, "
                "count(*) filter (where status='not_registered') as not_registered, "
                "min(created_at) filter (where status='pending') as oldest from zatca_documents"
            )
        )
    ).one()
    oldest: datetime | None = row.oldest
    age = (datetime.now(UTC) - oldest) if oldest else None
    registered = (
        await db.execute(
            text(
                "select vat_number is not null from tenants "
                "where id = nullif(current_setting('app.tenant_id', true), '')::uuid"
            )
        )
    ).scalar()
    state = "ok"
    # Not registered = the business has no VAT number now (even before its first invoice).
    if not registered:
        state = "not_registered"
    if row.pending and age and age >= WARN_AFTER:
        state = "late"
    if row.rejected:
        state = "rejected"
    return {
        "state": state,
        "pending": int(row.pending),
        "rejected": int(row.rejected),
        "not_registered": int(row.not_registered),
        "oldest_pending_hours": round(age.total_seconds() / 3600, 1) if age else None,
    }
