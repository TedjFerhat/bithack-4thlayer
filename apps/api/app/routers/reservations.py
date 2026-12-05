import uuid
from datetime import date, datetime, time, timezone
from typing import Literal, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.security import get_current_user, require_roles, write_audit_log
from app.db import get_db
from app.models import (
    AttributionStatus,
    PropertyUnit,
    Reservation,
    ReservationSource,
    ReservationStatus,
    ReservationUsageStatus,
    ReservationUsageType,
    Room,
    RoomAttribution,
    RoomOwnerScope,
    RoomStatus,
    User,
    UserRole,
)
from app.services.rules_v2 import _semester_for_date, to_algiers
from app.services.booking_core import (
    RecurringReservationOutcome,
    ReservationCreateOutcome,
    ReservationOut,
    create_recurring_series_core,
    create_reservation_core,
    decide_reservation_core,
    to_reservation_out,
)

router = APIRouter(prefix="/api/v1/reservations", tags=["M2 · Réservations & Arbitrage"])

APPROVER_ROLES = frozenset(
    {UserRole.ADMIN, UserRole.A3, UserRole.N1, UserRole.N2, UserRole.N3}
)


class ReservationCreateRequest(BaseModel):
    room_id: uuid.UUID
    start_time: datetime
    end_time: datetime
    motif: str = Field(min_length=2, max_length=1000)
    usage_type: ReservationUsageType
    headcount: int = Field(gt=0)
    required_equipment: dict[str, bool] = Field(default_factory=dict)
    activity_mode: Optional[str] = Field(default=None, max_length=24)
    override_calendar: bool = False
    override_advance_window: bool = False


class ReservationDecisionRequest(BaseModel):
    action: Literal["confirm", "refuse", "cancel", "approve_arbitrage"]
    reason: Optional[str] = None
    relocate_room_id: Optional[uuid.UUID] = None
    relocate_start: Optional[datetime] = None
    relocate_end: Optional[datetime] = None


class RecurringReservationRequest(BaseModel):
    room_id: uuid.UUID
    motif: str = Field(min_length=2, max_length=1000)
    usage_type: ReservationUsageType
    headcount: int = Field(gt=0)
    required_equipment: dict[str, bool] = Field(default_factory=dict)
    activity_mode: Optional[str] = Field(default=None, max_length=24)
    override_calendar: bool = False
    override_advance_window: bool = False
    start_date: date
    end_date: date
    days_of_week: list[int] = Field(min_length=1, max_length=7)
    start_clock: time
    end_clock: time
    tz_offset_minutes: int = 60
    activity_mode: Optional[str] = Field(default=None, max_length=24)
    override_calendar: bool = False
    override_advance_window: bool = False


class DeclareUsageRequest(BaseModel):
    usage_status: Literal["oui", "non"]
    attendance_opened: Optional[bool] = None


