import uuid
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Literal, Optional
from fastapi import HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.security import write_audit_log
from app.models import (
    ArbitrageProposal,
    ArbitrageStatus,
    ArbitrageTriggerType,
    MaintenanceStatus,
    MaintenanceTicket,
    PriorityRule,
    PropertyUnit,
    Reservation,
    ReservationSource,
    ReservationStatus,
    ReservationUsageStatus,
    ReservationUsageType,
    Room,
    RoomSpaceType,
    RoomStatus,
    User,
    UserRole,
)
from app.services.alternatives import (
    AlternativeSlotOut,
    find_compatible_alternatives,
    normalize_equipment_filter,
    room_has_equipment,
)
from app.services.clock import get_effective_now
from app.services.domino_arbitrage import (
    create_domino_proposal_for_reservation,
)
from app.services.mailer import send_smtp_email
from app.services.notifications import create_user_notifications
from app.services.realtime import (
    bump_rooms_cache_version,
    publish_calendar_event,
)
from app.services.rules_v2 import (
    get_effective_priority_rank,
    is_space_type_compatible,
    validate_rg01_rectorat_scope,
    validate_rg02_department_attribution,
    validate_rg03_decision_authority,
    validate_rg04_academic_calendar,
    validate_rg05_opening_hours,
    validate_rg07_capacity,
    validate_rg09_student_forbidden,
    validate_rg10_advance_window,
)

AUTO_CONFIRM_ROLES: frozenset[UserRole] = frozenset(
    {UserRole.A3, UserRole.N1, UserRole.N2, UserRole.N3, UserRole.ADMIN}
)


class ReservationOut(BaseModel):
    id: uuid.UUID
    room_id: uuid.UUID
    requester_id: uuid.UUID
    start_time: datetime
    end_time: datetime
    motif: str
    usage_type: ReservationUsageType
    priority_rank: int
    headcount: int
    required_equipment: dict[str, bool]
    status: ReservationStatus
    rejection_reason: Optional[str] = None
    series_id: Optional[uuid.UUID] = None
    source: ReservationSource
    attendance_opened: Optional[bool] = None
    usage_status: ReservationUsageStatus = ReservationUsageStatus.INCONNU
    activity_mode: Optional[str] = None
    override_calendar: bool = False
    reminder_48h_sent: bool = False
    idempotency_key: Optional[str] = None
    qr_access_token: uuid.UUID
    validated_by: Optional[uuid.UUID] = None
    created_at: datetime
    updated_at: datetime
    can_validate: bool = False
    room_code: Optional[str] = None
    room_name: Optional[str] = None
    bloc_name: Optional[str] = None
    room_capacity: Optional[int] = None
    room_exam_capacity: Optional[int] = None
    requester_role: Optional[str] = None


class ReservationCreateOutcome(BaseModel):
    arbitrage_required: bool = False
    idempotent_replay: bool = False
    reservation: ReservationOut
    displaced_reservation_id: Optional[uuid.UUID] = None
    arbitrage_proposal_id: Optional[uuid.UUID] = None
    alternatives: list[AlternativeSlotOut] = Field(default_factory=list)


class RecurringConflictOut(BaseModel):
    start_time: datetime
    end_time: datetime
    reason: str
    alternatives: list[AlternativeSlotOut] = Field(default_factory=list)


class RecurringReservationOutcome(BaseModel):
    series_id: uuid.UUID
    booked: list[ReservationOut]
    arbitrage: list[ReservationCreateOutcome] = Field(default_factory=list)
    conflicts: list[RecurringConflictOut]


