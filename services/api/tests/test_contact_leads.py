"""M15.3: Public contact lead form (honeypot, rate-limit, platform table)."""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


@pytest.mark.asyncio
async def test_contact_lead_created_and_honeypot_dropped(
    client: AsyncClient,
    app_engine: AsyncEngine,
) -> None:
    res = await client.post(
        "/api/v1/public/contact",
        json={
            "name": "ملهم الزين",
            "phone": "0501234567",
            "business_name": "مقهى رِواق",
            "business_type": "cafe",
            "website": "",
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["ok"] is True
    assert "تم استلام" in body["message"]

    # Honeypot filled: returns 200 ok without inserting a row
    bot_res = await client.post(
        "/api/v1/public/contact",
        json={
            "name": "مرسل آلي",
            "phone": "0509998888",
            "business_name": "متجر وهمي",
            "business_type": "cafe",
            "website": "https://spam.example",
        },
    )
    assert bot_res.status_code == 200

    async with app_engine.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "select name, phone, business_name, business_type from contact_leads "
                    "where phone in ('0501234567', '0509998888') and business_name in ('مقهى رِواق', 'متجر وهمي')"
                )
            )
        ).all()
    assert len(rows) == 1
    assert rows[0].name == "ملهم الزين"
    assert rows[0].business_name == "مقهى رِواق"


@pytest.mark.asyncio
async def test_contact_lead_rate_limited(client: AsyncClient) -> None:
    payload = {
        "name": "سارة العتيبي",
        "phone": "0551112233",
        "business_name": "مخبز الصباح",
        "business_type": "bakery",
        "website": "",
    }
    for _ in range(5):
        r = await client.post("/api/v1/public/contact", json=payload)
        assert r.status_code == 201

    limited = await client.post("/api/v1/public/contact", json=payload)
    assert limited.status_code == 429
