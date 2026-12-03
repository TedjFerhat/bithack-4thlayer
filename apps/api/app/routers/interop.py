import hmac
import os
import uuid
from datetime import date, datetime, time
from typing import Literal, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import and_, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.security import decode_jwt_token, write_audit_log
from app.db import get_db
from app.models import (
    Reservation,
    ReservationSource,
    ReservationStatus,
    ReservationUsageType,
    Room,
    RoomSpaceType,
    RoomStatus,
    User,
    UserRole,
)
from app.services.alternatives import normalize_equipment_filter
from app.services.booking_core import (
    RecurringReservationOutcome,
    ReservationCreateOutcome,
    create_recurring_series_core,
    create_reservation_core,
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
    availability: Literal["libre", "occupe", "maintenance"]
    max_capacity: int
    conflicts: list[InteropConflictSummary]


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

    out_rooms: list[InteropRoomAvailability] = []
    for room in rooms:
        room_conflicts = conflicts_by_room.get(room.id, [])
        if room.status == RoomStatus.MAINTENANCE:
            state: Literal["libre", "occupe", "maintenance"] = "maintenance"
        elif room_conflicts:
            state = "occupe"
        else:
            state = "libre"
        out_rooms.append(
            InteropRoomAvailability(
                room_id=room.id,
                room_code=room.code,
                availability=state,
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