def to_reservation_out(
    row: Reservation,
    *,
    can_validate: bool = False,
    room: Room | None = None,
    bloc_name: str | None = None,
    requester_role: str | None = None,
) -> ReservationOut:
    return ReservationOut(
        id=row.id,
        room_id=row.room_id,
        requester_id=row.requester_id,
        start_time=row.start_time,
        end_time=row.end_time,
        motif=row.motif,
        usage_type=row.usage_type,
        priority_rank=row.priority_rank,
        headcount=row.headcount,
        required_equipment=row.required_equipment,
        status=row.status,
        rejection_reason=row.rejection_reason,
        series_id=row.series_id,
        source=row.source,
        attendance_opened=row.attendance_opened,
        usage_status=row.usage_status,
        activity_mode=row.activity_mode,
        override_calendar=row.override_calendar,
        reminder_48h_sent=row.reminder_48h_sent,
        idempotency_key=row.idempotency_key,
        qr_access_token=row.qr_access_token,
        validated_by=row.validated_by,
        created_at=row.created_at,
        updated_at=row.updated_at,
        can_validate=can_validate,
        room_code=room.code if room is not None else None,
        room_name=room.name if room is not None else None,
        bloc_name=bloc_name,
        room_capacity=room.max_capacity if room is not None else None,
        room_exam_capacity=room.exam_capacity if room is not None else None,
        requester_role=requester_role,
    )


def _conflict_exception(
    *,
    code: str,
    message: str,
    alternatives: list[AlternativeSlotOut],
    rule_code: str | None = None,
) -> HTTPException:
    detail: dict[str, Any] = {
        "code": code,
        "message": message,
        "alternatives": [alt.model_dump(mode="json") for alt in alternatives],
    }
    if rule_code:
        detail["rule_code"] = rule_code
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=detail,
    )


async def _get_governance_user_ids(db: AsyncSession) -> list[uuid.UUID]:
    stmt = select(User.id).where(
        and_(
            User.is_active.is_(True),
            User.role.in_([UserRole.A3, UserRole.N1, UserRole.N2]),
        )
    )
    return list((await db.execute(stmt)).scalars().all())