class QrRoomSummary(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    status: RoomStatus


class QrVerifyResponse(BaseModel):
    valid: bool
    window_state: Literal["active", "upcoming", "expired", "revoked"]
    checked_at: datetime
    reservation_id: uuid.UUID
    status: ReservationStatus
    usage_type: ReservationUsageType
    motif: str
    start_time: datetime
    end_time: datetime
    requester_role: UserRole
    room: QrRoomSummary


@router.post(
    "",
    response_model=ReservationCreateOutcome,
    status_code=status.HTTP_201_CREATED,
)
async def create_reservation(
    body: ReservationCreateRequest,
    idempotency_key: Optional[str] = Header(
        default=None, alias="Idempotency-Key", max_length=128
    ),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> JSONResponse:
    if current_user.role == UserRole.A1 or (
        current_user.role == UserRole.A3
        and current_user.sub_role in {"responsable_maintenance", "agent_maintenance"}
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "RG09_ROLE_FORBIDDEN",
                "rule_code": "RG-09",
                "message": "Votre profil n'est pas autorisé à réserver une salle.",
            },
        )
    http_status, outcome = await create_reservation_core(
        db,
        actor=current_user,
        room_id=body.room_id,
        start_time=body.start_time,
        end_time=body.end_time,
        motif=body.motif,
        usage_type=body.usage_type,
        headcount=body.headcount,
        required_equipment=body.required_equipment,
        source=ReservationSource.UI,
        idempotency_key=idempotency_key,
        activity_mode=body.activity_mode,
        override_calendar=body.override_calendar,
        override_advance_window=body.override_advance_window,
    )
    return JSONResponse(
        status_code=http_status,
        content=outcome.model_dump(mode="json"),
    )


def _can_user_validate_room(
    *,
    actor: User,
    room: Room | None,
    attr: RoomAttribution | None,
) -> bool:
    if room is None:
        return False
    if actor.role == UserRole.ADMIN:
        return True
    if actor.role == UserRole.A3 and actor.sub_role in {
        "responsable_maintenance",
        "agent_maintenance",
    }:
        return False
    if room.owner_scope == RoomOwnerScope.RECTORAT:
        return actor.role == UserRole.N3
    if actor.role == UserRole.N2:
        return True
    if attr is not None:
        if attr.department_id is not None:
            return (
                actor.role == UserRole.N1
                and actor.department_id == attr.department_id
            )
        if attr.shared_slots:
            dept_str = str(actor.department_id) if actor.department_id else ""
            return actor.role == UserRole.N1 and any(
                s.get("department_id") == dept_str for s in attr.shared_slots
            )
        return (
            actor.role == UserRole.A3
            and actor.sub_role == "gestionnaire_salles"
        )
    return (
        actor.role == UserRole.A3
        and actor.sub_role == "gestionnaire_salles"
    )


@router.get("", response_model=list[ReservationOut])
async def list_reservations(
    room_id: Optional[uuid.UUID] = None,
    status_filter: Optional[ReservationStatus] = Query(
        default=None, alias="status"
    ),
    usage_type: Optional[ReservationUsageType] = None,
    requester_id: Optional[uuid.UUID] = None,
    series_id: Optional[uuid.UUID] = None,
    start: Optional[datetime] = None,
    end: Optional[datetime] = None,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ReservationOut]:
    conditions = []
    if current_user.role not in APPROVER_ROLES or (
        current_user.role == UserRole.A3
        and current_user.sub_role
        in {"responsable_maintenance", "agent_maintenance"}
    ):
        conditions.append(Reservation.requester_id == current_user.id)
    if room_id is not None:
        conditions.append(Reservation.room_id == room_id)
    if status_filter is not None:
        conditions.append(Reservation.status == status_filter)
    if usage_type is not None:
        conditions.append(Reservation.usage_type == usage_type)
    if requester_id is not None:
        conditions.append(Reservation.requester_id == requester_id)
    if series_id is not None:
        conditions.append(Reservation.series_id == series_id)
    if start is not None and end is not None:
        conditions.append(
            and_(Reservation.start_time < end, Reservation.end_time > start)
        )
    where_clause = and_(*conditions) if conditions else True
    rows = (
        (
            await db.execute(
                select(Reservation)
                .where(where_clause)
                .order_by(Reservation.start_time.asc())
                .limit(limit)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )
    if not rows:
        return []

    room_ids = {r.room_id for r in rows}
    requester_ids = {r.requester_id for r in rows}

    rooms_list = (
        (await db.execute(select(Room).where(Room.id.in_(room_ids))))
        .scalars()
        .all()
    )
    rooms_by_id = {rm.id: rm for rm in rooms_list}

    building_ids = {
        rm.building_id for rm in rooms_list if rm.building_id is not None
    }
    units_by_id: dict[uuid.UUID, PropertyUnit] = {}
    if building_ids:
        units = (
            (
                await db.execute(
                    select(PropertyUnit).where(PropertyUnit.id.in_(building_ids))
                )
            )
            .scalars()
            .all()
        )
        units_by_id = {u.id: u for u in units}

    users_list = (
        (await db.execute(select(User).where(User.id.in_(requester_ids))))
        .scalars()
        .all()
    )
    users_by_id = {u.id: u for u in users_list}

    attrs_list = (
        (
            await db.execute(
                select(RoomAttribution).where(
                    and_(
                        RoomAttribution.room_id.in_(room_ids),
                        RoomAttribution.status == AttributionStatus.PUBLIEE,
                    )
                )
            )
        )
        .scalars()
        .all()
    )
    attrs_by_room_sem = {(a.room_id, a.semester): a for a in attrs_list}

    results: list[ReservationOut] = []
    for row in rows:
        rm = rooms_by_id.get(row.room_id)
        bloc_name = (
            units_by_id[rm.building_id].name
            if rm is not None
            and rm.building_id is not None
            and rm.building_id in units_by_id
            else None
        )
        sem = _semester_for_date(to_algiers(row.start_time).date())
        attr = attrs_by_room_sem.get((row.room_id, sem))
        can_val = _can_user_validate_room(
            actor=current_user, room=rm, attr=attr
        )
        req_user = users_by_id.get(row.requester_id)
        results.append(
            to_reservation_out(
                row,
                can_validate=can_val,
                room=rm,
                bloc_name=bloc_name,
                requester_role=req_user.role.value if req_user else None,
            )
        )
    return results


@router.get("/verify-qr/{qr_access_token}", response_model=QrVerifyResponse)
async def verify_reservation_qr(
    qr_access_token: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> QrVerifyResponse:
    row = (
        await db.execute(
            select(Reservation, Room, User)
            .join(Room, Reservation.room_id == Room.id)
            .join(User, Reservation.requester_id == User.id)
            .where(Reservation.qr_access_token == qr_access_token)
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "QR_TOKEN_NOT_FOUND",
                "message": "Jeton QR d'accès introuvable.",
            },
        )
    reservation, room, requester = row
    now = datetime.now(timezone.utc)
    if (
        reservation.status != ReservationStatus.CONFIRMEE
        or room.status != RoomStatus.DISPONIBLE
    ):
        window_state: Literal["active", "upcoming", "expired", "revoked"] = (
            "revoked"
        )
        valid = False
    elif now > reservation.end_time:
        window_state = "expired"
        valid = False
    elif now < reservation.start_time.replace(
        microsecond=0
    ) and (reservation.start_time - now).total_seconds() > 900:
        window_state = "upcoming"
        valid = False
    else:
        window_state = "active"
        valid = True
        if (
            reservation.usage_status != ReservationUsageStatus.OUI
            or reservation.attendance_opened is not True
        ):
            reservation.usage_status = ReservationUsageStatus.OUI
            reservation.attendance_opened = True
            await write_audit_log(
                db,
                actor_id=requester.id,
                action="reservation.qr_checkin",
                entity_type="reservation",
                entity_id=reservation.id,
                payload={"room_code": room.code, "usage_status": "oui"},
            )
            await db.commit()

    return QrVerifyResponse(
        valid=valid,
        window_state=window_state,
        checked_at=now,
        reservation_id=reservation.id,
        status=reservation.status,
        usage_type=reservation.usage_type,
        motif=reservation.motif,
        start_time=reservation.start_time,
        end_time=reservation.end_time,
        requester_role=requester.role,
        room=QrRoomSummary(
            id=room.id,
            code=room.code,
            name=room.name,
            status=room.status,
        ),
    )


@router.get("/{reservation_id}", response_model=ReservationOut)
async def get_reservation(
    reservation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReservationOut:
    row = (
        await db.execute(
            select(Reservation).where(Reservation.id == reservation_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "RESERVATION_NOT_FOUND",
                "message": "Réservation introuvable.",
            },
        )
    if (
        current_user.role not in APPROVER_ROLES
        and row.requester_id != current_user.id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "FORBIDDEN_RESERVATION_ACCESS",
                "message": "Accès réservé au demandeur ou aux validateurs.",
            },
        )
    return to_reservation_out(row)


@router.post("/{reservation_id}/decision", response_model=ReservationOut)
async def decide_reservation(
    reservation_id: uuid.UUID,
    body: ReservationDecisionRequest,
    current_user: User = Depends(
        require_roles(UserRole.A3, UserRole.N1, UserRole.N2, UserRole.N3)
    ),
    db: AsyncSession = Depends(get_db),
) -> ReservationOut:
    if (
        current_user.role == UserRole.A3
        and current_user.sub_role in {"responsable_maintenance", "agent_maintenance"}
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "RG03_MAINTENANCE_FORBIDDEN",
                "rule_code": "RG-03",
                "message": "Les profils maintenance ne peuvent pas valider de réservation.",
            },
        )
    return await decide_reservation_core(
        db,
        actor=current_user,
        reservation_id=reservation_id,
        action=body.action,
        reason=body.reason,
        relocate_room_id=body.relocate_room_id,
        relocate_start=body.relocate_start,
        relocate_end=body.relocate_end,
    )


@router.post("/recurring", response_model=RecurringReservationOutcome)
async def create_recurring_reservations(
    body: RecurringReservationRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RecurringReservationOutcome:
    return await create_recurring_series_core(
        db,
        actor=current_user,
        room_id=body.room_id,
        motif=body.motif,
        usage_type=body.usage_type,
        headcount=body.headcount,
        required_equipment=body.required_equipment,
        start_date=body.start_date,
        end_date=body.end_date,
        days_of_week=body.days_of_week,
        start_clock=body.start_clock,
        end_clock=body.end_clock,
        tz_offset_minutes=body.tz_offset_minutes,
        source=ReservationSource.UI,
        activity_mode=body.activity_mode,
        override_calendar=body.override_calendar,
        override_advance_window=body.override_advance_window,
    )


@router.patch("/{reservation_id}/declare-usage", response_model=ReservationOut)
async def declare_reservation_usage(
    reservation_id: uuid.UUID,
    body: DeclareUsageRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReservationOut:
    row = (
        await db.execute(
            select(Reservation)
            .where(Reservation.id == reservation_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "RESERVATION_NOT_FOUND",
                "message": "Réservation introuvable.",
            },
        )
    if (
        row.requester_id != current_user.id
        and current_user.role not in APPROVER_ROLES
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "FORBIDDEN_USAGE_DECLARATION",
                "message": "Seul le demandeur ou la gouvernance peut déclarer l'occupation réelle.",
            },
        )
    row.usage_status = ReservationUsageStatus(body.usage_status)
    if body.attendance_opened is not None:
        row.attendance_opened = body.attendance_opened
    await write_audit_log(
        db,
        actor_id=current_user.id,
        action="reservation.usage_declared",
        entity_type="reservation",
        entity_id=row.id,
        payload={
            "usage_status": row.usage_status.value,
            "attendance_opened": row.attendance_opened,
            "rule_code": "RG-11",
        },
    )
    await db.commit()
    await db.refresh(row)
    return to_reservation_out(row)
