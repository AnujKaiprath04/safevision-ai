"""Redis client (cache, rate limits, token store; pub/sub from Phase 3)."""

from redis.asyncio import Redis

from app.core.config import get_settings

_redis: Redis | None = None
_redis_bytes: Redis | None = None


def get_redis() -> Redis:
    global _redis
    if _redis is None:
        _redis = Redis.from_url(get_settings().redis_url, decode_responses=True)
    return _redis


def get_redis_bytes() -> Redis:
    """Client that returns raw bytes (for JPEG frames)."""
    global _redis_bytes
    if _redis_bytes is None:
        _redis_bytes = Redis.from_url(get_settings().redis_url, decode_responses=False)
    return _redis_bytes


def set_redis(client: Redis | None, bytes_client: Redis | None = None) -> None:
    """Swap the clients (used by tests to inject fakeredis)."""
    global _redis, _redis_bytes
    _redis = client
    _redis_bytes = bytes_client


async def close_redis() -> None:
    global _redis, _redis_bytes
    for client in (_redis, _redis_bytes):
        if client is not None:
            await client.aclose()
    _redis = _redis_bytes = None