async def create_reservation_core(
    db: AsyncSession,
    *,
    actor: User,
    room_id: uuid.UUID,
    start_time: datetime,
    end_time: datetime,
    motif: str,
    usage_type: ReservationUsageType,
    headcount: int,
    required_equipment: dict[str, bool],
    source: ReservationSource,
    idempotency_key: str | None = None,
    series_id: uuid.UUID | None = None,
    bypass_rbac: bool = False,
    activity_mode: str | None = None,
    override_calendar: bool = False,
    override_advance_window: bool = False,
) -> tuple[int, ReservationCreateOutcome]:
    if end_time <= start_time:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_TIME_WINDOW",
                "message": "end_time doit être postérieur à start_time.",
            },
        )

    if not bypass_rbac:
        await validate_rg09_student_forbidden(db, actor)

    if idempotency_key:
        existing_idem = (
            await db.execute(
                select(Reservation).where(
                    Reservation.idempotency_key == idempotency_key
                )
            )
        ).scalar_one_or_none()
        if existing_idem is not None:
            if (
                existing_idem.requester_id != actor.id
                and actor.role != UserRole.ADMIN
                and not bypass_rbac
            ):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "code": "IDEMPOTENCY_KEY_CONFLICT",
                        "message": "Clé d'idempotence déjà utilisée par un autre acteur.",
                    },
                )
            return (
                status.HTTP_200_OK,
                ReservationCreateOutcome(
                    arbitrage_required=(
                        existing_idem.status == ReservationStatus.EN_ARBITRAGE
                    ),
                    idempotent_replay=True,
                    reservation=to_reservation_out(existing_idem),
                ),
            )

    room = (
        await db.execute(select(Room).where(Room.id == room_id))
    ).scalar_one_or_none()
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ROOM_NOT_FOUND", "message": "Salle introuvable."},
        )

    if not bypass_rbac:
        validate_rg01_rectorat_scope(room, actor, source)
        await validate_rg02_department_attribution(
            db,
            room=room,
            actor=actor,
            start_time=start_time,
            end_time=end_time,
        )
        if (
            actor.role == UserRole.N4
            and room.space_type != RoomSpaceType.LABO_PEDAGOGIQUE
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "N4_RESTRICTED_TO_LABO",
                    "message": "Le rôle N4 est restreint aux laboratoires pédagogiques.",
                },
            )

    now_eff = await get_effective_now()
    validate_rg10_advance_window(
        start_time=start_time,
        source=source,
        actor=actor,
        now_eff=now_eff,
        override_advance_window=override_advance_window,
    )
    await validate_rg04_academic_calendar(
        db,
        start_time=start_time,
        actor=actor,
        override_calendar=override_calendar,
    )
    building = (
        await db.execute(
            select(PropertyUnit).where(PropertyUnit.id == room.building_id)
        )
    ).scalar_one_or_none()
    if building is not None:
        rg05_err = await validate_rg05_opening_hours(
            db,
            building=building,
            start_time=start_time,
            end_time=end_time,
        )
        if rg05_err is not None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "code": "OUTSIDE_BUILDING_OPENING_HOURS",
                    "rule_code": "RG-05",
                    "message": rg05_err,
                },
            )

    validate_rg07_capacity(
        room,
        usage_type=usage_type,
        activity_mode=activity_mode,
        headcount=headcount,
    )

    normalized_eq = normalize_equipment_filter(required_equipment)
    labo_only = (not bypass_rbac) and actor.role == UserRole.N4

    blocking_ticket_id = (
        await db.execute(
            select(MaintenanceTicket.id).where(
                and_(
                    MaintenanceTicket.room_id == room.id,
                    MaintenanceTicket.is_blocking.is_(True),
                    MaintenanceTicket.status.notin_(
                        [MaintenanceStatus.RESOLU, MaintenanceStatus.CLOTURE]
                    ),
                )
            )
        )
    ).scalar_one_or_none()

    if (
        room.status == RoomStatus.MAINTENANCE
        or blocking_ticket_id is not None
        or not room_has_equipment(room.equipment, normalized_eq)
        or not is_space_type_compatible(room, activity_mode)
    ):
        alternatives = await find_compatible_alternatives(
            db,
            target_room=room,
            start_time=start_time,
            end_time=end_time,
            headcount=headcount,
            required_equipment=normalized_eq,
            labo_only=labo_only,
        )
        raise _conflict_exception(
            code="ROOM_MAINTENANCE_OR_INCOMPATIBLE_TYPE",
            rule_code="RG-06",
            message="RG-06 : Salle en maintenance, type incompatible avec l'activité, ou équipements requis manquants.",
            alternatives=alternatives,
        )

    priority_rank, auto_approve = await get_effective_priority_rank(
        db,
        usage_type=usage_type,
        start_time=start_time,
    )

    overlap_stmt = (
        select(Reservation)
        .where(
            and_(
                Reservation.room_id == room.id,
                Reservation.status == ReservationStatus.CONFIRMEE,
                func.tstzrange(
                    Reservation.start_time, Reservation.end_time, "[)"
                ).op("&&")(func.tstzrange(start_time, end_time, "[)")),
            )
        )
        .order_by(Reservation.priority_rank.asc(), Reservation.created_at.asc())
    )
    conflicts = list((await db.execute(overlap_stmt)).scalars().all())

    if not conflicts:
        should_confirm = (
            auto_approve
            or actor.role in AUTO_CONFIRM_ROLES
            or source in (ReservationSource.R2, ReservationSource.R6)
        )
        target_status = (
            ReservationStatus.CONFIRMEE
            if should_confirm
            else ReservationStatus.DEMANDEE
        )
        reservation = Reservation(
            room_id=room.id,
            requester_id=actor.id,
            start_time=start_time,
            end_time=end_time,
            motif=motif.strip(),
            usage_type=usage_type,
            priority_rank=priority_rank,
            headcount=headcount,
            required_equipment=normalized_eq,
            status=target_status,
            series_id=series_id,
            source=source,
            activity_mode=activity_mode,
            override_calendar=override_calendar,
            idempotency_key=idempotency_key,
            validated_by=actor.id if should_confirm else None,
        )
        db.add(reservation)
        try:
            await db.flush()
        except IntegrityError as exc:
            await db.rollback()
            if idempotency_key:
                replayed = (
                    await db.execute(
                        select(Reservation).where(
                            Reservation.idempotency_key == idempotency_key
                        )
                    )
                ).scalar_one_or_none()
                if replayed is not None:
                    return (
                        status.HTTP_200_OK,
                        ReservationCreateOutcome(
                            arbitrage_required=(
                                replayed.status == ReservationStatus.EN_ARBITRAGE
                            ),
                            idempotent_replay=True,
                            reservation=to_reservation_out(replayed),
                        ),
                    )
            fresh_room = (
                await db.execute(select(Room).where(Room.id == room_id))
            ).scalar_one()
            alternatives = await find_compatible_alternatives(
                db,
                target_room=fresh_room,
                start_time=start_time,
                end_time=end_time,
                headcount=headcount,
                required_equipment=normalized_eq,
                labo_only=labo_only,
            )
            raise _conflict_exception(
                code="CONCURRENT_BOOKING_CONFLICT",
                message="Créneau réservé simultanément par une autre transaction.",
                alternatives=alternatives,
            ) from exc

        await write_audit_log(
            db,
            actor_id=actor.id,
            action="reservation.created",
            entity_type="reservation",
            entity_id=reservation.id,
            payload={
                "room_code": room.code,
                "status": target_status.value,
                "usage_type": usage_type.value,
                "source": source.value,
            },
        )
        await create_user_notifications(
            db,
            user_ids=[actor.id],
            title=f"Réservation {target_status.value} — {room.code}",
            body=f"Votre demande pour {room.code} ({start_time.isoformat()}) est {target_status.value}.",
            metadata={
                "entity_type": "reservation",
                "entity_id": str(reservation.id),
                "room_code": room.code,
            },
        )
        await db.commit()
        await db.refresh(reservation)
        await bump_rooms_cache_version()
        await publish_calendar_event(
            event_type="reservation.created",
            entity_id=reservation.id,
            room_id=room.id,
            payload={
                "status": reservation.status.value,
                "usage_type": reservation.usage_type.value,
                "source": reservation.source.value,
            },
        )
        return (
            status.HTTP_201_CREATED,
            ReservationCreateOutcome(
                arbitrage_required=False,
                idempotent_replay=False,
                reservation=to_reservation_out(reservation),
            ),
        )

    highest_existing_rank = min(c.priority_rank for c in conflicts)
    if priority_rank < highest_existing_rank:
        primary_displaced = conflicts[0]
        incoming = Reservation(
            room_id=room.id,
            requester_id=actor.id,
            start_time=start_time,
            end_time=end_time,
            motif=motif.strip(),
            usage_type=usage_type,
            priority_rank=priority_rank,
            headcount=headcount,
            required_equipment=normalized_eq,
            status=ReservationStatus.EN_ARBITRAGE,
            series_id=series_id,
            source=source,
            activity_mode=activity_mode,
            override_calendar=override_calendar,
            idempotency_key=idempotency_key,
        )
        db.add(incoming)
        await db.flush()

        displaced_alternatives: list[AlternativeSlotOut] = []
        proposal_id: uuid.UUID | None = None
        for idx, displaced_item in enumerate(conflicts):
            proposal, alts = await create_domino_proposal_for_reservation(
                db,
                trigger_type=ArbitrageTriggerType.PRIORITY_OVERRIDE,
                trigger_ref_id=incoming.id,
                trigger_label=usage_type.value,
                displaced=displaced_item,
                original_room=room,
            )
            if idx == 0:
                displaced_alternatives = alts
                proposal_id = proposal.id if proposal is not None else None

        governance_ids = await _get_governance_user_ids(db)
        await create_user_notifications(
            db,
            user_ids=[primary_displaced.requester_id, *governance_ids],
            title=f"Arbitrage prioritaire requis — {room.code}",
            body=(
                f"Une demande {usage_type.value} (rang {priority_rank}) entre en conflit "
                f"avec la réservation {primary_displaced.usage_type.value} en {room.code}."
            ),
            metadata={
                "entity_type": "reservation",
                "entity_id": str(incoming.id),
                "displaced_reservation_id": str(primary_displaced.id),
                "room_code": room.code,
            },
        )
        await write_audit_log(
            db,
            actor_id=actor.id,
            action="reservation.arbitrage_opened",
            entity_type="reservation",
            entity_id=incoming.id,
            payload={
                "room_code": room.code,
                "displaced_reservation_id": str(primary_displaced.id),
                "incoming_rank": priority_rank,
                "existing_rank": highest_existing_rank,
            },
        )
        await db.commit()
        await db.refresh(incoming)
        displaced_user = (
            await db.execute(
                select(User).where(User.id == primary_displaced.requester_id)
            )
        ).scalar_one_or_none()
        if displaced_user is not None:
            await send_smtp_email(
                [displaced_user.email],
                f"[UBMAsys][RG-08] Arbitrage prioritaire — {room.code}",
                (
                    f"Une demande {usage_type.value} (rang {priority_rank}) entre en conflit "
                    f"avec votre réservation en {room.code} ({primary_displaced.start_time.isoformat()})."
                ),
            )
        await bump_rooms_cache_version()
        await publish_calendar_event(
            event_type="reservation.arbitrage_opened",
            entity_id=incoming.id,
            room_id=room.id,
            payload={
                "status": incoming.status.value,
                "displaced_reservation_id": str(primary_displaced.id),
            },
        )
        return (
            status.HTTP_202_ACCEPTED,
            ReservationCreateOutcome(
                arbitrage_required=True,
                idempotent_replay=False,
                reservation=to_reservation_out(incoming),
                displaced_reservation_id=primary_displaced.id,
                arbitrage_proposal_id=proposal_id,
                alternatives=displaced_alternatives,
            ),
        )

    alternatives = await find_compatible_alternatives(
        db,
        target_room=room,
        start_time=start_time,
        end_time=end_time,
        headcount=headcount,
        required_equipment=normalized_eq,
        labo_only=labo_only,
    )
    raise _conflict_exception(
        code="TIME_SLOT_CONFLICT",
        rule_code="RG-08",
        message="RG-08 : Salle déjà occupée sur ce créneau par une réservation de priorité supérieure ou égale.",
        alternatives=alternatives,
    )


