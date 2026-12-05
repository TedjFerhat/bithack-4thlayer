import hashlib
import hmac
import json
import os
import uuid
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Literal, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import and_, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.redis_client import get_redis_client
from app.core.security import decode_jwt_token, write_audit_log
from app.db import get_db
from app.models import (
    AttributionStatus,
    MaintenanceStatus,
    MaintenanceTicket,
    PropertyUnit,
    Reservation,
    ReservationSource,
    ReservationStatus,
    ReservationUsageType,
    Room,
    RoomAttribution,
    RoomSpaceType,
    RoomStatus,
    User,
    UserRole,
)
from app.services.alternatives import AlternativeSlotOut, normalize_equipment_filter
from app.services.booking_core import (
    RecurringReservationOutcome,
    ReservationCreateOutcome,
    ReservationOut,
    create_recurring_series_core,
    create_reservation_core,
)
from app.services.clock import to_algiers
from app.services.rules_v2 import (
    get_holiday_for_date,
    validate_at02_shared_amphi_slot,
    validate_rg05_opening_hours,
)

router = APIRouter(
    prefix="/api/v1/interop",
    tags=["M5 · Interopérabilité R2 (EDT) & R6 (Manifestations)"],
)

_bearer_optional = HTTPBearer(auto_error=False)


class InteropPrincipal(BaseModel):
    source: Optional[ReservationSource]
    actor_user_id: uuid.UUID
    actor_role_label: str


class InteropAvailabilityRequest(BaseModel):
    start_time: datetime
    end_time: datetime
    room_ids: Optional[list[uuid.UUID]] = None
    space_type: Optional[RoomSpaceType] = None
    building_id: Optional[uuid.UUID] = None
    min_capacity: Optional[int] = Field(default=None, ge=1)
    equipment: list[str] = Field(default_factory=list)


class InteropConflictSummary(BaseModel):
    reservation_id: uuid.UUID
    usage_type: ReservationUsageType
    priority_rank: int
    start_time: datetime
    end_time: datetime
    source: ReservationSource


class InteropRoomAvailability(BaseModel):
    room_id: uuid.UUID
    room_code: str
    availability: Literal["libre", "occupee", "maintenance", "fermee", "jour_ferie"]
    rule_code: Optional[str] = None
    max_capacity: int
    conflicts: list[InteropConflictSummary]


class AccessibleRoomOut(BaseModel):
    room_id: uuid.UUID
    room_code: str
    room_name: str
    space_type: RoomSpaceType
    nominal_capacity: int
    max_capacity: int
    exam_capacity: int
    access_mode: Literal["exclusive", "shared"]
    shared_slots: list[dict[str, Any]] = Field(default_factory=list)


class InteropSeriesRequest(BaseModel):
    room_id: uuid.UUID
    department_id: Optional[uuid.UUID] = None
    semester: Optional[str] = Field(default=None, pattern=r"^\d{4}-S[12]$")
    motif: str = Field(min_length=2, max_length=1000)
    usage_type: ReservationUsageType = ReservationUsageType.COURS_REGULIER
    activity_mode: Optional[str] = Field(default=None, max_length=24)
    headcount: int = Field(gt=0)
    required_equipment: dict[str, bool] = Field(default_factory=dict)
    start_date: date
    end_date: date
    days_of_week: list[int] = Field(min_length=1, max_length=7)
    start_clock: time
    end_clock: time
    tz_offset_minutes: int = 60


class SkippedHolidayOut(BaseModel):
    date: date
    label: str
    rule_code: str = "RG-04"


class SeriesConflictOut(BaseModel):
    start_time: datetime
    end_time: datetime
    reason: str
    alternatives: list[AlternativeSlotOut] = Field(default_factory=list)


class InteropSeriesResponse(BaseModel):
    series_id: uuid.UUID
    idempotent_replay: bool = False
    created: list[ReservationOut]
    skipped_holidays: list[SkippedHolidayOut]
    conflicts: list[SeriesConflictOut]


