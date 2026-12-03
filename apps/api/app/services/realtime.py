import hashlib
import json
import os
import uuid
from datetime import datetime, timezone
from typing import Any
from app.core.redis_client import get_redis_client

CALENDAR_EVENTS_CHANNEL = "r13:calendar:events"
ROOMS_CACHE_VERSION_KEY = "r13:cache:rooms_ver"
ROOM_SEARCH_CACHE_TTL_SECONDS = int(
    os.getenv("ROOM_SEARCH_CACHE_TTL_SECONDS", "30")
)


async def get_rooms_cache_version() -> str:
    redis_client = get_redis_client()
    try:
        ver = await redis_client.get(ROOMS_CACHE_VERSION_KEY)
        if ver is None:
            await redis_client.set(ROOMS_CACHE_VERSION_KEY, "1", nx=True)
            return "1"
        return str(ver)
    except Exception:
        return "1"


async def bump_rooms_cache_version() -> None:
    redis_client = get_redis_client()
    try:
        await redis_client.incr(ROOMS_CACHE_VERSION_KEY)
    except Exception:
        return None


def _build_rooms_cache_key(version: str, params: dict[str, Any]) -> str:
    canonical = json.dumps(params, sort_keys=True, default=str)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return f"r13:rooms:v{version}:{digest}"


async def get_cached_rooms_search(
    params: dict[str, Any],
) -> dict[str, Any] | None:
    redis_client = get_redis_client()
    try:
        version = await get_rooms_cache_version()
        key = _build_rooms_cache_key(version, params)
        raw = await redis_client.get(key)
        if raw is None:
            return None
        return json.loads(raw)
    except Exception:
        return None


async def set_cached_rooms_search(
    params: dict[str, Any], payload: dict[str, Any]
) -> None:
    redis_client = get_redis_client()
    try:
        version = await get_rooms_cache_version()
        key = _build_rooms_cache_key(version, params)
        await redis_client.set(
            key,
            json.dumps(payload, default=str),
            ex=ROOM_SEARCH_CACHE_TTL_SECONDS,
        )
    except Exception:
        return None


async def publish_calendar_event(
    *,
    event_type: str,
    entity_id: uuid.UUID,
    room_id: uuid.UUID | None = None,
    payload: dict[str, Any] | None = None,
) -> int:
    redis_client = get_redis_client()
    envelope = {
        "id": str(uuid.uuid4()),
        "event_type": event_type,
        "entity_id": str(entity_id),
        "room_id": str(room_id) if room_id is not None else None,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "payload": payload or {},
    }
    try:
        return int(
            await redis_client.publish(
                CALENDAR_EVENTS_CHANNEL, json.dumps(envelope, default=str)
            )
        )
    except Exception:
        return 0
