"""M11.7 (PRD 13.5 «التحويلات بين الفروع: طلب ← إرسال ← استلام»). Sending takes the goods out
of the source branch; receiving adds what actually arrived to the destination, and any shortage
stays visible on the transfer."""

from __future__ import annotations

from httpx import AsyncClient

from tests.api_helpers import FakeSms, Session, signup_tenant
from tests.test_ai_api import _staff_auth
from tests.test_pos_api import catalog, product

TRANSFERS = "/api/v1/transfers"


async def _branches(client: AsyncClient, s: Session) -> tuple[str, str]:
    main = (await client.get("/api/v1/branches", headers=s.auth)).json()["items"][0]["id"]
    res = await client.post("/api/v1/branches", json={"name": "فرع الشمال"}, headers=s.auth)
    assert res.status_code == 201, res.text
    return str(main), str(res.json()["id"])


async def _qty(client: AsyncClient, s: Session, branch: str, name: str) -> int:
    rows = (await client.get(f"/api/v1/stock?branch_id={branch}", headers=s.auth)).json()["items"]
    return int(next(r for r in rows if r["name"] == name)["qty_milli"])


async def test_request_send_and_receive_with_a_shortage(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة الفرعين", business_type="grocery")
    main, north = await _branches(client, s)
    milk = product(await catalog(client, s), "حليب لتر")["id"]
    await client.post(
        "/api/v1/stock/moves",
        json={"product_id": milk, "kind": "receive", "qty_milli": 10000, "branch_id": main},
        headers=s.auth,
    )
    same = await client.post(
        TRANSFERS,
        json={
            "from_branch_id": main,
            "to_branch_id": main,
            "lines": [{"product_id": milk, "qty_milli": 1000}],
        },
        headers=s.auth,
    )
    assert (same.status_code, same.json()["message"]) == (422, "اختر فرعين مختلفين.")

    made = await client.post(
        TRANSFERS,
        json={
            "from_branch_id": main,
            "to_branch_id": north,
            "lines": [{"product_id": milk, "qty_milli": 4000}],
        },
        headers=s.auth,
    )
    assert made.status_code == 201, made.text
    transfer = made.json()
    assert (transfer["number"], transfer["status"], transfer["to_branch"]) == (
        1,
        "requested",
        "فرع الشمال",
    )
    early = await client.post(f"{TRANSFERS}/{transfer['id']}/receive", json={}, headers=s.auth)
    assert (early.status_code, early.json()["message"]) == (422, "أرسل التحويل أولًا.")

    sent = await client.post(f"{TRANSFERS}/{transfer['id']}/send", headers=s.auth)
    assert sent.status_code == 200, sent.text
    assert sent.json()["status"] == "sent"
    assert (await _qty(client, s, main, "حليب لتر"), await _qty(client, s, north, "حليب لتر")) == (
        6000,
        0,
    )

    got = await client.post(
        f"{TRANSFERS}/{transfer['id']}/receive",
        json={"lines": [{"product_id": milk, "qty_milli": 3000}]},
        headers=s.auth,
    )
    assert got.status_code == 200, got.text
    line = got.json()["lines"][0]
    assert (got.json()["status"], line["received_milli"], line["shortage_milli"]) == (
        "received",
        3000,
        1000,
    )
    assert await _qty(client, s, north, "حليب لتر") == 3000
    again = await client.post(f"{TRANSFERS}/{transfer['id']}/send", headers=s.auth)
    assert again.status_code == 409
    listed = (await client.get(TRANSFERS, headers=s.auth)).json()["items"]
    assert [(t["number"], t["status"]) for t in listed] == [(1, "received")]


async def test_transfer_rights_and_other_shops(client: AsyncClient, sms: FakeSms) -> None:
    a = await signup_tenant(client, name="بقالة أ", business_type="grocery")
    b = await signup_tenant(client, name="بقالة ب", business_type="grocery")
    main, north = await _branches(client, a)
    milk = product(await catalog(client, a), "حليب لتر")["id"]
    body = {
        "from_branch_id": main,
        "to_branch_id": north,
        "lines": [{"product_id": milk, "qty_milli": 1000}],
    }
    transfer = (await client.post(TRANSFERS, json=body, headers=a.auth)).json()
    assert (await client.post(TRANSFERS, json=body, headers=b.auth)).status_code == 404
    assert (
        await client.post(f"{TRANSFERS}/{transfer['id']}/send", headers=b.auth)
    ).status_code == 404
    assert (await client.get(TRANSFERS, headers=b.auth)).json()["items"] == []
    cashier = await _staff_auth(client, sms, a, "cashier")
    assert (
        await client.post(f"{TRANSFERS}/{transfer['id']}/send", headers=cashier)
    ).status_code == 403