class InteropAvailabilityResponse(BaseModel):
    start_time: datetime
    end_time: datetime
    rooms: list[InteropRoomAvailability]


class InteropReservationRequest(BaseModel):
    room_id: uuid.UUID
    start_time: datetime
    end_time: datetime
    motif: str = Field(min_length=2, max_length=1000)
    usage_type: ReservationUsageType
    headcount: int = Field(gt=0)
    required_equipment: dict[str, bool] = Field(default_factory=dict)
    source: Optional[Literal["R2", "R6"]] = None


class InteropRecurringItem(BaseModel):
    room_id: uuid.UUID
    motif: str = Field(min_length=2, max_length=1000)
    usage_type: ReservationUsageType = ReservationUsageType.COURS_REGULIER
    headcount: int = Field(gt=0)
    required_equipment: dict[str, bool] = Field(default_factory=dict)
    start_date: date
    end_date: date
    days_of_week: list[int] = Field(min_length=1, max_length=7)
    start_clock: time
    end_clock: time
    tz_offset_minutes: int = 60


class R2SemesterImportRequest(BaseModel):
    semester_label: str = Field(min_length=2, max_length=64)
    items: list[InteropRecurringItem] = Field(min_length=1, max_length=25)


class R2SemesterImportResponse(BaseModel):
    semester_label: str
    total_booked: int
    total_arbitrage: int
    total_conflicts: int
    series: list[RecurringReservationOutcome]


async def _load_service_actor(db: AsyncSession, email: str) -> User:
    user = (
        await db.execute(select(User).where(User.email == email))
    ).scalar_one_or_none()
    if user is None:
        user = (
            await db.execute(
                select(User).where(
                    User.role.in_([UserRole.N3, UserRole.ADMIN, UserRole.N2])
                )
            )
        ).scalars().first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "SERVICE_ACTOR_MISSING",
                "message": "Compte de service interop introuvable.",
            },
        )
    return user


async def get_interop_principal(
    x_service_key: Optional[str] = Header(default=None, alias="X-Service-Key"),
    credentials: HTTPAuthorizationCredentials | None = Depends(
        _bearer_optional
    ),
    db: AsyncSession = Depends(get_db),
) -> tuple[InteropPrincipal, User]:
    r2_key = os.getenv("R2_SERVICE_KEY", "r2-edt-ubma-service-key-dev")
    r6_key = os.getenv("R6_SERVICE_KEY", "r6-manif-ubma-service-key-dev")

    if x_service_key is not None:
        if hmac.compare_digest(x_service_key, r2_key):
            actor = await _load_service_actor(db, "n2@univ-annaba.dz")
            return (
                InteropPrincipal(
                    source=ReservationSource.R2,
                    actor_user_id=actor.id,
                    actor_role_label="R2",
                ),
                actor,
            )
        if hmac.compare_digest(x_service_key, r6_key):
            actor = await _load_service_actor(db, "n3@univ-annaba.dz")
            return (
                InteropPrincipal(
                    source=ReservationSource.R6,
                    actor_user_id=actor.id,
                    actor_role_label="R6",
                ),
                actor,
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "INVALID_SERVICE_KEY",
                "message": "Clé de service R2/R6 invalide.",
            },
        )

    if credentials is not None:
        claims = decode_jwt_token(credentials.credentials)
        if claims.get("token_use") != "access":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"code": "INVALID_TOKEN_USE", "message": "Token invalide."},
            )
        user_id = uuid.UUID(str(claims.get("sub")))
        user = (
            await db.execute(select(User).where(User.id == user_id))
        ).scalar_one_or_none()
        if user is None or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"code": "USER_INACTIVE", "message": "Compte inactif."},
            )
        if user.role not in (
            UserRole.A3,
            UserRole.N1,
            UserRole.N2,
            UserRole.N3,
            UserRole.ADMIN,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "FORBIDDEN_ROLE",
                    "message": "Accès interopérabilité refusé pour ce rôle.",
                },
            )
        return (
            InteropPrincipal(
                source=None,
                actor_user_id=user.id,
                actor_role_label=user.role.value,
            ),
            user,
        )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={
            "code": "INTEROP_AUTH_REQUIRED",
            "message": "Header X-Service-Key ou Bearer JWT requis.",
        },
    )