async def decide_reservation_core(
    db: AsyncSession,
    *,
    actor: User,
    reservation_id: uuid.UUID,
    action: Literal["confirm", "refuse", "cancel", "approve_arbitrage"],
    reason: str | None = None,
    relocate_room_id: uuid.UUID | None = None,
    relocate_start: datetime | None = None,
    relocate_end: datetime | None = None,
) -> ReservationOut:
    reservation = (
        await db.execute(
            select(Reservation)
            .where(Reservation.id == reservation_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if reservation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "RESERVATION_NOT_FOUND",
                "message": "Réservation introuvable.",
            },
        )

    room = (
        await db.execute(select(Room).where(Room.id == reservation.room_id))
    ).scalar_one()

    await validate_rg03_decision_authority(
        db,
        room=room,
        actor=actor,
        start_time=reservation.start_time,
        action=action,
    )

    if action == "refuse":
        if not reason or not reason.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "code": "REASON_REQUIRED",
                    "message": "Le motif de refus est obligatoire.",
                },
            )
        if reservation.status not in (
            ReservationStatus.DEMANDEE,
            ReservationStatus.EN_ARBITRAGE,
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "INVALID_STATE_TRANSITION",
                    "message": "Seules les demandes en attente ou en arbitrage peuvent être refusées.",
                },
            )
        reservation.status = ReservationStatus.REFUSEE
        reservation.rejection_reason = reason.strip()
        reservation.validated_by = actor.id
        proposals = (
            await db.execute(
                select(ArbitrageProposal).where(
                    and_(
                        ArbitrageProposal.trigger_ref_id == reservation.id,
                        ArbitrageProposal.status == ArbitrageStatus.PENDING,
                    )
                )
            )
        ).scalars().all()
        for prop in proposals:
            prop.status = ArbitrageStatus.REJECTED
            prop.resolved_by = actor.id

        await write_audit_log(
            db,
            actor_id=actor.id,
            action="reservation.refused",
            entity_type="reservation",
            entity_id=reservation.id,
            payload={"reason": reservation.rejection_reason},
        )
        await create_user_notifications(
            db,
            user_ids=[reservation.requester_id],
            title=f"Réservation refusée — {room.code}",
            body=f"Motif : {reservation.rejection_reason}",
            metadata={
                "entity_type": "reservation",
                "entity_id": str(reservation.id),
                "room_code": room.code,
            },
        )
        await db.commit()
        await db.refresh(reservation)
        await bump_rooms_cache_version()
        await publish_calendar_event(
            event_type="reservation.refused",
            entity_id=reservation.id,
            room_id=room.id,
            payload={"status": reservation.status.value},
        )
        return to_reservation_out(reservation)

    if action == "cancel":
        if reservation.status in (
            ReservationStatus.REFUSEE,
            ReservationStatus.ANNULEE,
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "ALREADY_CLOSED",
                    "message": "Réservation déjà annulée ou refusée.",
                },
            )
        reservation.status = ReservationStatus.ANNULEE
        if reason and reason.strip():
            reservation.rejection_reason = reason.strip()
        await write_audit_log(
            db,
            actor_id=actor.id,
            action="reservation.cancelled",
            entity_type="reservation",
            entity_id=reservation.id,
            payload={"reason": reservation.rejection_reason},
        )
        await create_user_notifications(
            db,
            user_ids=[reservation.requester_id],
            title=f"Réservation annulée — {room.code}",
            body=f"La réservation pour {room.code} a été annulée.",
            metadata={
                "entity_type": "reservation",
                "entity_id": str(reservation.id),
                "room_code": room.code,
            },
        )
        await db.commit()
        await db.refresh(reservation)
        await bump_rooms_cache_version()
        await publish_calendar_event(
            event_type="reservation.cancelled",
            entity_id=reservation.id,
            room_id=room.id,
            payload={"status": reservation.status.value},
        )
        return to_reservation_out(reservation)

    if action == "confirm":
        if reservation.status != ReservationStatus.DEMANDEE:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "INVALID_STATE_TRANSITION",
                    "message": "Seule une réservation au statut demandee peut être confirmée directement.",
                },
            )
        res_start = reservation.start_time
        res_end = reservation.end_time
        res_headcount = reservation.headcount
        res_eq = dict(reservation.required_equipment or {})
        target_room_id = room.id
        reservation.status = ReservationStatus.CONFIRMEE
        reservation.validated_by = actor.id
        try:
            await db.flush()
        except IntegrityError as exc:
            await db.rollback()
            fresh_room = (
                await db.execute(select(Room).where(Room.id == target_room_id))
            ).scalar_one()
            alternatives = await find_compatible_alternatives(
                db,
                target_room=fresh_room,
                start_time=res_start,
                end_time=res_end,
                headcount=res_headcount,
                required_equipment=res_eq,
            )
            raise _conflict_exception(
                code="TIME_SLOT_CONFLICT",
                message="Impossible de confirmer : créneau déjà occupé.",
                alternatives=alternatives,
            ) from exc

        await write_audit_log(
            db,
            actor_id=actor.id,
            action="reservation.confirmed",
            entity_type="reservation",
            entity_id=reservation.id,
            payload={"room_code": room.code},
        )
        await create_user_notifications(
            db,
            user_ids=[reservation.requester_id],
            title=f"Réservation confirmée — {room.code}",
            body=f"Votre réservation pour {room.code} est confirmée.",
            metadata={
                "entity_type": "reservation",
                "entity_id": str(reservation.id),
                "room_code": room.code,
            },
        )
        await db.commit()
        await db.refresh(reservation)
        await bump_rooms_cache_version()
        await publish_calendar_event(
            event_type="reservation.confirmed",
            entity_id=reservation.id,
            room_id=room.id,
            payload={"status": reservation.status.value},
        )
        return to_reservation_out(reservation)

    if reservation.status != ReservationStatus.EN_ARBITRAGE:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "NOT_IN_ARBITRAGE",
                "message": "La réservation n'est pas en attente d'arbitrage.",
            },
        )

    conflicts = (
        await db.execute(
            select(Reservation)
            .where(
                and_(
                    Reservation.room_id == reservation.room_id,
                    Reservation.status == ReservationStatus.CONFIRMEE,
                    func.tstzrange(
                        Reservation.start_time, Reservation.end_time, "[)"
                    ).op("&&")(
                        func.tstzrange(
                            reservation.start_time, reservation.end_time, "[)"
                        )
                    ),
                )
            )
            .with_for_update()
        )
    ).scalars().all()

    displaced_ids: list[uuid.UUID] = []
    notified_users: list[uuid.UUID] = [reservation.requester_id]

    for idx, existing in enumerate(conflicts):
        if reservation.priority_rank >= existing.priority_rank:
            await db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "PRIORITY_INSUFFICIENT",
                    "message": "Priorité insuffisante pour déplacer une réservation existante.",
                },
            )
        notified_users.append(existing.requester_id)
        displaced_ids.append(existing.id)

        proposal = (
            await db.execute(
                select(ArbitrageProposal).where(
                    and_(
                        ArbitrageProposal.trigger_ref_id == reservation.id,
                        ArbitrageProposal.displaced_reservation_id == existing.id,
                        ArbitrageProposal.status == ArbitrageStatus.PENDING,
                    )
                )
            )
        ).scalar_one_or_none()

        target_room_id = relocate_room_id if idx == 0 else None
        target_start = relocate_start if idx == 0 else None
        target_end = relocate_end if idx == 0 else None

        if target_room_id is None and proposal is not None:
            target_room_id = proposal.proposed_room_id
            target_start = proposal.proposed_start
            target_end = proposal.proposed_end

        if (
            target_room_id is not None
            and target_start is not None
            and target_end is not None
        ):
            existing.room_id = target_room_id
            existing.start_time = target_start
            existing.end_time = target_end
        else:
            existing.status = ReservationStatus.ANNULEE
            existing.rejection_reason = (
                reason.strip()
                if reason and reason.strip()
                else "Déplacée par arbitrage prioritaire"
            )

        if proposal is not None:
            proposal.status = ArbitrageStatus.APPROVED
            proposal.resolved_by = actor.id

    await db.flush()

    reservation.status = ReservationStatus.CONFIRMEE
    reservation.validated_by = actor.id
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "ARBITRAGE_COMMIT_CONFLICT",
                "message": "Conflit détecté lors de la relocalisation atomique.",
            },
        ) from exc

    await write_audit_log(
        db,
        actor_id=actor.id,
        action="arbitrage.approved",
        entity_type="reservation",
        entity_id=reservation.id,
        payload={
            "room_code": room.code,
            "displaced_reservation_ids": [str(item) for item in displaced_ids],
        },
    )
    await create_user_notifications(
        db,
        user_ids=notified_users,
        title=f"Arbitrage approuvé — {room.code}",
        body=f"L'arbitrage prioritaire pour {room.code} a été validé.",
        metadata={
            "entity_type": "reservation",
            "entity_id": str(reservation.id),
            "room_code": room.code,
        },
    )
    await db.commit()
    await db.refresh(reservation)
    await bump_rooms_cache_version()
    await publish_calendar_event(
        event_type="reservation.arbitrage_approved",
        entity_id=reservation.id,
        room_id=room.id,
        payload={
            "status": reservation.status.value,
            "displaced_reservation_ids": [str(item) for item in displaced_ids],
        },
    )
    return to_reservation_out(reservation)


