from datetime import datetime, timedelta, timezone
from app.core.redis_client import get_redis_client

CLOCK_OFFSET_KEY = "r13:sim:clock_offset_hours"
ALGIERS_TZ = timezone(timedelta(hours=1))


def to_algiers(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(ALGIERS_TZ)


async def get_clock_offset_hours() -> int:
    try:
        raw = await get_redis_client().get(CLOCK_OFFSET_KEY)
        if raw is None:
            return 0
        return int(raw)
    except Exception:
        return 0


async def set_clock_offset_hours(hours: int) -> int:
    try:
        await get_redis_client().set(CLOCK_OFFSET_KEY, str(hours))
    except Exception:
        pass
    return hours


async def increment_clock_offset_hours(hours: int) -> int:
    if hours == 0:
        return await set_clock_offset_hours(0)
    try:
        new_val = await get_redis_client().incrby(CLOCK_OFFSET_KEY, hours)
        return int(new_val)
    except Exception:
        return hours


async def get_effective_now() -> datetime:
    offset_hours = await get_clock_offset_hours()
    return datetime.now(timezone.utc) + timedelta(hours=offset_hours)
