"""SMS adapter (PRD 3.5): the real Saudi provider arrives with notifications (M12).
In development the code is written to the server log, never returned to the client."""

from __future__ import annotations

import logging
from typing import Protocol

from redis.asyncio import Redis

log = logging.getLogger("riwaq.sms")


class SmsSender(Protocol):
    async def send(self, phone: str, message: str) -> None: ...


class LogSms:
    async def send(self, phone: str, message: str) -> None:
        log.warning("DEV SMS to %s: %s", phone, message)


class DevInboxSms:
    """Development only: log the message and keep the latest one per phone in Redis for
    five minutes so local end-to-end tests can read it (GET /api/v1/dev/sms/{phone})."""

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def send(self, phone: str, message: str) -> None:
        log.warning("DEV SMS to %s: %s", phone, message)
        await self._redis.set(f"dev:sms:{phone}", message, ex=300)


class DisabledSms:
    """Production without a provider configured: refuse loudly rather than pretend."""

    async def send(self, phone: str, message: str) -> None:
        raise RuntimeError("SMS provider is not configured (set SMS_PROVIDER_KEY)")
