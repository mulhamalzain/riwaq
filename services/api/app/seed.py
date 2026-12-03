"""Demo shops for trying the product locally (M9.8c, PRD 11.1): one ready shop per business type,
built through the public API exactly as an owner would (sign-in code, new shop, open the drawer,
one sale). Running it again creates nothing twice. It refuses any server but this machine.

    python scripts/tasks.py seed                 # every business type, on http://localhost:8080
    python -m app.seed --only barber,cafe        # some types
"""

from __future__ import annotations

import argparse
import asyncio
import re
import sys
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx

from app.config_engine.templates import business_types

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
API = "/api/v1"
ReadOtp = Callable[[str], Awaitable[str]]


@dataclass(frozen=True)
class Seeded:
    status: str  # "created" or "exists"
    access_token: str


def demo_phone(index: int) -> str:
    """Stable Saudi mobile numbers for the demo owners: 0559000000, 0559000001, ..."""
    return f"0559{index:06d}"


def ensure_local(base_url: str) -> None:
    host = urlparse(base_url).hostname or ""
    if host not in LOCAL_HOSTS:
        sys.exit(f"seed runs on this machine only, not on {host or base_url}")


def _ok(res: httpx.Response) -> dict[str, Any]:
    if res.status_code >= 400:
        raise RuntimeError(f"{res.request.method} {res.request.url.path} -> {res.status_code}")
    return dict(res.json()) if res.content else {}


async def seed_shop(
    client: httpx.AsyncClient, read_otp: ReadOtp, business_type: str, type_name: str, phone: str
) -> Seeded:
    _ok(await client.post(f"{API}/auth/otp/request", json={"phone": phone}))
    code = await read_otp(phone)
    signed = _ok(await client.post(f"{API}/auth/otp/verify", json={"phone": phone, "code": code}))
    token = str(signed["access_token"])
    if signed.get("memberships"):
        return Seeded("exists", token)

    body: dict[str, object] = {"name": f"محل تجريبي: {type_name}", "business_type": business_type}
    if business_type == "other":
        body["needs"] = ["pos", "inventory"]
    shop = _ok(
        await client.post(f"{API}/tenants", json=body, headers={"Authorization": f"Bearer {token}"})
    )
    owner = {"Authorization": f"Bearer {shop['access_token']}"}
    _ok(await client.post(f"{API}/shifts/open", json={"opening_float": 20000}, headers=owner))
    catalog = _ok(await client.get(f"{API}/catalog", headers=owner))
    products = [p for p in catalog["products"] if p.get("kind") != "weighed"]
    if products:  # one sale so the home screen and reports have something to show
        first = products[0]
        _ok(
            await client.post(
                f"{API}/sales",
                json={
                    "idempotency_key": f"seed-{phone}",
                    "items": [{"product_id": first["id"], "qty_milli": 1000}],
                    "payments": [
                        {"method": "cash", "amount": first["price"], "tendered": first["price"]}
                    ],
                },
                headers=owner,
            )
        )
    return Seeded("created", str(shop["access_token"]))


async def _run(base_url: str, only: set[str] | None) -> None:
    ensure_local(base_url)
    types = list(business_types().items())
    async with httpx.AsyncClient(base_url=base_url, timeout=60) as client:

        async def read_otp(phone: str) -> str:
            for _ in range(20):
                res = await client.get(f"{API}/dev/sms/{phone}")
                match = (
                    re.search(r"\d{6}", res.json().get("message", "")) if res.is_success else None
                )
                if match:
                    return match.group(0)
                await asyncio.sleep(0.5)
            raise RuntimeError("no sign-in code in the development inbox (is ENV=dev?)")

        for index, (key, name) in enumerate(types):
            if only and key not in only:
                continue
            phone = demo_phone(index)
            done = await seed_shop(client, read_otp, key, name, phone)
            state = "جاهز" if done.status == "created" else "موجود من قبل"
            print(f"{state}: محل تجريبي: {name} — رقم الجوال {phone}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="demo shop per business type (local only)")
    parser.add_argument("--url", default="http://localhost:8080")
    parser.add_argument("--only", default="", help="comma-separated business type keys")
    args = parser.parse_args()
    # Windows consoles default to an old code page that cannot print Arabic.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    only = {k.strip() for k in args.only.split(",") if k.strip()} or None
    asyncio.run(_run(args.url, only))


if __name__ == "__main__":
    main()
