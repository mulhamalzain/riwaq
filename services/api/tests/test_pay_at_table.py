"""M13.4 (PRD 13.7 «الدفع على الطاولة»): public table bill view, payment adapter abstraction,
full/items/equal split, tip validation, idempotency, double-pay guard, and RLS isolation."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.api_helpers import CSRF, signup_tenant


@pytest.mark.asyncio
async def test_pay_at_table_bill_split_tip_and_double_pay_guard(client: AsyncClient) -> None:
    owner = await signup_tenant(client, "مطعم الطاولة", "restaurant")
    headers = {**owner.auth, **CSRF}
    await client.put(
        "/api/v1/storefront/settings",
        headers=headers,
        json={
            "slug": "table-rest",
            "enabled": True,
            "opens": None,
            "closes": None,
            "cutoff_minutes": 0,
            "eastern_digits": False,
            "welcome_note": "",
        },
    )

    # Open shift and create two products + open a ticket on table 1.
    assert (
        await client.post("/api/v1/shifts/open", headers=headers, json={"opening_float": 0})
    ).status_code == 201
    p1 = (
        await client.post(
            "/api/v1/products",
            headers=headers,
            json={"name": "برجر لحم", "price": 4000, "available": True},
        )
    ).json()["id"]
    p2 = (
        await client.post(
            "/api/v1/products",
            headers=headers,
            json={"name": "عصير برتقال", "price": 2000, "available": True},
        )
    ).json()["id"]

    tables = (await client.get("/api/v1/tables", headers=headers)).json()["items"]
    table_id = tables[0]["id"]
    ticket = (
        await client.post(
            "/api/v1/tickets",
            headers=headers,
            json={
                "table_id": table_id,
                "items": [
                    {"product_id": p1, "qty_milli": 1000},
                    {"product_id": p2, "qty_milli": 1000},
                ],
            },
        )
    ).json()
    item_burger_id = ticket["items"][0]["id"]
    item_juice_id = ticket["items"][1]["id"]

    # Public bill read (no login, sanitized — no internal staff IDs).
    bill_res = await client.get(f"/api/v1/public/s/table-rest/tables/{table_id}/bill")
    assert bill_res.status_code == 200, bill_res.text
    bill = bill_res.json()
    assert bill["has_open_bill"] is True
    assert bill["table_name"] == tables[0]["name"]
    assert bill["total"] == 6000
    assert bill["due"] == 6000
    assert "created_by" not in bill

    # Simulated payment decline returns 402 with «لم يكتمل الدفع. حاول مرة أخرى.».
    declined = await client.post(
        f"/api/v1/public/s/table-rest/tables/{table_id}/pay",
        json={
            "mode": "all",
            "tip_halalas": 0,
            "idempotency_key": "pat-decline-1",
            "payment_token": "decline",
        },
    )
    assert declined.status_code == 402
    assert declined.json()["message"] == "لم يكتمل الدفع. حاول مرة أخرى."

    # Pay by item (juice = 2000 + tip 500 = 2500).
    pay_item = await client.post(
        f"/api/v1/public/s/table-rest/tables/{table_id}/pay",
        json={
            "mode": "items",
            "item_ids": [item_juice_id],
            "tip_halalas": 500,
            "idempotency_key": "pat-item-1",
        },
    )
    assert pay_item.status_code == 201, pay_item.text
    r1 = pay_item.json()
    assert r1["amount_halalas"] == 2000
    assert r1["tip_halalas"] == 500
    assert r1["total_paid_halalas"] == 2500
    assert r1["remaining_due"] == 4000
    assert r1["ticket_closed"] is False

    # Idempotent retry returns same receipt without double charging.
    retry_item = await client.post(
        f"/api/v1/public/s/table-rest/tables/{table_id}/pay",
        json={
            "mode": "items",
            "item_ids": [item_juice_id],
            "tip_halalas": 500,
            "idempotency_key": "pat-item-1",
        },
    )
    assert retry_item.status_code == 201
    assert retry_item.json()["receipt_number"] == r1["receipt_number"]

    # Paying an already-paid item with a new key is rejected with 409.
    dup_item = await client.post(
        f"/api/v1/public/s/table-rest/tables/{table_id}/pay",
        json={
            "mode": "items",
            "item_ids": [item_juice_id],
            "tip_halalas": 0,
            "idempotency_key": "pat-item-dup",
        },
    )
    assert dup_item.status_code == 409

    # Remaining bill (burger = 4000) paid via equal split (2 people -> 2000 each).
    eq1 = await client.post(
        f"/api/v1/public/s/table-rest/tables/{table_id}/pay",
        json={
            "mode": "equal",
            "people": 2,
            "tip_halalas": 0,
            "idempotency_key": "pat-eq-1",
        },
    )
    assert eq1.status_code == 201, eq1.text
    assert eq1.json()["amount_halalas"] == 2000
    assert eq1.json()["remaining_due"] == 2000
    assert eq1.json()["ticket_closed"] is False

    # Final share closes the ticket and frees the table.
    eq2 = await client.post(
        f"/api/v1/public/s/table-rest/tables/{table_id}/pay",
        json={
            "mode": "all",
            "tip_halalas": 200,
            "idempotency_key": "pat-eq-2",
        },
    )
    assert eq2.status_code == 201, eq2.text
    assert eq2.json()["amount_halalas"] == 2000
    assert eq2.json()["remaining_due"] == 0
    assert eq2.json()["ticket_closed"] is True

    # Paying again after ticket is closed returns 409.
    after_close = await client.post(
        f"/api/v1/public/s/table-rest/tables/{table_id}/pay",
        json={
            "mode": "items",
            "item_ids": [item_burger_id],
            "tip_halalas": 0,
            "idempotency_key": "pat-after",
        },
    )
    assert after_close.status_code == 409

    # Cross-tenant isolation: another shop's table_id returns 404 «غير موجود.».
    other = await signup_tenant(client, "مطعم آخر", "restaurant")
    other_tables = (await client.get("/api/v1/tables", headers={**other.auth, **CSRF})).json()[
        "items"
    ]
    foreign = await client.get(f"/api/v1/public/s/table-rest/tables/{other_tables[0]['id']}/bill")
    assert foreign.status_code == 404
    assert foreign.json()["message"] == "غير موجود."
