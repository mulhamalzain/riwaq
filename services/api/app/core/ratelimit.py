"""Fixed-window rate limiting (PRD 7.5, 16). Redis in production, memory in tests."""

from __future__ import annotations

import time
from typing import Protocol

from redis.asyncio import Redis

from app.core.errors import AppError


class RateLimiter(Protocol):
    async def hit(self, key: str, limit: int, window_s: int) -> bool:
        """Count one attempt; True if still within the limit."""
        ...


class MemoryRateLimiter:
    def __init__(self) -> None:
        self._buckets: dict[str, tuple[int, float]] = {}

    async def hit(self, key: str, limit: int, window_s: int) -> bool:
        now = time.monotonic()
        count, reset = self._buckets.get(key, (0, now + window_s))
        if now >= reset:
            count, reset = 0, now + window_s
        count += 1
        self._buckets[key] = (count, reset)
        return count <= limit


class RedisRateLimiter:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def hit(self, key: str, limit: int, window_s: int) -> bool:
        full = f"rl:{key}"
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.incr(full)
            pipe.expire(full, window_s, nx=True)
            count, _ = await pipe.execute()
        return int(count) <= limit


async def enforce(limiter: RateLimiter, key: str, limit: int, window_s: int) -> None:
    if not await limiter.hit(key, limit, window_s):
        minutes = max(1, round(window_s / 60))
        raise AppError("TOO_MANY_REQUESTS", status_code=429, minutes=minutes)