async def create_recurring_series_core(
    db: AsyncSession,
    *,
    actor: User,
    room_id: uuid.UUID,
    motif: str,
    usage_type: ReservationUsageType,
    headcount: int,
    required_equipment: dict[str, bool],
    start_date: date,
    end_date: date,
    days_of_week: list[int],
    start_clock: time,
    end_clock: time,
    tz_offset_minutes: int,
    source: ReservationSource,
    bypass_rbac: bool = False,
    activity_mode: str | None = None,
    override_calendar: bool = False,
    override_advance_window: bool = False,
) -> RecurringReservationOutcome:
    if end_date < start_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_DATE_RANGE",
                "message": "end_date doit être postérieur ou égal à start_date.",
            },
        )
    if end_clock <= start_clock:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_CLOCK_WINDOW",
                "message": "end_clock doit être postérieur à start_clock.",
            },
        )

    tz_info = timezone(timedelta(minutes=tz_offset_minutes))
    allowed_days = set(days_of_week)
    occurrences: list[tuple[datetime, datetime]] = []
    cursor = start_date
    while cursor <= end_date:
        if cursor.weekday() in allowed_days:
            occ_start = datetime.combine(cursor, start_clock, tzinfo=tz_info)
            occ_end = datetime.combine(cursor, end_clock, tzinfo=tz_info)
            occurrences.append((occ_start, occ_end))
            if len(occurrences) >= 100:
                break
        cursor += timedelta(days=1)

    if not occurrences:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "NO_OCCURRENCES",
                "message": "Aucune occurrence générée pour cette plage.",
            },
        )

    series_id = uuid.uuid4()
    booked: list[ReservationOut] = []
    arbitrage_list: list[ReservationCreateOutcome] = []
    conflicts: list[RecurringConflictOut] = []

    for occ_start, occ_end in occurrences:
        try:
            code, outcome = await create_reservation_core(
                db,
                actor=actor,
                room_id=room_id,
                start_time=occ_start,
                end_time=occ_end,
                motif=motif,
                usage_type=usage_type,
                headcount=headcount,
                required_equipment=required_equipment,
                source=source,
                series_id=series_id,
                bypass_rbac=bypass_rbac,
                activity_mode=activity_mode,
                override_calendar=override_calendar,
                override_advance_window=override_advance_window,
            )
            if code == status.HTTP_202_ACCEPTED:
                arbitrage_list.append(outcome)
            else:
                booked.append(outcome.reservation)
        except HTTPException as exc:
            if exc.status_code == status.HTTP_409_CONFLICT and isinstance(
                exc.detail, dict
            ):
                raw_alts = exc.detail.get("alternatives", [])
                parsed_alts = [
                    AlternativeSlotOut.model_validate(item) for item in raw_alts
                ]
                conflicts.append(
                    RecurringConflictOut(
                        start_time=occ_start,
                        end_time=occ_end,
                        reason=str(
                            exc.detail.get("message", "Conflit de réservation")
                        ),
                        alternatives=parsed_alts,
                    )
                )
            elif (
                exc.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
                and isinstance(exc.detail, dict)
                and exc.detail.get("rule_code") == "RG-04"
            ):
                conflicts.append(
                    RecurringConflictOut(
                        start_time=occ_start,
                        end_time=occ_end,
                        reason=str(
                            exc.detail.get("message", "Jour férié ou vacances")
                        ),
                        alternatives=[],
                    )
                )
            else:
                raise

    return RecurringReservationOutcome(
        series_id=series_id,
        booked=booked,
        arbitrage=arbitrage_list,
        conflicts=conflicts,
    )
