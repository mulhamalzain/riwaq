"""The production limiter against a real Redis 7 (the memory one is only for tests)."""

from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from redis.asyncio import Redis
from testcontainers.redis import RedisContainer

from app.core.ratelimit import RedisRateLimiter

pytestmark = pytest.mark.asyncio(loop_scope="session")


@pytest_asyncio.fixture(loop_scope="session", scope="module")
async def redis() -> AsyncIterator[Redis]:
    with RedisContainer("redis:7-alpine") as container:
        client = Redis(
            host=container.get_container_host_ip(), port=int(container.get_exposed_port(6379))
        )
        yield client
        await client.aclose()


async def test_redis_limiter_blocks_after_limit_and_sets_expiry(redis: Redis) -> None:
    limiter = RedisRateLimiter(redis)
    results = [await limiter.hit("login:a@example.com", limit=3, window_s=60) for _ in range(5)]
    assert results == [True, True, True, False, False]
    ttl = await redis.ttl("rl:login:a@example.com")
    assert 0 < ttl <= 60


async def test_redis_limiter_keys_are_independent(redis: Redis) -> None:
    limiter = RedisRateLimiter(redis)
    assert await limiter.hit("otp:0500000001", limit=1, window_s=60)
    assert await limiter.hit("otp:0500000002", limit=1, window_s=60)
    assert not await limiter.hit("otp:0500000001", limit=1, window_s=60)
