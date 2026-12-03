"""M10.7 (PRD 13.8 «مخطط طاولات بصري»): every table has a place on its section's grid, a shape and
a number of seats; the owner moves and edits them. Two tables never share a place. A busy table
shows how long its guests have been seated."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient

from tests.api_helpers import Session, signup_tenant
from tests.test_pos_api import catalog, open_shift, product

TABLES = "/api/v1/tables"


async def _tables(client: AsyncClient, s: Session) -> list[dict[str, Any]]:
    return list((await client.get(TABLES, headers=s.auth)).json()["items"])


async def test_tables_start_in_a_row_and_can_be_moved(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مطعم المخطط", business_type="restaurant")
    tables = await _tables(client, s)
    assert [(t["x"], t["y"], t["shape"]) for t in tables[:3]] == [
        (0, 0, "square"),
        (1, 0, "square"),
        (2, 0, "square"),
    ]
    first = tables[0]["id"]
    moved = await client.patch(
        f"{TABLES}/{first}", json={"x": 4, "y": 2, "shape": "round", "seats": 6}, headers=s.auth
    )
    assert moved.status_code == 200, moved.text
    again = next(t for t in await _tables(client, s) if t["id"] == first)
    assert (again["x"], again["y"], again["shape"], again["seats"]) == (4, 2, "round", 6)

    taken = await client.patch(f"{TABLES}/{tables[1]['id']}", json={"x": 4, "y": 2}, headers=s.auth)
    assert (taken.status_code, taken.json()["message"]) == (409, "في هذا المكان طاولة أخرى.")
    off = await client.patch(f"{TABLES}/{first}", json={"x": 40}, headers=s.auth)
    assert off.status_code == 422


async def test_a_busy_table_shows_how_long_guests_sit(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مطعم الجلوس", business_type="restaurant")
    await open_shift(client, s)
    table = (await _tables(client, s))[0]
    hummus = product(await catalog(client, s), "حمص")
    await client.post(
        "/api/v1/tickets",
        json={"table_id": table["id"], "items": [{"product_id": hummus["id"], "qty_milli": 1000}]},
        headers=s.auth,
    )
    busy = (await _tables(client, s))[0]
    assert busy["status"] == "busy" and busy["seated_minutes"] == 0
    assert (await _tables(client, s))[1]["seated_minutes"] is None


async def test_other_shops_cannot_move_tables(client: AsyncClient) -> None:
    a = await signup_tenant(client, name="مطعم أ", business_type="restaurant")
    b = await signup_tenant(client, name="مطعم ب", business_type="restaurant")
    table = (await _tables(client, a))[0]
    res = await client.patch(f"{TABLES}/{table['id']}", json={"x": 3}, headers=b.auth)
    assert res.status_code == 404