@router.get("/accessible-rooms", response_model=list[AccessibleRoomOut])
async def get_accessible_rooms_for_department(
    department_id: uuid.UUID = Query(...),
    semester: str = Query(default="2026-S1", pattern=r"^\d{4}-S[12]$"),
    principal_pair: tuple[InteropPrincipal, User] = Depends(
        get_interop_principal
    ),
    db: AsyncSession = Depends(get_db),
) -> list[AccessibleRoomOut]:
    rows = (
        await db.execute(
            select(RoomAttribution, Room)
            .join(Room, RoomAttribution.room_id == Room.id)
            .where(
                and_(
                    RoomAttribution.semester == semester,
                    RoomAttribution.status == AttributionStatus.PUBLIEE,
                )
            )
            .order_by(Room.code.asc())
        )
    ).all()
    dept_str = str(department_id)
    results: list[AccessibleRoomOut] = []
    for attr, room in rows:
        if attr.department_id == department_id:
            results.append(
                AccessibleRoomOut(
                    room_id=room.id,
                    room_code=room.code,
                    room_name=room.name,
                    space_type=room.space_type,
                    nominal_capacity=room.nominal_capacity,
                    max_capacity=room.max_capacity,
                    exam_capacity=room.exam_capacity,
                    access_mode="exclusive",
                    shared_slots=[],
                )
            )
        else:
            matching_slots = [
                slot
                for slot in (attr.shared_slots or [])
                if slot.get("department_id") == dept_str
            ]
            if matching_slots:
                results.append(
                    AccessibleRoomOut(
                        room_id=room.id,
                        room_code=room.code,
                        room_name=room.name,
                        space_type=room.space_type,
                        nominal_capacity=room.nominal_capacity,
                        max_capacity=room.max_capacity,
                        exam_capacity=room.exam_capacity,
                        access_mode="shared",
                        shared_slots=matching_slots,
                    )
                )
    return results


