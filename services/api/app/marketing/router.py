"""Public marketing endpoints (M15.3, M15.5): contact lead capture and live platform status."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.core.deps import limiter_of, public
from app.core.ids import uuid7
from app.core.messages import message
from app.core.ratelimit import enforce

router = APIRouter(prefix="/api/v1/public", tags=["marketing"])


class ContactLeadIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str = Field(min_length=7, max_length=32)
    business_name: str = Field(min_length=1, max_length=160)
    business_type: str = Field(min_length=1, max_length=80)
    website: str = Field(default="", max_length=200)


@router.post(
    "/contact",
    status_code=201,
    dependencies=[Depends(public())],
)
async def submit_contact_lead(payload: ContactLeadIn, request: Request) -> JSONResponse:
    """Store a public contact inquiry; silently drop honeypot submissions."""
    client_ip = request.client.host if request.client else "unknown"
    await enforce(limiter_of(request), f"contact:{client_ip}", limit=5, window_s=900)

    if payload.website.strip():
        return JSONResponse(
            status_code=200,
            content={"ok": True, "message": message("CONTACT_RECEIVED")},
        )

    async with request.app.state.sessionmaker() as session:
        async with session.begin():
            await session.execute(
                text(
                    """
                    insert into contact_leads (id, name, phone, business_name, business_type)
                    values (:id, :name, :phone, :business_name, :business_type)
                    """
                ),
                {
                    "id": str(uuid7()),
                    "name": payload.name.strip(),
                    "phone": payload.phone.strip(),
                    "business_name": payload.business_name.strip(),
                    "business_type": payload.business_type.strip(),
                },
            )

    return JSONResponse(
        status_code=201,
        content={"ok": True, "message": message("CONTACT_RECEIVED")},
    )


@router.get("/status", dependencies=[Depends(public())])
async def public_platform_status(request: Request) -> dict[str, object]:
    """Return live health status for core platform components (no fake metrics)."""
    db_status = "operational"
    try:
        async with request.app.state.sessionmaker() as session:
            await session.execute(text("select 1"))
    except Exception:
        db_status = "degraded"

    redis_status = "operational"
    redis = getattr(request.app.state, "redis", None)
    if redis is not None:
        try:
            await redis.ping()
        except Exception:
            redis_status = "degraded"

    storage_status = (
        "operational" if getattr(request.app.state, "storage", None) is not None else "degraded"
    )

    components = [
        {"key": "api", "label": "واجهة النظام", "status": "operational"},
        {"key": "database", "label": "قاعدة البيانات", "status": db_status},
        {"key": "redis", "label": "الذاكرة المؤقتة", "status": redis_status},
        {"key": "storage", "label": "تخزين الملفات", "status": storage_status},
    ]
    overall = "operational" if all(c["status"] == "operational" for c in components) else "degraded"
    checked_at = datetime.now(ZoneInfo("Asia/Riyadh")).isoformat()
    return {
        "overall": overall,
        "checked_at": checked_at,
        "components": components,
    }


@router.get("/plans", dependencies=[Depends(public())])
async def public_plans(request: Request) -> dict[str, object]:
    """Return active platform plans for /pricing (no code deploy needed to adjust)."""
    async with request.app.state.sessionmaker() as session:
        rows = (
            await session.execute(
                text(
                    """
                    select key, name, monthly_halalas, annual_halalas, extra_branch_halalas,
                           ai_edits_per_day, ai_questions_per_day, max_products
                    from plans
                    where active = true
                    order by monthly_halalas asc
                    """
                )
            )
        ).all()
    return {
        "items": [
            {
                "key": r.key,
                "name": r.name,
                "monthly_halalas": int(r.monthly_halalas),
                "annual_halalas": int(r.annual_halalas),
                "extra_branch_halalas": int(r.extra_branch_halalas),
                "ai_edits_per_day": int(r.ai_edits_per_day),
                "ai_questions_per_day": int(r.ai_questions_per_day),
                "max_products": int(r.max_products) if r.max_products is not None else None,
            }
            for r in rows
        ]
    }
