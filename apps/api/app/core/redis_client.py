import os
from redis.asyncio import Redis

REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6379")

_redis_client: Redis | None = None


def get_redis_client() -> Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = Redis.from_url(REDIS_URL, decode_responses=True)
    return _redis_client