@router.post("/availability", response_model=InteropAvailabilityResponse)
async def check_interop_availability(
    body: InteropAvailabilityRequest,
    principal_pair: tuple[InteropPrincipal, User] = Depends(
        get_interop_principal
    ),
    db: AsyncSession = Depends(get_db),
) -> InteropAvailabilityResponse:
    if body.end_time <= body.start_time:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_TIME_WINDOW",
                "message": "end_time doit être postérieur à start_time.",
            },
        )

    conditions = []
    if body.room_ids:
        conditions.append(Room.id.in_(body.room_ids))
    if body.space_type is not None:
        conditions.append(Room.space_type == body.space_type)
    if body.building_id is not None:
        conditions.append(Room.building_id == body.building_id)
    if body.min_capacity is not None:
        conditions.append(Room.max_capacity >= body.min_capacity)
    if body.equipment:
        eq_dict = normalize_equipment_filter(
            {flag.strip().lower(): True for flag in body.equipment if flag.strip()}
        )
        if eq_dict:
            conditions.append(Room.equipment.cast(JSONB).contains(eq_dict))

    where_clause = and_(*conditions) if conditions else True
    rooms = (
        (await db.execute(select(Room).where(where_clause).order_by(Room.code.asc())))
        .scalars()
        .all()
    )

    room_ids = [r.id for r in rooms]
    conflicts_by_room: dict[uuid.UUID, list[InteropConflictSummary]] = {
        rid: [] for rid in room_ids
    }
    if room_ids:
        overlap_rows = (
            (
                await db.execute(
                    select(Reservation).where(
                        and_(
                            Reservation.room_id.in_(room_ids),
                            Reservation.status == ReservationStatus.CONFIRMEE,
                            Reservation.start_time < body.end_time,
                            Reservation.end_time > body.start_time,
                        )
                    )
                )
            )
            .scalars()
            .all()
        )
        for res in overlap_rows:
            conflicts_by_room[res.room_id].append(
                InteropConflictSummary(
                    reservation_id=res.id,
                    usage_type=res.usage_type,
                    priority_rank=res.priority_rank,
                    start_time=res.start_time,
                    end_time=res.end_time,
                    source=res.source,
                )
            )

    buildings = {
        b.id: b
        for b in (await db.execute(select(PropertyUnit))).scalars().all()
    }
    blocking_room_ids = set(
        (
            await db.execute(
                select(MaintenanceTicket.room_id).where(
                    and_(
                        MaintenanceTicket.is_blocking.is_(True),
                        MaintenanceTicket.status.notin_(
                            [MaintenanceStatus.RESOLU, MaintenanceStatus.CLOTURE]
                        ),
                    )
                )
            )
        )
        .scalars()
        .all()
    )
    local_date = to_algiers(body.start_time).date()
    holiday = await get_holiday_for_date(db, local_date)

    out_rooms: list[InteropRoomAvailability] = []
    for room in rooms:
        room_conflicts = conflicts_by_room.get(room.id, [])
        building = buildings.get(room.building_id)
        rg05_err = (
            await validate_rg05_opening_hours(
                db,
                building=building,
                start_time=body.start_time,
                end_time=body.end_time,
            )
            if building is not None
            else None
        )
        rule_code: Optional[str] = None
        if holiday is not None:
            state: Literal["libre", "occupee", "maintenance", "fermee", "jour_ferie"] = "jour_ferie"
            rule_code = "RG-04"
        elif rg05_err is not None:
            state = "fermee"
            rule_code = "RG-05"
        elif room.status == RoomStatus.MAINTENANCE or room.id in blocking_room_ids:
            state = "maintenance"
            rule_code = "RG-14" if room.id in blocking_room_ids else "RG-06"
        elif room_conflicts:
            state = "occupee"
            rule_code = "RG-07"
        else:
            state = "libre"
        out_rooms.append(
            InteropRoomAvailability(
                room_id=room.id,
                room_code=room.code,
                availability=state,
                rule_code=rule_code,
                max_capacity=room.max_capacity,
                conflicts=room_conflicts,
            )
        )

    return InteropAvailabilityResponse(
        start_time=body.start_time,
        end_time=body.end_time,
        rooms=out_rooms,
    )


@router.post(
    "/reservations",
    response_model=ReservationCreateOutcome,
    status_code=status.HTTP_201_CREATED,
)
async def create_interop_reservation(
    body: InteropReservationRequest,
    idempotency_key: Optional[str] = Header(
        default=None, alias="Idempotency-Key", max_length=128
    ),
    principal_pair: tuple[InteropPrincipal, User] = Depends(
        get_interop_principal
    ),
    db: AsyncSession = Depends(get_db),
) -> JSONResponse:
    principal, actor = principal_pair
    effective_source = principal.source or (
        ReservationSource.R6
        if body.source == "R6"
        else ReservationSource.R2
    )
    if (
        effective_source == ReservationSource.R6
        and body.usage_type
        not in (ReservationUsageType.EVENEMENT, ReservationUsageType.REUNION)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "R6_RESTRICTED_USAGE",
                "message": "R6 ne peut réserver que des événements ou réunions.",
            },
        )

    http_status, outcome = await create_reservation_core(
        db,
        actor=actor,
        room_id=body.room_id,
        start_time=body.start_time,
        end_time=body.end_time,
        motif=body.motif,
        usage_type=body.usage_type,
        headcount=body.headcount,
        required_equipment=body.required_equipment,
        source=effective_source,
        idempotency_key=idempotency_key,
        bypass_rbac=True,
    )
    return JSONResponse(
        status_code=http_status,
        content=outcome.model_dump(mode="json"),
    )


