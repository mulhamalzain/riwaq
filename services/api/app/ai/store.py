"""Short-lived assistant state (proposals, undo tokens): Redis in production, memory when no
Redis is configured (tests). Values are JSON strings; keys always include the tenant id."""

from __future__ import annotations

import time
from typing import Protocol

from redis.asyncio import Redis


class AiStore(Protocol):
    async def put(self, key: str, value: str, ttl_seconds: int) -> None: ...

    async def pop(self, key: str) -> str | None:
        """Return and delete in one step (a proposal or token is used once)."""
        ...


class MemoryAiStore:
    def __init__(self) -> None:
        self._data: dict[str, tuple[float, str]] = {}

    async def put(self, key: str, value: str, ttl_seconds: int) -> None:
        self._data[key] = (time.monotonic() + ttl_seconds, value)

    async def pop(self, key: str) -> str | None:
        item = self._data.pop(key, None)
        if item is None or item[0] < time.monotonic():
            return None
        return item[1]


class RedisAiStore:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def put(self, key: str, value: str, ttl_seconds: int) -> None:
        await self._redis.set(key, value, ex=ttl_seconds)

    async def pop(self, key: str) -> str | None:
        value = await self._redis.getdel(key)
        if value is None:
            return None
        return value.decode() if isinstance(value, bytes) else str(value)
