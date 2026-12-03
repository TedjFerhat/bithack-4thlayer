import asyncio
import json
import uuid
from datetime import datetime
from typing import AsyncGenerator, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.redis_client import REDIS_URL
from app.core.security import (
    ELEVATED_MFA_ROLES,
    decode_jwt_token,
    get_current_user,
)
from app.db import get_db
from app.models import (
    PropertyUnit,
    Reservation,
    ReservationSource,
    ReservationStatus,
    ReservationUsageType,
    Room,
    RoomStatus,
    User,
)
from app.services.realtime import CALENDAR_EVENTS_CHANNEL

router = APIRouter(prefix="/api/v1/calendar", tags=["M3 · Calendrier Temps Réel & SSE"])

_bearer_optional = HTTPBearer(auto_error=False)

USAGE_COLOR_MAP: dict[ReservationUsageType, tuple[str, str]] = {
    ReservationUsageType.COURS_REGULIER: ("blue", "#38BDF8"),
    ReservationUsageType.EXAMEN: ("crimson", "#F87171"),
    ReservationUsageType.EVENEMENT: ("violet", "#A78BFA"),
    ReservationUsageType.REUNION: ("amber", "#FBBF24"),
    ReservationUsageType.USAGE_LIBRE: ("emerald", "#34D399"),
}


class CalendarEventOut(BaseModel):
    id: uuid.UUID
    room_id: uuid.UUID
    room_code: str
    room_name: str
    building_id: uuid.UUID
    start_time: datetime
    end_time: datetime
    motif: str
    usage_type: ReservationUsageType
    priority_rank: int
    status: ReservationStatus
    source: ReservationSource
    series_id: Optional[uuid.UUID]
    color_key: str
    accent_hex: str


class MaintenanceRoomOut(BaseModel):
    room_id: uuid.UUID
    room_code: str
    room_name: str


class CalendarResponse(BaseModel):
    window_start: datetime
    window_end: datetime
    events: list[CalendarEventOut]
    maintenance_rooms: list[MaintenanceRoomOut]


def _resolve_colors(
    usage_type: ReservationUsageType, res_status: ReservationStatus
) -> tuple[str, str]:
    if res_status in (
        ReservationStatus.EN_ARBITRAGE,
        ReservationStatus.DEMANDEE,
    ):
        return ("orange_striped", "#FB923C")
    return USAGE_COLOR_MAP.get(usage_type, ("blue", "#38BDF8"))


@router.get("", response_model=CalendarResponse)
async def get_calendar_events(
    start: datetime,
    end: datetime,
    room_id: Optional[uuid.UUID] = None,
    building_id: Optional[uuid.UUID] = None,
    unit_id: Optional[uuid.UUID] = None,
    usage_type: Optional[ReservationUsageType] = None,
    status_filters: Optional[list[ReservationStatus]] = Query(
        default=None, alias="status"
    ),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CalendarResponse:
    if end <= start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_WINDOW",
                "message": "end doit être postérieur à start.",
            },
        )
    if (end - start).total_seconds() > 62 * 86400:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "WINDOW_TOO_LARGE",
                "message": "La fenêtre calendrier ne peut dépasser 62 jours.",
            },
        )

    effective_statuses = status_filters or [
        ReservationStatus.CONFIRMEE,
        ReservationStatus.EN_ARBITRAGE,
        ReservationStatus.DEMANDEE,
    ]
    conditions = [
        Reservation.start_time < end,
        Reservation.end_time > start,
        Reservation.status.in_(effective_statuses),
    ]
    if room_id is not None:
        conditions.append(Reservation.room_id == room_id)
    if building_id is not None:
        conditions.append(Room.building_id == building_id)
    if unit_id is not None:
        child_buildings = select(PropertyUnit.id).where(
            PropertyUnit.parent_id == unit_id
        )
        conditions.append(
            or_(
                Room.unit_id == unit_id,
                Room.building_id == unit_id,
                Room.building_id.in_(child_buildings),
            )
        )
    if usage_type is not None:
        conditions.append(Reservation.usage_type == usage_type)

    rows = (
        await db.execute(
            select(Reservation, Room)
            .join(Room, Reservation.room_id == Room.id)
            .where(and_(*conditions))
            .order_by(Reservation.start_time.asc())
        )
    ).all()

    events: list[CalendarEventOut] = []
    for res, room in rows:
        color_key, accent_hex = _resolve_colors(res.usage_type, res.status)
        events.append(
            CalendarEventOut(
                id=res.id,
                room_id=res.room_id,
                room_code=room.code,
                room_name=room.name,
                building_id=room.building_id,
                start_time=res.start_time,
                end_time=res.end_time,
                motif=res.motif,
                usage_type=res.usage_type,
                priority_rank=res.priority_rank,
                status=res.status,
                source=res.source,
                series_id=res.series_id,
                color_key=color_key,
                accent_hex=accent_hex,
            )
        )

    maint_rows = (
        (
            await db.execute(
                select(Room).where(Room.status == RoomStatus.MAINTENANCE)
            )
        )
        .scalars()
        .all()
    )
    return CalendarResponse(
        window_start=start,
        window_end=end,
        events=events,
        maintenance_rooms=[
            MaintenanceRoomOut(
                room_id=r.id, room_code=r.code, room_name=r.name
            )
            for r in maint_rows
        ],
    )