@router.post("/r2/recurring", response_model=R2SemesterImportResponse)
async def import_r2_recurring_schedule(
    body: R2SemesterImportRequest,
    principal_pair: tuple[InteropPrincipal, User] = Depends(
        get_interop_principal
    ),
    db: AsyncSession = Depends(get_db),
) -> R2SemesterImportResponse:
    principal, actor = principal_pair
    if principal.source == ReservationSource.R6:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "R2_ONLY_ENDPOINT",
                "message": "Cet import semestriel est réservé à R2 (EDT).",
            },
        )

    series_results: list[RecurringReservationOutcome] = []
    total_booked = 0
    total_arbitrage = 0
    total_conflicts = 0

    for item in body.items:
        outcome = await create_recurring_series_core(
            db,
            actor=actor,
            room_id=item.room_id,
            motif=item.motif,
            usage_type=item.usage_type,
            headcount=item.headcount,
            required_equipment=item.required_equipment,
            start_date=item.start_date,
            end_date=item.end_date,
            days_of_week=item.days_of_week,
            start_clock=item.start_clock,
            end_clock=item.end_clock,
            tz_offset_minutes=item.tz_offset_minutes,
            source=ReservationSource.R2,
            bypass_rbac=True,
        )
        series_results.append(outcome)
        total_booked += len(outcome.booked)
        total_arbitrage += len(outcome.arbitrage)
        total_conflicts += len(outcome.conflicts)

    await write_audit_log(
        db,
        actor_id=actor.id,
        action="interop.r2_recurring_import",
        entity_type="semester_import",
        entity_id=actor.id,
        payload={
            "semester_label": body.semester_label,
            "total_booked": total_booked,
            "total_arbitrage": total_arbitrage,
            "total_conflicts": total_conflicts,
        },
    )
    await db.commit()

    return R2SemesterImportResponse(
        semester_label=body.semester_label,
        total_booked=total_booked,
        total_arbitrage=total_arbitrage,
        total_conflicts=total_conflicts,
        series=series_results,
    )


