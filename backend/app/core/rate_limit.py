"""Fixed-window rate limiter backed by Redis.

Each (scope, key) pair gets a counter that expires after the window. Simple
to reason about in a viva: INCR the counter, set the TTL on first hit, and
reject when the count passes the limit. Works across many API workers
because the counter lives in Redis, not in process memory.
"""

from fastapi import Request

from app.core.errors import RateLimitError
from app.core.redis import get_redis


def client_ip(request: Request) -> str:
    # Behind Nginx we trust the first X-Forwarded-For hop.
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


async def hit(scope: str, key: str, limit: int, window_seconds: int) -> None:
    redis = get_redis()
    rkey = f"rl:{scope}:{key}"
    count = await redis.incr(rkey)
    if count == 1:
        await redis.expire(rkey, window_seconds)
    if count > limit:
        ttl = await redis.ttl(rkey)
        raise RateLimitError(
            "Too many attempts. Please wait and try again.",
            retry_after=max(int(ttl), 1),
        )
