import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import and_, exists, func, not_, or_, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.security import get_current_user, require_roles, write_audit_log
from app.db import get_db
from app.models import (
    PropertyUnit,
    PropertyUnitType,
    Reservation,
    ReservationStatus,
    ReservationUsageType,
    Room,
    RoomSpaceType,
    RoomStatus,
    User,
    UserRole,
)
from app.services.realtime import (
    bump_rooms_cache_version,
    get_cached_rooms_search,
    publish_calendar_event,
    set_cached_rooms_search,
)

router = APIRouter(prefix="/api/v1", tags=["M1 · Patrimoine & Salles"])

ALLOWED_EQUIPMENT_FLAGS = frozenset({"vp", "tbi", "clim", "pmr", "reseau"})


class PropertyUnitOut(BaseModel):
    id: uuid.UUID
    parent_id: Optional[uuid.UUID]
    type: PropertyUnitType
    code: str
    name: str
    surface_m2: Optional[Decimal] = None
    construction_year: Optional[int] = None
    condition_state: Optional[str] = None
    estimated_value: Optional[Decimal] = None
    plan_file_url: Optional[str] = None


class RoomEquipmentFlags(BaseModel):
    vp: bool = False
    tbi: bool = False
    clim: bool = False
    pmr: bool = False
    reseau: bool = False


class RoomOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    unit_id: uuid.UUID
    building_id: uuid.UUID
    floor_level: int
    space_type: RoomSpaceType
    nominal_capacity: int
    max_capacity: int
    equipment: dict[str, bool]
    responsible_user_id: Optional[uuid.UUID]
    status: RoomStatus
    qr_passport_token: uuid.UUID


class RoomSearchResponse(BaseModel):
    items: list[RoomOut]
    total: int
    cache_hit: bool


class UpcomingReservationSummary(BaseModel):
    id: uuid.UUID
    start_time: datetime
    end_time: datetime
    motif: str
    usage_type: ReservationUsageType
    priority_rank: int
    status: ReservationStatus


class RoomDetailOut(RoomOut):
    building_code: str
    building_name: str
    currently_occupied: bool
    upcoming_reservations: list[UpcomingReservationSummary]


class RoomCreateRequest(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=255)
    unit_id: uuid.UUID
    building_id: uuid.UUID
    floor_level: int = 0
    space_type: RoomSpaceType
    nominal_capacity: int = Field(gt=0)
    max_capacity: int = Field(gt=0)
    equipment: RoomEquipmentFlags = Field(default_factory=RoomEquipmentFlags)
    responsible_user_id: Optional[uuid.UUID] = None
    status: RoomStatus = RoomStatus.DISPONIBLE


class RoomUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    floor_level: Optional[int] = None
    space_type: Optional[RoomSpaceType] = None
    nominal_capacity: Optional[int] = Field(default=None, gt=0)
    max_capacity: Optional[int] = Field(default=None, gt=0)
    equipment: Optional[RoomEquipmentFlags] = None
    responsible_user_id: Optional[uuid.UUID] = None
    status: Optional[RoomStatus] = None


def _to_room_out(room: Room) -> RoomOut:
    return RoomOut(
        id=room.id,
        code=room.code,
        name=room.name,
        unit_id=room.unit_id,
        building_id=room.building_id,
        floor_level=room.floor_level,
        space_type=room.space_type,
        nominal_capacity=room.nominal_capacity,
        max_capacity=room.max_capacity,
        equipment=room.equipment,
        responsible_user_id=room.responsible_user_id,
        status=room.status,
        qr_passport_token=room.qr_passport_token,
    )


def _parse_equipment_query(raw_items: list[str] | None) -> dict[str, bool]:
    if not raw_items:
        return {}
    parsed: dict[str, bool] = {}
    for entry in raw_items:
        for flag in entry.split(","):
            cleaned = flag.strip().lower()
            if not cleaned:
                continue
            if cleaned not in ALLOWED_EQUIPMENT_FLAGS:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail={
                        "code": "INVALID_EQUIPMENT_FLAG",
                        "message": f"Équipement inconnu : {cleaned}",
                    },
                )
            parsed[cleaned] = True
    return parsed


async def _enforce_unit_scope(
    db: AsyncSession,
    *,
    user: User,
    target_unit_id: uuid.UUID,
    target_building_id: uuid.UUID,
) -> None:
    if user.role in (UserRole.ADMIN, UserRole.N3, UserRole.A3):
        return None
    if user.unit_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "UNIT_SCOPE_DENIED",
                "message": "Aucune unité organisationnelle associée à ce compte.",
            },
        )
    if target_unit_id == user.unit_id or target_building_id == user.unit_id:
        return None
    if user.role == UserRole.N2:
        building = (
            await db.execute(
                select(PropertyUnit).where(
                    PropertyUnit.id == target_building_id
                )
            )
        ).scalar_one_or_none()
        if building is not None and building.parent_id == user.unit_id:
            return None
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={
            "code": "UNIT_SCOPE_DENIED",
            "message": "Action hors de votre périmètre organisationnel.",
        },
    )


