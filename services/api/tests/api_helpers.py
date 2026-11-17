"""Helpers for API tests: fake SMS that captures codes, phone generator, login/signup."""

from __future__ import annotations

import itertools
import re
from dataclasses import dataclass, field

from httpx import AsyncClient

CSRF = {"X-Riwaq-CSRF": "1"}
_counter = itertools.count(10_000_000)


def new_phone() -> str:
    return f"05{next(_counter):08d}"


@dataclass
class FakeSms:
    sent: list[tuple[str, str]] = field(default_factory=list)

    async def send(self, phone: str, message: str) -> None:
        self.sent.append((phone, message))

    def last_code(self, phone: str) -> str:
        for to, message in reversed(self.sent):
            if to == phone:
                match = re.search(r"\d{6}", message)
                assert match, message
                return match.group(0)
        raise AssertionError(f"no SMS sent to {phone}")


@dataclass
class Session:
    access_token: str
    refresh_cookie: str
    user_id: str
    tenant_id: str | None = None

    @property
    def auth(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.access_token}"}


async def login_with_otp(client: AsyncClient, sms: FakeSms, phone: str) -> Session:
    res = await client.post("/api/v1/auth/otp/request", json={"phone": phone})
    assert res.status_code == 204, res.text
    res = await client.post(
        "/api/v1/auth/otp/verify", json={"phone": phone, "code": sms.last_code(phone)}
    )
    assert res.status_code == 200, res.text
    body = res.json()
    return Session(body["access_token"], res.cookies["riwaq_refresh"], body["user"]["id"])


async def signup_tenant(
    client: AsyncClient, name: str, business_type: str = "cafe", phone: str | None = None
) -> Session:
    sms: FakeSms = client._riwaq_sms  # type: ignore[attr-defined]
    session = await login_with_otp(client, sms, phone or new_phone())
    res = await client.post(
        "/api/v1/tenants", json={"name": name, "business_type": business_type}, headers=session.auth
    )
    assert res.status_code == 201, res.text
    body = res.json()
    return Session(
        body["access_token"], session.refresh_cookie, session.user_id, body["tenant"]["id"]
    )
