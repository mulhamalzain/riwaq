"""Public marketing endpoints (M15.3): contact lead capture with honeypot and rate limiting."""

from __future__ import annotations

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