@router.get("/property-units", response_model=list[PropertyUnitOut])
async def list_property_units(
    type: Optional[PropertyUnitType] = None,
    parent_id: Optional[uuid.UUID] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[PropertyUnitOut]:
    conditions = []
    if type is not None:
        conditions.append(PropertyUnit.type == type)
    if parent_id is not None:
        conditions.append(PropertyUnit.parent_id == parent_id)
    stmt = (
        select(PropertyUnit)
        .where(and_(*conditions))
        .order_by(PropertyUnit.code.asc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [
        PropertyUnitOut(
            id=row.id,
            parent_id=row.parent_id,
            type=row.type,
            code=row.code,
            name=row.name,
            surface_m2=row.surface_m2,
            construction_year=row.construction_year,
            condition_state=row.condition_state,
            estimated_value=row.estimated_value,
            plan_file_url=row.plan_file_url,
        )
        for row in rows
    ]


@router.get("/rooms", response_model=RoomSearchResponse)
async def search_rooms(
    space_type: Optional[RoomSpaceType] = None,
    building_id: Optional[uuid.UUID] = None,
    unit_id: Optional[uuid.UUID] = None,
    min_capacity: Optional[int] = Query(default=None, ge=1),
    equipment: Optional[list[str]] = Query(default=None),
    status_filter: Optional[RoomStatus] = Query(default=None, alias="status"),
    available_start: Optional[datetime] = None,
    available_end: Optional[datetime] = None,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RoomSearchResponse:
    if (available_start is None) != (available_end is None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_AVAILABILITY_RANGE",
                "message": "available_start et available_end doivent être fournis ensemble.",
            },
        )
    if (
        available_start is not None
        and available_end is not None
        and available_end <= available_start
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_AVAILABILITY_RANGE",
                "message": "available_end doit être postérieur à available_start.",
            },
        )

    eq_filter = _parse_equipment_query(equipment)

    cache_params = {
        "space_type": space_type.value if space_type else None,
        "building_id": str(building_id) if building_id else None,
        "unit_id": str(unit_id) if unit_id else None,
        "min_capacity": min_capacity,
        "equipment": sorted(eq_filter.keys()),
        "status": status_filter.value if status_filter else None,
        "available_start": available_start.isoformat()
        if available_start
        else None,
        "available_end": available_end.isoformat() if available_end else None,
        "limit": limit,
        "offset": offset,
    }
    cached = await get_cached_rooms_search(cache_params)
    if cached is not None:
        return RoomSearchResponse(
            items=[RoomOut.model_validate(item) for item in cached["items"]],
            total=cached["total"],
            cache_hit=True,
        )

    conditions = []
    if space_type is not None:
        conditions.append(Room.space_type == space_type)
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
    if min_capacity is not None:
        conditions.append(Room.max_capacity >= min_capacity)
    if eq_filter:
        conditions.append(Room.equipment.cast(JSONB).contains(eq_filter))
    if status_filter is not None:
        conditions.append(Room.status == status_filter)

    if available_start is not None and available_end is not None:
        if status_filter is None:
            conditions.append(Room.status == RoomStatus.DISPONIBLE)
        overlap_subquery = select(Reservation.id).where(
            and_(
                Reservation.room_id == Room.id,
                Reservation.status == ReservationStatus.CONFIRMEE,
                func.tstzrange(
                    Reservation.start_time, Reservation.end_time, "[)"
                ).op("&&")(func.tstzrange(available_start, available_end, "[)")),
            )
        )
        conditions.append(not_(exists(overlap_subquery)))

    where_clause = and_(*conditions) if conditions else True
    total = int(
        (
            await db.scalar(
                select(func.count(Room.id)).where(where_clause)
            )
        )
        or 0
    )

    rows = (
        (
            await db.execute(
                select(Room)
                .where(where_clause)
                .order_by(Room.code.asc())
                .limit(limit)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )
    items = [_to_room_out(room) for room in rows]
    await set_cached_rooms_search(
        cache_params,
        {
            "items": [item.model_dump(mode="json") for item in items],
            "total": total,
        },
    )
    return RoomSearchResponse(items=items, total=total, cache_hit=False)


@router.get("/rooms/{room_id}", response_model=RoomDetailOut)
async def get_room_detail(
    room_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RoomDetailOut:
    row = (
        await db.execute(
            select(Room, PropertyUnit)
            .join(PropertyUnit, Room.building_id == PropertyUnit.id)
            .where(Room.id == room_id)
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ROOM_NOT_FOUND", "message": "Salle introuvable."},
        )
    room, building = row
    now = datetime.now(timezone.utc)
    upcoming = (
        (
            await db.execute(
                select(Reservation)
                .where(
                    and_(
                        Reservation.room_id == room.id,
                        Reservation.status.in_(
                            [
                                ReservationStatus.CONFIRMEE,
                                ReservationStatus.EN_ARBITRAGE,
                            ]
                        ),
                        Reservation.end_time >= now,
                    )
                )
                .order_by(Reservation.start_time.asc())
                .limit(20)
            )
        )
        .scalars()
        .all()
    )
    occupied = any(
        item.status == ReservationStatus.CONFIRMEE
        and item.start_time <= now < item.end_time
        for item in upcoming
    )
    return RoomDetailOut(
        **_to_room_out(room).model_dump(),
        building_code=building.code,
        building_name=building.name,
        currently_occupied=occupied,
        upcoming_reservations=[
            UpcomingReservationSummary(
                id=item.id,
                start_time=item.start_time,
                end_time=item.end_time,
                motif=item.motif,
                usage_type=item.usage_type,
                priority_rank=item.priority_rank,
                status=item.status,
            )
            for item in upcoming
        ],
    )


@router.post(
    "/rooms",
    response_model=RoomOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_room(
    body: RoomCreateRequest,
    current_user: User = Depends(
        require_roles(UserRole.A3, UserRole.N1, UserRole.N2, UserRole.N3)
    ),
    db: AsyncSession = Depends(get_db),
) -> RoomOut:
    if body.max_capacity < body.nominal_capacity:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_CAPACITY",
                "message": "max_capacity doit être >= nominal_capacity.",
            },
        )
    await _enforce_unit_scope(
        db,
        user=current_user,
        target_unit_id=body.unit_id,
        target_building_id=body.building_id,
    )

    room = Room(
        code=body.code.strip().upper(),
        name=body.name.strip(),
        unit_id=body.unit_id,
        building_id=body.building_id,
        floor_level=body.floor_level,
        space_type=body.space_type,
        nominal_capacity=body.nominal_capacity,
        max_capacity=body.max_capacity,
        equipment=body.equipment.model_dump(),
        responsible_user_id=body.responsible_user_id,
        status=body.status,
    )
    db.add(room)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "ROOM_CONFLICT",
                "message": "Code salle déjà existant ou unité invalide.",
            },
        ) from exc

    await write_audit_log(
        db,
        actor_id=current_user.id,
        action="room.created",
        entity_type="room",
        entity_id=room.id,
        payload={"code": room.code, "status": room.status.value},
    )
    await db.commit()
    await db.refresh(room)
    await bump_rooms_cache_version()
    await publish_calendar_event(
        event_type="room.created",
        entity_id=room.id,
        room_id=room.id,
        payload={"code": room.code, "status": room.status.value},
    )
    return _to_room_out(room)


@router.patch("/rooms/{room_id}", response_model=RoomOut)
async def update_room(
    room_id: uuid.UUID,
    body: RoomUpdateRequest,
    current_user: User = Depends(
        require_roles(UserRole.A3, UserRole.N1, UserRole.N2, UserRole.N3)
    ),
    db: AsyncSession = Depends(get_db),
) -> RoomOut:
    room = (
        await db.execute(select(Room).where(Room.id == room_id))
    ).scalar_one_or_none()
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ROOM_NOT_FOUND", "message": "Salle introuvable."},
        )
    await _enforce_unit_scope(
        db,
        user=current_user,
        target_unit_id=room.unit_id,
        target_building_id=room.building_id,
    )

    previous_status = room.status
    next_nominal = (
        body.nominal_capacity
        if body.nominal_capacity is not None
        else room.nominal_capacity
    )
    next_max = (
        body.max_capacity if body.max_capacity is not None else room.max_capacity
    )
    if next_max < next_nominal:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_CAPACITY",
                "message": "max_capacity doit être >= nominal_capacity.",
            },
        )

    if body.name is not None:
        room.name = body.name.strip()
    if body.floor_level is not None:
        room.floor_level = body.floor_level
    if body.space_type is not None:
        room.space_type = body.space_type
    room.nominal_capacity = next_nominal
    room.max_capacity = next_max
    if body.equipment is not None:
        room.equipment = body.equipment.model_dump()
    if body.responsible_user_id is not None:
        room.responsible_user_id = body.responsible_user_id
    if body.status is not None:
        room.status = body.status

    action_name = (
        "room.maintenance_changed"
        if previous_status != room.status
        else "room.updated"
    )
    await write_audit_log(
        db,
        actor_id=current_user.id,
        action=action_name,
        entity_type="room",
        entity_id=room.id,
        payload={
            "code": room.code,
            "previous_status": previous_status.value,
            "next_status": room.status.value,
        },
    )
    await db.commit()
    await db.refresh(room)
    await bump_rooms_cache_version()
    await publish_calendar_event(
        event_type=action_name,
        entity_id=room.id,
        room_id=room.id,
        payload={"code": room.code, "status": room.status.value},
    )
    return _to_room_out(room)