async def _authenticate_sse_user(
    *,
    token_param: str | None,
    credentials: HTTPAuthorizationCredentials | None,
    db: AsyncSession,
) -> User:
    raw_token = (
        credentials.credentials
        if credentials is not None
        else token_param
    )
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "NOT_AUTHENTICATED",
                "message": "Token requis pour le flux SSE.",
            },
        )
    claims = decode_jwt_token(raw_token)
    if claims.get("token_use") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "INVALID_TOKEN_USE",
                "message": "Token d'accès requis.",
            },
        )
    subject = claims.get("sub")
    try:
        user_id = uuid.UUID(str(subject))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "Token invalide."},
        ) from exc
    user = (
        await db.execute(select(User).where(User.id == user_id))
    ).scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "USER_INACTIVE", "message": "Compte inactif."},
        )
    if user.role in ELEVATED_MFA_ROLES and (
        not user.totp_enabled or not bool(claims.get("mfa_verified"))
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "MFA_REQUIRED", "message": "MFA requis."},
        )
    return user


@router.get("/stream")
async def stream_calendar_events(
    request: Request,
    token: Optional[str] = Query(default=None),
    max_events: Optional[int] = Query(default=None, ge=1, le=50),
    credentials: HTTPAuthorizationCredentials | None = Depends(
        _bearer_optional
    ),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    await _authenticate_sse_user(
        token_param=token,
        credentials=credentials,
        db=db,
    )

    async def event_generator() -> AsyncGenerator[str, None]:
        redis_sub = Redis.from_url(REDIS_URL, decode_responses=True)
        pubsub = redis_sub.pubsub()
        await pubsub.subscribe(CALENDAR_EVENTS_CHANNEL)
        delivered = 0
        try:
            yield f'event: connected\ndata: {json.dumps({"channel": CALENDAR_EVENTS_CHANNEL})}\n\n'
            while True:
                if await request.is_disconnected():
                    break
                message = await pubsub.get_message(
                    ignore_subscribe_messages=True, timeout=15.0
                )
                if message is not None and message.get("type") == "message":
                    raw_data = str(message.get("data", "{}"))
                    try:
                        parsed = json.loads(raw_data)
                    except json.JSONDecodeError:
                        parsed = {"raw": raw_data}
                    event_id = parsed.get("id", str(uuid.uuid4()))
                    event_type = parsed.get("event_type", "calendar.update")
                    yield f"id: {event_id}\nevent: {event_type}\ndata: {raw_data}\n\n"
                    delivered += 1
                    if max_events is not None and delivered >= max_events:
                        break
                else:
                    yield ": keepalive\n\n"
                    await asyncio.sleep(0.05)
        finally:
            await pubsub.unsubscribe(CALENDAR_EVENTS_CHANNEL)
            await pubsub.aclose()
            await redis_sub.aclose()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
