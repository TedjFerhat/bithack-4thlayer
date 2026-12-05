import uuid
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Any, Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import and_, exists, func, not_, or_, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.security import (
    decode_jwt_token,
    get_current_user,
    require_roles,
    write_audit_log,
)
from app.db import get_db
from app.models import (
    InventoryItem,
    MaintenanceStatus,
    MaintenanceTicket,
    MaintenanceUrgency,
    PropertyUnit,
    PropertyUnitType,
    R7BudgetStatus,
    Reservation,
    ReservationStatus,
    ReservationUsageStatus,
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

_bearer_optional = HTTPBearer(auto_error=False)

ALLOWED_EQUIPMENT_FLAGS = frozenset({"vp", "tbi", "clim", "pmr", "reseau"})


class PublicCampusRoomOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    building_code: str
    building_name: str
    floor_level: int
    space_type: RoomSpaceType
    max_capacity: int
    equipment: dict[str, bool]
    diploma_programs: list[str] = Field(default_factory=list)
    status: RoomStatus
    qr_passport_token: uuid.UUID
    is_occupied_now: bool = False
    current_motif: Optional[str] = None
    current_requester_role: Optional[str] = None
    current_end_time: Optional[datetime] = None
    today_reservations_count: int = 0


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
    exam_capacity: int = 1
    owner_scope: str = "faculte"
    equipment: dict[str, bool]
    diploma_programs: list[str] = Field(default_factory=list)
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
    opening_hours: Optional[dict[str, Any]] = None
    inventory_count: int = 0
    maintenance_cost_total: Decimal = Decimal("0")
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
    diploma_programs: list[str] = Field(default_factory=list)
    responsible_user_id: Optional[uuid.UUID] = None
    status: RoomStatus = RoomStatus.DISPONIBLE


class RoomUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    floor_level: Optional[int] = None
    space_type: Optional[RoomSpaceType] = None
    nominal_capacity: Optional[int] = Field(default=None, gt=0)
    max_capacity: Optional[int] = Field(default=None, gt=0)
    equipment: Optional[RoomEquipmentFlags] = None
    diploma_programs: Optional[list[str]] = None
    responsible_user_id: Optional[uuid.UUID] = None
    status: Optional[RoomStatus] = None


def _normalize_diplomas(items: list[str] | None) -> list[str]:
    if not items:
        return []
    seen: set[str] = set()
    cleaned: list[str] = []
    for raw in items:
        val = str(raw).strip()
        if val and val not in seen:
            seen.add(val)
            cleaned.append(val)
    return cleaned


def _extract_equipment_and_diplomas(
    raw_equipment: dict[str, Any] | None,
) -> tuple[dict[str, bool], list[str]]:
    raw = raw_equipment or {}
    flags = {
        k: bool(raw.get(k, False))
        for k in ALLOWED_EQUIPMENT_FLAGS
    }
    raw_diplomas = raw.get("diploma_programs", [])
    diplomas = (
        _normalize_diplomas([str(x) for x in raw_diplomas])
        if isinstance(raw_diplomas, list)
        else []
    )
    return flags, diplomas


def _to_room_out(room: Room) -> RoomOut:
    eq_flags, diplomas = _extract_equipment_and_diplomas(room.equipment)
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
        exam_capacity=room.exam_capacity,
        owner_scope=room.owner_scope.value,
        equipment=eq_flags,
        diploma_programs=diplomas,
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
    capacity_mode: Literal["normal", "exam"] = "normal",
    equipment: Optional[list[str]] = Query(default=None),
    diploma: Optional[str] = None,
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
    diploma_filter = diploma.strip() if diploma and diploma.strip() else None

    cache_params = {
        "space_type": space_type.value if space_type else None,
        "building_id": str(building_id) if building_id else None,
        "unit_id": str(unit_id) if unit_id else None,
        "min_capacity": min_capacity,
        "capacity_mode": capacity_mode,
        "equipment": sorted(eq_filter.keys()),
        "diploma": diploma_filter,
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
        if capacity_mode == "exam":
            conditions.append(Room.exam_capacity >= min_capacity)
        else:
            conditions.append(Room.max_capacity >= min_capacity)
    if eq_filter:
        conditions.append(Room.equipment.cast(JSONB).contains(eq_filter))
    if diploma_filter:
        conditions.append(
            Room.equipment.cast(JSONB).contains(
                {"diploma_programs": [diploma_filter]}
            )
        )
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


class PassportAccessPass(BaseModel):
    valid: bool
    reservation_id: uuid.UUID
    qr_access_token: uuid.UUID
    usage_type: ReservationUsageType
    start_time: datetime
    end_time: datetime
    checked_in_real: bool = False
    usage_status: Optional[str] = None


class PassportRoomSummary(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    building_code: str
    building_name: str = ""
    space_type: RoomSpaceType
    max_capacity: int
    equipment: dict[str, bool]
    diploma_programs: list[str] = Field(default_factory=list)
    status: RoomStatus


class PassportScheduleItem(BaseModel):
    id: uuid.UUID
    motif: str
    usage_type: ReservationUsageType
    status: ReservationStatus
    start_time: datetime
    end_time: datetime
    requester_role: str
    is_current: bool = False


class RoomPassportResponse(BaseModel):
    room: PassportRoomSummary
    access_pass: Optional[PassportAccessPass] = None
    active_tickets_count: int
    next_exam_in_minutes: Optional[int] = None
    is_occupied_now: bool = False
    today_schedule: list[PassportScheduleItem] = Field(default_factory=list)


class RoomHistoryTicketItem(BaseModel):
    id: uuid.UUID
    ticket_number: str
    description: str
    urgency: MaintenanceUrgency
    status: MaintenanceStatus
    progress_pct: int
    quote_amount: Optional[Decimal]
    final_cost: Optional[Decimal]
    r7_budget_status: R7BudgetStatus
    created_at: datetime


class RoomMaintenanceHistoryResponse(BaseModel):
    room_id: uuid.UUID
    room_code: str
    room_status: RoomStatus
    total_interventions: int
    cumulative_quoted_dzd: Decimal
    cumulative_final_cost_dzd: Decimal
    tickets: list[RoomHistoryTicketItem]


@router.get("/public/campus-rooms", response_model=list[PublicCampusRoomOut])
async def list_public_campus_rooms(
    q: Optional[str] = Query(default=None, max_length=120),
    building_code: Optional[str] = Query(default=None, max_length=32),
    diploma: Optional[str] = Query(default=None, max_length=120),
    db: AsyncSession = Depends(get_db),
) -> list[PublicCampusRoomOut]:
    rows = (
        await db.execute(
            select(Room, PropertyUnit)
            .join(PropertyUnit, Room.building_id == PropertyUnit.id)
            .order_by(PropertyUnit.code.asc(), Room.code.asc())
        )
    ).all()

    q_norm = q.strip().lower() if q and q.strip() else None
    b_norm = (
        building_code.strip().upper()
        if building_code and building_code.strip()
        else None
    )
    d_norm = diploma.strip().lower() if diploma and diploma.strip() else None

    now_utc = datetime.now(timezone.utc)
    algiers_tz = timezone(timedelta(hours=1))
    today_local = now_utc.astimezone(algiers_tz).date()
    day_start = datetime.combine(today_local, time(0, 0), tzinfo=algiers_tz)
    day_end = datetime.combine(today_local, time(23, 59, 59), tzinfo=algiers_tz)

    today_rows = (
        await db.execute(
            select(Reservation, User.role)
            .join(User, Reservation.requester_id == User.id)
            .where(
                and_(
                    Reservation.status.in_(
                        [ReservationStatus.CONFIRMEE, ReservationStatus.DEMANDEE]
                    ),
                    Reservation.start_time <= day_end,
                    Reservation.end_time >= day_start,
                )
            )
            .order_by(Reservation.start_time.asc())
        )
    ).all()

    today_count_by_room: dict[uuid.UUID, int] = {}
    current_by_room: dict[uuid.UUID, tuple[Reservation, str]] = {}
    for res_row, req_role in today_rows:
        today_count_by_room[res_row.room_id] = (
            today_count_by_room.get(res_row.room_id, 0) + 1
        )
        if (
            res_row.status == ReservationStatus.CONFIRMEE
            and res_row.start_time <= now_utc <= res_row.end_time
            and res_row.room_id not in current_by_room
        ):
            current_by_room[res_row.room_id] = (res_row, req_role.value)

    results: list[PublicCampusRoomOut] = []
    for room, building in rows:
        eq_flags, diplomas = _extract_equipment_and_diplomas(room.equipment)
        if b_norm and building.code.upper() != b_norm:
            continue
        if d_norm and not any(d_norm in item.lower() for item in diplomas):
            continue
        if q_norm:
            haystack = " ".join(
                [
                    room.code,
                    room.name,
                    building.code,
                    building.name,
                    *diplomas,
                ]
            ).lower()
            if q_norm not in haystack:
                continue
        cur_pair = current_by_room.get(room.id)
        results.append(
            PublicCampusRoomOut(
                id=room.id,
                code=room.code,
                name=room.name,
                building_code=building.code,
                building_name=building.name,
                floor_level=room.floor_level,
                space_type=room.space_type,
                max_capacity=room.max_capacity,
                equipment=eq_flags,
                diploma_programs=diplomas,
                status=room.status,
                qr_passport_token=room.qr_passport_token,
                is_occupied_now=cur_pair is not None,
                current_motif=cur_pair[0].motif if cur_pair else None,
                current_requester_role=cur_pair[1] if cur_pair else None,
                current_end_time=cur_pair[0].end_time if cur_pair else None,
                today_reservations_count=today_count_by_room.get(room.id, 0),
            )
        )
    return results


@router.get("/rooms/passport/{qr_passport_token}", response_model=RoomPassportResponse)
async def get_room_passport(
    qr_passport_token: uuid.UUID,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_optional),
    db: AsyncSession = Depends(get_db),
) -> RoomPassportResponse:
    caller_user_id: uuid.UUID | None = None
    if credentials is not None:
        try:
            claims = decode_jwt_token(credentials.credentials)
            if claims.get("token_use") == "access" and isinstance(
                claims.get("sub"), str
            ):
                caller_user_id = uuid.UUID(claims["sub"])
        except Exception:
            caller_user_id = None

    row = (
        await db.execute(
            select(Room, PropertyUnit)
            .join(PropertyUnit, Room.building_id == PropertyUnit.id)
            .where(Room.qr_passport_token == qr_passport_token)
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "PASSPORT_NOT_FOUND",
                "message": "Passeport QR salle introuvable.",
            },
        )
    room, building = row
    now = datetime.now(timezone.utc)

    caller_res = None
    if caller_user_id is not None:
        caller_res = (
            await db.execute(
                select(Reservation)
                .where(
                    and_(
                        Reservation.room_id == room.id,
                        Reservation.requester_id == caller_user_id,
                        Reservation.status == ReservationStatus.CONFIRMEE,
                        Reservation.start_time <= now + timedelta(minutes=60),
                        Reservation.end_time >= now,
                    )
                )
                .order_by(Reservation.start_time.asc())
                .limit(1)
            )
        ).scalar_one_or_none()

    access_pass: PassportAccessPass | None = None
    if caller_res is not None:
        is_valid_pass = room.status == RoomStatus.DISPONIBLE
        checked_in_real = False
        if is_valid_pass:
            if (
                caller_res.usage_status != ReservationUsageStatus.OUI
                or caller_res.attendance_opened is not True
            ):
                caller_res.usage_status = ReservationUsageStatus.OUI
                caller_res.attendance_opened = True
                await write_audit_log(
                    db,
                    actor_id=caller_user_id,
                    action="reservation.qr_checkin",
                    entity_type="reservation",
                    entity_id=caller_res.id,
                    payload={"room_code": room.code, "usage_status": "oui"},
                )
                await db.commit()
            checked_in_real = True
        access_pass = PassportAccessPass(
            valid=is_valid_pass,
            reservation_id=caller_res.id,
            qr_access_token=caller_res.qr_access_token,
            usage_type=caller_res.usage_type,
            start_time=caller_res.start_time,
            end_time=caller_res.end_time,
            checked_in_real=checked_in_real,
            usage_status=caller_res.usage_status.value,
        )

    active_tickets_count = int(
        (
            await db.scalar(
                select(func.count(MaintenanceTicket.id)).where(
                    and_(
                        MaintenanceTicket.room_id == room.id,
                        MaintenanceTicket.status.in_(
                            [
                                MaintenanceStatus.DECLARE,
                                MaintenanceStatus.PLANIFIE,
                                MaintenanceStatus.EN_COURS,
                            ]
                        ),
                    )
                )
            )
        )
        or 0
    )

    next_exam = (
        await db.execute(
            select(Reservation)
            .where(
                and_(
                    Reservation.room_id == room.id,
                    Reservation.status == ReservationStatus.CONFIRMEE,
                    Reservation.usage_type == ReservationUsageType.EXAMEN,
                    Reservation.end_time > now,
                )
            )
            .order_by(Reservation.start_time.asc())
            .limit(1)
        )
    ).scalar_one_or_none()
    next_exam_mins: int | None = None
    if next_exam is not None:
        next_exam_mins = max(
            0, int((next_exam.start_time - now).total_seconds() // 60)
        )

    algiers_tz = timezone(timedelta(hours=1))
    today_local = now.astimezone(algiers_tz).date()
    day_start = datetime.combine(today_local, time(0, 0), tzinfo=algiers_tz)
    day_end = datetime.combine(today_local, time(23, 59, 59), tzinfo=algiers_tz)

    today_rows = (
        await db.execute(
            select(Reservation, User.role)
            .join(User, Reservation.requester_id == User.id)
            .where(
                and_(
                    Reservation.room_id == room.id,
                    Reservation.status.in_(
                        [ReservationStatus.CONFIRMEE, ReservationStatus.DEMANDEE]
                    ),
                    Reservation.start_time <= day_end,
                    Reservation.end_time >= day_start,
                )
            )
            .order_by(Reservation.start_time.asc())
        )
    ).all()

    today_schedule: list[PassportScheduleItem] = []
    is_occupied_now = False
    for r_item, r_role in today_rows:
        is_cur = (
            r_item.status == ReservationStatus.CONFIRMEE
            and r_item.start_time <= now <= r_item.end_time
        )
        if is_cur:
            is_occupied_now = True
        today_schedule.append(
            PassportScheduleItem(
                id=r_item.id,
                motif=r_item.motif,
                usage_type=r_item.usage_type,
                status=r_item.status,
                start_time=r_item.start_time,
                end_time=r_item.end_time,
                requester_role=r_role.value,
                is_current=is_cur,
            )
        )

    eq_flags, diplomas = _extract_equipment_and_diplomas(room.equipment)
    return RoomPassportResponse(
        room=PassportRoomSummary(
            id=room.id,
            code=room.code,
            name=room.name,
            building_code=building.code,
            building_name=building.name,
            space_type=room.space_type,
            max_capacity=room.max_capacity,
            equipment=eq_flags,
            diploma_programs=diplomas,
            status=room.status,
        ),
        access_pass=access_pass,
        active_tickets_count=active_tickets_count,
        next_exam_in_minutes=next_exam_mins,
        is_occupied_now=is_occupied_now,
        today_schedule=today_schedule,
    )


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
    inv_count = int(
        (
            await db.scalar(
                select(func.count(InventoryItem.id)).where(
                    InventoryItem.room_id == room.id
                )
            )
        )
        or 0
    )
    maint_rows = (
        await db.execute(
            select(MaintenanceTicket).where(
                MaintenanceTicket.room_id == room.id
            )
        )
    ).scalars().all()
    maint_total = sum(
        (t.final_cost or t.quote_amount or Decimal("0")) for t in maint_rows
    )
    return RoomDetailOut(
        **_to_room_out(room).model_dump(),
        building_code=building.code,
        building_name=building.name,
        opening_hours=building.opening_hours,
        inventory_count=inv_count,
        maintenance_cost_total=maint_total,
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

    equipment_payload: dict[str, Any] = body.equipment.model_dump()
    equipment_payload["diploma_programs"] = _normalize_diplomas(
        body.diploma_programs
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
        equipment=equipment_payload,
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
    existing_flags, existing_diplomas = _extract_equipment_and_diplomas(
        room.equipment
    )
    if body.equipment is not None or body.diploma_programs is not None:
        next_flags = (
            body.equipment.model_dump()
            if body.equipment is not None
            else existing_flags
        )
        next_diplomas = (
            _normalize_diplomas(body.diploma_programs)
            if body.diploma_programs is not None
            else existing_diplomas
        )
        next_payload: dict[str, Any] = dict(next_flags)
        next_payload["diploma_programs"] = next_diplomas
        room.equipment = next_payload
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


@router.get(
    "/rooms/{room_id}/maintenance-history",
    response_model=RoomMaintenanceHistoryResponse,
)
async def get_room_maintenance_history(
    room_id: uuid.UUID,
    current_user: User = Depends(
        require_roles(UserRole.A3, UserRole.N1, UserRole.N2, UserRole.N3)
    ),
    db: AsyncSession = Depends(get_db),
) -> RoomMaintenanceHistoryResponse:
    room = (
        await db.execute(select(Room).where(Room.id == room_id))
    ).scalar_one_or_none()
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ROOM_NOT_FOUND", "message": "Salle introuvable."},
        )
    tickets = (
        (
            await db.execute(
                select(MaintenanceTicket)
                .where(MaintenanceTicket.room_id == room.id)
                .order_by(MaintenanceTicket.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    cum_quoted = sum(
        (t.quote_amount or Decimal("0.00") for t in tickets),
        Decimal("0.00"),
    )
    cum_final = sum(
        (t.final_cost or Decimal("0.00") for t in tickets),
        Decimal("0.00"),
    )
    return RoomMaintenanceHistoryResponse(
        room_id=room.id,
        room_code=room.code,
        room_status=room.status,
        total_interventions=len(tickets),
        cumulative_quoted_dzd=cum_quoted,
        cumulative_final_cost_dzd=cum_final,
        tickets=[
            RoomHistoryTicketItem(
                id=t.id,
                ticket_number=t.ticket_number,
                description=t.description,
                urgency=t.urgency,
                status=t.status,
                progress_pct=t.progress_pct,
                quote_amount=t.quote_amount,
                final_cost=t.final_cost,
                r7_budget_status=t.r7_budget_status,
                created_at=t.created_at,
            )
            for t in tickets
        ],
    )
