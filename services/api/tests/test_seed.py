"""M9.8c (PRD 11.1, skill 16.6b): `python scripts/tasks.py seed` builds one ready demo shop per
business type through the public API, so the owner always has something to try. Running it again
creates nothing twice, and it refuses any server that is not this machine."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from app.seed import demo_phone, ensure_local, seed_shop
from tests.api_helpers import FakeSms


async def test_seed_builds_a_ready_shop_once(client: AsyncClient) -> None:
    sms: FakeSms = client._riwaq_sms  # type: ignore[attr-defined]

    async def read_otp(phone: str) -> str:
        return sms.last_code(phone)

    phone = demo_phone(7)
    first = await seed_shop(client, read_otp, "barber", "حلاق رجالي", phone)
    assert first.status == "created"
    owner = {"Authorization": f"Bearer {first.access_token}"}
    me = (await client.get("/api/v1/me", headers=owner)).json()
    assert me["tenant"]["name"] == "محل تجريبي: حلاق رجالي"
    catalog = (await client.get("/api/v1/catalog", headers=owner)).json()
    assert len(catalog["products"]) >= 10
    report = (await client.get("/api/v1/reports/home", headers=owner)).json()
    sales = next(m for m in report["metrics"] if m["key"] == "sales_today")
    assert sales["orders_count"] == 1  # one sale, so the home screen is not empty

    again = await seed_shop(client, read_otp, "barber", "حلاق رجالي", phone)
    assert again.status == "exists"


def test_demo_phones_are_stable_saudi_numbers() -> None:
    assert demo_phone(0) == "0559000000" and demo_phone(48) == "0559000048"


@pytest.mark.parametrize("url", ["https://riwaq.sa", "http://10.0.0.5:8080", "http://example.com"])
def test_seed_refuses_other_servers(url: str) -> None:
    with pytest.raises(SystemExit):
        ensure_local(url)


def test_seed_accepts_this_machine() -> None:
    ensure_local("http://localhost:8080")
    ensure_local("http://127.0.0.1:8000")