@router.post(
    "/series",
    response_model=InteropSeriesResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_interop_series(
    body: InteropSeriesRequest,
    idempotency_key: Optional[str] = Header(
        default=None, alias="Idempotency-Key", max_length=128
    ),
    principal_pair: tuple[InteropPrincipal, User] = Depends(
        get_interop_principal
    ),
    db: AsyncSession = Depends(get_db),
) -> JSONResponse:
    if not idempotency_key or not idempotency_key.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "IDEMPOTENCY_KEY_REQUIRED",
                "message": "Le header Idempotency-Key est obligatoire.",
            },
        )
    if body.end_date < body.start_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_DATE_RANGE",
                "message": "end_date doit être postérieur ou égal à start_date.",
            },
        )
    if body.end_clock <= body.start_clock:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_CLOCK_WINDOW",
                "message": "end_clock doit être postérieur à start_clock.",
            },
        )

    idem_clean = idempotency_key.strip()
    payload_hash = hashlib.sha256(
        body.model_dump_json().encode("utf-8")
    ).hexdigest()
    redis_client = get_redis_client()
    cache_key = f"r13:idem:series:{idem_clean}"
    try:
        cached_raw = await redis_client.get(cache_key)
    except Exception:
        cached_raw = None

    if cached_raw is not None:
        cached_obj = json.loads(cached_raw)
        if cached_obj.get("payload_hash") != payload_hash:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "IDEMPOTENCY_PAYLOAD_MISMATCH",
                    "message": "Clé d'idempotence déjà utilisée avec un payload différent.",
                },
            )
        replay_resp = dict(cached_obj["response"])
        replay_resp["idempotent_replay"] = True
        return JSONResponse(status_code=status.HTTP_200_OK, content=replay_resp)

    principal, actor = principal_pair
    effective_source = principal.source or ReservationSource.R2
    tz_info = timezone(timedelta(minutes=body.tz_offset_minutes))
    allowed_days = set(body.days_of_week)

    room_obj = (
        await db.execute(select(Room).where(Room.id == body.room_id))
    ).scalar_one_or_none()
    if room_obj is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ROOM_NOT_FOUND", "message": "Salle introuvable."},
        )

    series_id = uuid.uuid4()
    created: list[ReservationOut] = []
    skipped_holidays: list[SkippedHolidayOut] = []
    conflicts: list[SeriesConflictOut] = []

    cursor = body.start_date
    count = 0
    while cursor <= body.end_date and count < 100:
        if cursor.weekday() in allowed_days:
            count += 1
            holiday = await get_holiday_for_date(db, cursor)
            if holiday is not None:
                skipped_holidays.append(
                    SkippedHolidayOut(
                        date=cursor,
                        label=holiday.label,
                        rule_code="RG-04",
                    )
                )
                cursor += timedelta(days=1)
                continue

            occ_start = datetime.combine(cursor, body.start_clock, tzinfo=tz_info)
            occ_end = datetime.combine(cursor, body.end_clock, tzinfo=tz_info)
            if body.department_id is not None:
                at02_err = await validate_at02_shared_amphi_slot(
                    db,
                    room=room_obj,
                    department_id=body.department_id,
                    start_time=occ_start,
                    end_time=occ_end,
                    semester=body.semester,
                )
                if at02_err is not None:
                    conflicts.append(
                        SeriesConflictOut(
                            start_time=occ_start,
                            end_time=occ_end,
                            reason=at02_err,
                            alternatives=[],
                        )
                    )
                    cursor += timedelta(days=1)
                    continue
            try:
                _, outcome = await create_reservation_core(
                    db,
                    actor=actor,
                    room_id=body.room_id,
                    start_time=occ_start,
                    end_time=occ_end,
                    motif=body.motif,
                    usage_type=body.usage_type,
                    headcount=body.headcount,
                    required_equipment=body.required_equipment,
                    source=effective_source,
                    series_id=series_id,
                    bypass_rbac=True,
                    activity_mode=body.activity_mode,
                )
                created.append(outcome.reservation)
            except HTTPException as exc:
                if exc.status_code == status.HTTP_409_CONFLICT and isinstance(
                    exc.detail, dict
                ):
                    raw_alts = exc.detail.get("alternatives", [])
                    parsed_alts = [
                        AlternativeSlotOut.model_validate(item)
                        for item in raw_alts
                    ]
                    conflicts.append(
                        SeriesConflictOut(
                            start_time=occ_start,
                            end_time=occ_end,
                            reason=str(
                                exc.detail.get("message", "Conflit de créneau")
                            ),
                            alternatives=parsed_alts,
                        )
                    )
                else:
                    raise
        cursor += timedelta(days=1)

    await write_audit_log(
        db,
        actor_id=actor.id,
        action="interop.series_created",
        entity_type="reservation_series",
        entity_id=series_id,
        payload={
            "created_count": len(created),
            "skipped_holidays_count": len(skipped_holidays),
            "conflicts_count": len(conflicts),
        },
    )
    await db.commit()

    response_obj = InteropSeriesResponse(
        series_id=series_id,
        idempotent_replay=False,
        created=created,
        skipped_holidays=skipped_holidays,
        conflicts=conflicts,
    )
    response_json = response_obj.model_dump(mode="json")
    try:
        await redis_client.setex(
            cache_key,
            86400,
            json.dumps({"payload_hash": payload_hash, "response": response_json}),
        )
    except Exception:
        pass

    return JSONResponse(status_code=status.HTTP_201_CREATED, content=response_json)
