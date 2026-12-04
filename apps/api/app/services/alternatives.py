import uuid
from datetime import datetime, timedelta, timezone
from typing import Any
from pydantic import BaseModel
from sqlalchemy import and_, case, exists, func, not_, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import (
    Reservation,
    ReservationStatus,
    Room,
    RoomSpaceType,
    RoomStatus,
)

ALGIERS_TZ = timezone(timedelta(hours=1))
EQUIPMENT_FLAG_KEYS = ("vp", "tbi", "clim", "pmr", "reseau")


def extract_boolean_equipment(raw_equipment: dict[str, Any] | None) -> dict[str, bool]:
    raw = raw_equipment or {}
    return {key: bool(raw.get(key, False)) for key in EQUIPMENT_FLAG_KEYS}


class AlternativeSlotOut(BaseModel):
    room_id: uuid.UUID
    room_code: str
    room_name: str
    building_id: uuid.UUID
    space_type: RoomSpaceType
    max_capacity: int
    equipment: dict[str, bool]
    proposed_start: datetime
    proposed_end: datetime
    same_time_slot: bool
    same_building: bool


def normalize_equipment_filter(
    required_equipment: dict[str, bool] | None,
) -> dict[str, bool]:
    if not required_equipment:
        return {}
    return {k: True for k, v in required_equipment.items() if bool(v)}


def room_has_equipment(
    room_equipment: dict[str, Any], required_eq: dict[str, bool]
) -> bool:
    for key, needed in required_eq.items():
        if needed and not bool(room_equipment.get(key)):
            return False
    return True


async def _has_overlap(
    db: AsyncSession,
    *,
    room_id: uuid.UUID,
    start_time: datetime,
    end_time: datetime,
) -> bool:
    overlap_stmt = select(Reservation.id).where(
        and_(
            Reservation.room_id == room_id,
            Reservation.status == ReservationStatus.CONFIRMEE,
            func.tstzrange(
                Reservation.start_time, Reservation.end_time, "[)"
            ).op("&&")(func.tstzrange(start_time, end_time, "[)")),
        )
    )
    existing = (await db.execute(overlap_stmt.limit(1))).scalar_one_or_none()
    return existing is not None


async def find_compatible_alternatives(
    db: AsyncSession,
    *,
    target_room: Room,
    start_time: datetime,
    end_time: datetime,
    headcount: int,
    required_equipment: dict[str, bool] | None = None,
    labo_only: bool = False,
    limit: int = 5,
    min_count: int = 3,
) -> list[AlternativeSlotOut]:
    eq_filter = normalize_equipment_filter(required_equipment)

    overlap_subquery = select(Reservation.id).where(
        and_(
            Reservation.room_id == Room.id,
            Reservation.status == ReservationStatus.CONFIRMEE,
            func.tstzrange(
                Reservation.start_time, Reservation.end_time, "[)"
            ).op("&&")(func.tstzrange(start_time, end_time, "[)")),
        )
    )

    conditions = [
        Room.id != target_room.id,
        Room.status == RoomStatus.DISPONIBLE,
        Room.max_capacity >= headcount,
        not_(exists(overlap_subquery)),
    ]
    if eq_filter:
        conditions.append(
            Room.equipment.cast(JSONB).contains(eq_filter)
        )
    if labo_only:
        conditions.append(Room.space_type == RoomSpaceType.LABO_PEDAGOGIQUE)

    same_building_rank = case(
        (Room.building_id == target_room.building_id, 0), else_=1
    )
    same_type_rank = case(
        (Room.space_type == target_room.space_type, 0), else_=1
    )

    stmt = (
        select(Room)
        .where(and_(*conditions))
        .order_by(
            same_building_rank.asc(),
            same_type_rank.asc(),
            (Room.max_capacity - headcount).asc(),
            Room.code.asc(),
        )
        .limit(limit)
    )

    peer_rooms = (await db.execute(stmt)).scalars().all()
    results: list[AlternativeSlotOut] = [
        AlternativeSlotOut(
            room_id=room.id,
            room_code=room.code,
            room_name=room.name,
            building_id=room.building_id,
            space_type=room.space_type,
            max_capacity=room.max_capacity,
            equipment=extract_boolean_equipment(room.equipment),
            proposed_start=start_time,
            proposed_end=end_time,
            same_time_slot=True,
            same_building=room.building_id == target_room.building_id,
        )
        for room in peer_rooms
    ]

    if len(results) >= min_count:
        return results[:limit]

    candidate_stmt = (
        select(Room)
        .where(
            and_(
                Room.status == RoomStatus.DISPONIBLE,
                Room.max_capacity >= headcount,
                *(
                    [Room.equipment.cast(JSONB).contains(eq_filter)]
                    if eq_filter
                    else []
                ),
                *(
                    [Room.space_type == RoomSpaceType.LABO_PEDAGOGIQUE]
                    if labo_only
                    else []
                ),
            )
        )
        .order_by(
            case((Room.id == target_room.id, 0), else_=1).asc(),
            case(
                (Room.building_id == target_room.building_id, 0), else_=1
            ).asc(),
            (Room.max_capacity - headcount).asc(),
            Room.code.asc(),
        )
        .limit(10)
    )
    fallback_rooms = (await db.execute(candidate_stmt)).scalars().all()

    duration = end_time - start_time
    seen_slots: set[tuple[uuid.UUID, datetime]] = {
        (item.room_id, item.proposed_start) for item in results
    }
    offsets_hours = (-2, 2, 4, -4, 6, 24, 26, 48)

    for offset_h in offsets_hours:
        if len(results) >= min_count:
            break
        cand_start = start_time + timedelta(hours=offset_h)
        cand_end = cand_start + duration
        local_start = cand_start.astimezone(ALGIERS_TZ)
        local_end = cand_end.astimezone(ALGIERS_TZ)
        if local_start.hour < 8 or local_end.hour > 19 or (
            local_end.hour == 19 and local_end.minute > 0
        ):
            continue
        for room in fallback_rooms:
            if len(results) >= min_count:
                break
            if (room.id, cand_start) in seen_slots:
                continue
            if await _has_overlap(
                db, room_id=room.id, start_time=cand_start, end_time=cand_end
            ):
                continue
            seen_slots.add((room.id, cand_start))
            results.append(
                AlternativeSlotOut(
                    room_id=room.id,
                    room_code=room.code,
                    room_name=room.name,
                    building_id=room.building_id,
                    space_type=room.space_type,
                    max_capacity=room.max_capacity,
                    equipment=extract_boolean_equipment(room.equipment),
                    proposed_start=cand_start,
                    proposed_end=cand_end,
                    same_time_slot=False,
                    same_building=room.building_id == target_room.building_id,
                )
            )

    return results[:limit]
