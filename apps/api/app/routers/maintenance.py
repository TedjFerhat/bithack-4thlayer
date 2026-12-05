import json
import os
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, status
from starlette.datastructures import UploadFile as StarletteUploadFile
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.redis_client import get_redis_client
from app.core.security import get_current_user, require_roles, write_audit_log
from app.db import get_db
from app.models import (
    ArbitrageTriggerType,
    AuditLog,
    MaintenanceProviderType,
    MaintenanceStatus,
    MaintenanceTicket,
    MaintenanceUrgency,
    PreventiveContract,
    R7BudgetStatus,
    Reservation,
    ReservationStatus,
    ReservationUsageType,
    Room,
    RoomStatus,
    User,
    UserRole,
    UserSubRole,
)
from app.services.alternatives import AlternativeSlotOut
from app.services.clock import get_effective_now, increment_clock_offset_hours
from app.services.domino_arbitrage import (
    create_domino_proposal_for_reservation,
)
from app.services.mailer import send_smtp_email
from app.services.notifications import create_user_notifications
from app.services.realtime import (
    bump_rooms_cache_version,
    publish_calendar_event,
)
from app.services.rules_v2 import compute_ticket_due_at
from app.services.uploads import save_uploaded_photo

router = APIRouter(
    prefix="/api/v1/maintenance",
    tags=["M4 · Maintenance & Contrats Préventifs"],
)

MANAGER_ROLES: frozenset[UserRole] = frozenset(
    {UserRole.A3, UserRole.N1, UserRole.N2, UserRole.N3, UserRole.ADMIN}
)
TICKET_NUM_PATTERN = re.compile(r"^MT-2026-(\d+)$")


class TimelineStepOut(BaseModel):
    step: str
    timestamp: datetime
    progress_pct: Optional[int] = None
    actor_id: Optional[uuid.UUID] = None


class MaintenanceTicketOut(BaseModel):
    id: uuid.UUID
    ticket_number: str
    room_id: uuid.UUID
    room_code: Optional[str] = None
    reporter_id: uuid.UUID
    description: str
    photos: list[dict[str, Any]]
    urgency: MaintenanceUrgency
    status: MaintenanceStatus
    progress_pct: int
    provider_type: Optional[MaintenanceProviderType] = None
    provider_name: Optional[str] = None
    quote_amount: Optional[Decimal] = None
    final_cost: Optional[Decimal] = None
    r7_budget_status: Optional[R7BudgetStatus] = None
    scheduled_start: Optional[datetime] = None
    scheduled_end: Optional[datetime] = None
    ai_triage_result: Optional[dict[str, Any]] = None
    exam_escalation_flag: bool
    inventory_item_id: Optional[uuid.UUID] = None
    due_at: datetime
    escalation_level: int = 0
    is_blocking: bool = False
    is_recurring_alert: bool = False
    created_at: datetime
    updated_at: datetime
    timeline: list[TimelineStepOut] = Field(default_factory=list)


class TicketCreateResponse(BaseModel):
    receipt_confirmed: bool = True
    receipt_reference: str
    ticket: MaintenanceTicketOut


class MaintenancePlanRequest(BaseModel):
    scheduled_start: Optional[datetime] = None
    scheduled_end: Optional[datetime] = None
    provider_type: MaintenanceProviderType = MaintenanceProviderType.INTERNE
    provider_name: Optional[str] = Field(default=None, max_length=255)
    quote_amount: Optional[Decimal] = Field(default=None, ge=0)


class ImpactedReservationOut(BaseModel):
    reservation_id: uuid.UUID
    requester_id: uuid.UUID
    start_time: datetime
    end_time: datetime
    usage_type: ReservationUsageType
    alternatives: list[AlternativeSlotOut]
    arbitrage_proposal_id: Optional[uuid.UUID] = None


class MaintenancePlanResponse(BaseModel):
    ticket: MaintenanceTicketOut
    room_status: RoomStatus
    impacted_reservations_count: int
    impacted_reservations: list[ImpactedReservationOut]


class MaintenanceProgressRequest(BaseModel):
    status: Literal["en_cours", "resolu", "cloture"]
    progress_pct: Optional[int] = Field(default=None, ge=0, le=100)
    final_cost: Optional[Decimal] = Field(default=None, ge=0)
    note: Optional[str] = None


class BudgetCheckRequest(BaseModel):
    quote_amount: Optional[Decimal] = Field(default=None, ge=0)


class BudgetCheckResponse(BaseModel):
    ticket_id: uuid.UUID
    quote_amount: Decimal
    r7_budget_status: R7BudgetStatus
    approved: bool
    r7_reference: str
    reason: str


class PreventiveContractCreateRequest(BaseModel):
    provider_name: str = Field(min_length=2, max_length=255)
    subject: str = Field(min_length=2, max_length=255)
    frequency_days: int = Field(gt=0)
    covered_room_ids: list[uuid.UUID] = Field(default_factory=list)
    last_check_date: Optional[date] = None
    next_due_date: Optional[date] = None


class PreventiveContractOut(BaseModel):
    id: uuid.UUID
    provider_name: str
    subject: str
    frequency_days: int
    covered_room_ids: list[str]
    last_check_date: Optional[date]
    next_due_date: date
    days_until_due: int
    due_within_7_days: bool


class PreventiveListResponse(BaseModel):
    items: list[PreventiveContractOut]
    due_within_7_days_count: int


def _to_ticket_out(
    ticket: MaintenanceTicket,
    *,
    include_costs: bool,
    room_code: str | None = None,
    timeline: list[TimelineStepOut] | None = None,
) -> MaintenanceTicketOut:
    return MaintenanceTicketOut(
        id=ticket.id,
        ticket_number=ticket.ticket_number,
        room_id=ticket.room_id,
        room_code=room_code,
        reporter_id=ticket.reporter_id,
        description=ticket.description,
        photos=ticket.photos,
        urgency=ticket.urgency,
        status=ticket.status,
        progress_pct=ticket.progress_pct,
        provider_type=ticket.provider_type if include_costs else None,
        provider_name=ticket.provider_name if include_costs else None,
        quote_amount=ticket.quote_amount if include_costs else None,
        final_cost=ticket.final_cost if include_costs else None,
        r7_budget_status=ticket.r7_budget_status if include_costs else None,
        scheduled_start=ticket.scheduled_start,
        scheduled_end=ticket.scheduled_end,
        ai_triage_result=ticket.ai_triage_result,
        exam_escalation_flag=ticket.exam_escalation_flag,
        inventory_item_id=ticket.inventory_item_id,
        due_at=ticket.due_at,
        escalation_level=ticket.escalation_level,
        is_blocking=ticket.is_blocking,
        is_recurring_alert=ticket.is_recurring_alert,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
        timeline=timeline or [],
    )


async def _next_ticket_number(db: AsyncSession) -> str:
    redis_client = get_redis_client()
    seq = 1
    try:
        seq = int(await redis_client.incr("r13:seq:mt_2026"))
    except Exception:
        seq = 1
    existing_nums = (
        (
            await db.execute(
                select(MaintenanceTicket.ticket_number).where(
                    MaintenanceTicket.ticket_number.like("MT-2026-%")
                )
            )
        )
        .scalars()
        .all()
    )
    max_existing = 0
    for item in existing_nums:
        match = TICKET_NUM_PATTERN.match(item)
        if match:
            max_existing = max(max_existing, int(match.group(1)))
    final_seq = max(seq, max_existing + 1)
    try:
        if final_seq > seq:
            await redis_client.set("r13:seq:mt_2026", str(final_seq))
    except Exception:
        pass
    return f"MT-2026-{final_seq:04d}"


async def _build_timeline(
    db: AsyncSession, ticket: MaintenanceTicket
) -> list[TimelineStepOut]:
    logs = (
        (
            await db.execute(
                select(AuditLog)
                .where(
                    and_(
                        AuditLog.entity_type == "maintenance_ticket",
                        AuditLog.entity_id == ticket.id,
                    )
                )
                .order_by(AuditLog.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    steps: list[TimelineStepOut] = []
    for entry in logs:
        step_name = entry.payload.get("step")
        if step_name:
            steps.append(
                TimelineStepOut(
                    step=str(step_name),
                    timestamp=entry.created_at,
                    progress_pct=entry.payload.get("progress_pct"),
                    actor_id=entry.actor_id,
                )
            )
    if not steps:
        steps.append(
            TimelineStepOut(
                step=MaintenanceStatus.DECLARE.value,
                timestamp=ticket.created_at,
                progress_pct=0,
                actor_id=ticket.reporter_id,
            )
        )
    return steps


@router.post(
    "/tickets",
    response_model=TicketCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_maintenance_ticket(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TicketCreateResponse:
    content_type = request.headers.get("content-type", "").lower()
    photos: list[dict[str, Any]] = []
    ai_triage_result: dict[str, Any] | None = None
    exam_flag = False
    is_blocking = False
    raw_inventory_item_id: Any = None
    urgency = MaintenanceUrgency.MOYENNE

    if "multipart/form-data" in content_type:
        form = await request.form()
        raw_room_id = form.get("room_id")
        description = str(form.get("description") or "").strip()
        raw_urgency = str(form.get("urgency") or "moyenne").lower()
        raw_exam_flag = str(form.get("exam_escalation_flag") or "false").lower()
        exam_flag = raw_exam_flag in {"true", "1", "yes"}
        raw_blocking = str(form.get("is_blocking") or "false").lower()
        is_blocking = raw_blocking in {"true", "1", "yes"}
        raw_inventory_item_id = form.get("inventory_item_id")
        raw_triage = form.get("ai_triage_result")
        if isinstance(raw_triage, str) and raw_triage.strip():
            ai_triage_result = json.loads(raw_triage)
        uploaded = form.get("photo")
        if isinstance(uploaded, StarletteUploadFile) and uploaded.filename:
            photo_record, _, _ = await save_uploaded_photo(uploaded)
            photos.append(photo_record)
    else:
        payload = await request.json()
        raw_room_id = payload.get("room_id")
        description = str(payload.get("description") or "").strip()
        raw_urgency = str(payload.get("urgency") or "moyenne").lower()
        exam_flag = bool(payload.get("exam_escalation_flag", False))
        is_blocking = bool(payload.get("is_blocking", False))
        raw_inventory_item_id = payload.get("inventory_item_id")
        ai_triage_result = payload.get("ai_triage_result")
        photo_url = payload.get("photo_url")
        if isinstance(photo_url, str) and photo_url.strip():
            photos.append(
                {
                    "url": photo_url.strip(),
                    "mime_type": "image/jpeg",
                    "captured_at": datetime.now(timezone.utc).isoformat(),
                }
            )

    try:
        room_id = uuid.UUID(str(raw_room_id))
    except (ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "INVALID_ROOM_ID", "message": "room_id invalide."},
        ) from exc

    if len(description) < 3:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "DESCRIPTION_TOO_SHORT",
                "message": "Description requise (minimum 3 caractères).",
            },
        )
    try:
        urgency = MaintenanceUrgency(raw_urgency)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "INVALID_URGENCY", "message": "Urgence invalide."},
        ) from exc

    room = (
        await db.execute(select(Room).where(Room.id == room_id))
    ).scalar_one_or_none()
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ROOM_NOT_FOUND", "message": "Salle introuvable."},
        )

    now = await get_effective_now()
    upcoming_exam = (
        await db.execute(
            select(Reservation.id).where(
                and_(
                    Reservation.room_id == room.id,
                    Reservation.status == ReservationStatus.CONFIRMEE,
                    Reservation.usage_type.in_(
                        [
                            ReservationUsageType.EXAMEN,
                            ReservationUsageType.COURS_REGULIER,
                        ]
                    ),
                    Reservation.end_time > now,
                    Reservation.start_time <= now + timedelta(hours=4),
                )
            )
        )
    ).scalar_one_or_none()
    if upcoming_exam is not None and (
        exam_flag
        or urgency in (MaintenanceUrgency.HAUTE, MaintenanceUrgency.CRITIQUE, MaintenanceUrgency.URGENT)
    ):
        exam_flag = True
        urgency = MaintenanceUrgency.CRITIQUE

    inventory_item_uuid: uuid.UUID | None = None
    if raw_inventory_item_id:
        try:
            inventory_item_uuid = uuid.UUID(str(raw_inventory_item_id))
        except (ValueError, TypeError):
            inventory_item_uuid = None

    due_at = compute_ticket_due_at(urgency, now)
    ticket_number = await _next_ticket_number(db)
    ticket = MaintenanceTicket(
        ticket_number=ticket_number,
        room_id=room.id,
        reporter_id=current_user.id,
        description=description,
        photos=photos,
        urgency=urgency,
        status=MaintenanceStatus.DECLARE,
        progress_pct=0,
        provider_type=MaintenanceProviderType.INTERNE,
        r7_budget_status=R7BudgetStatus.PENDING,
        ai_triage_result=ai_triage_result,
        exam_escalation_flag=exam_flag,
        inventory_item_id=inventory_item_uuid,
        due_at=due_at,
        escalation_level=0,
        is_blocking=is_blocking,
        is_recurring_alert=False,
    )
    db.add(ticket)
    if is_blocking:
        room.status = RoomStatus.MAINTENANCE
    await db.flush()

    count_30d = int(
        (
            await db.execute(
                select(func.count(MaintenanceTicket.id)).where(
                    and_(
                        MaintenanceTicket.room_id == room.id,
                        MaintenanceTicket.created_at >= now - timedelta(days=30),
                    )
                )
            )
        ).scalar_one()
    )
    if count_30d >= 3:
        ticket.is_recurring_alert = True
        maint_managers = list(
            (
                await db.execute(
                    select(User).where(
                        and_(
                            User.is_active.is_(True),
                            User.role.in_([UserRole.A3, UserRole.N2]),
                        )
                    )
                )
            )
            .scalars()
            .all()
        )
        mgr_ids = [u.id for u in maint_managers]
        mgr_emails = [
            u.email
            for u in maint_managers
            if u.role == UserRole.N2
            or u.sub_role == UserSubRole.RESPONSABLE_MAINTENANCE
        ]
        alert_title = f"Panne récurrente (MA-05) — {room.code}"
        alert_body = (
            f"MA-05 : La salle {room.code} cumule {count_30d} pannes sur les 30 derniers jours "
            f"(dernier ticket : {ticket.ticket_number})."
        )
        if mgr_ids:
            await create_user_notifications(
                db,
                user_ids=mgr_ids,
                title=alert_title,
                body=alert_body,
                metadata={
                    "entity_type": "maintenance_ticket",
                    "entity_id": str(ticket.id),
                    "room_code": room.code,
                    "rule_code": "MA-05",
                    "count_30d": count_30d,
                },
            )
        await write_audit_log(
            db,
            actor_id=current_user.id,
            action="maintenance.recurring_alert_triggered",
            entity_type="maintenance_ticket",
            entity_id=ticket.id,
            payload={
                "room_code": room.code,
                "count_30d": count_30d,
                "rule_code": "MA-05",
            },
        )
        await send_smtp_email(
            mgr_emails,
            f"[UBMAsys][MA-05 Panne Récurrente] Salle {room.code} — {count_30d} pannes / 30j",
            alert_body,
        )

    await write_audit_log(
        db,
        actor_id=current_user.id,
        action="maintenance.ticket_declared",
        entity_type="maintenance_ticket",
        entity_id=ticket.id,
        payload={
            "step": MaintenanceStatus.DECLARE.value,
            "progress_pct": 0,
            "ticket_number": ticket.ticket_number,
            "room_code": room.code,
            "urgency": ticket.urgency.value,
        },
    )

    a3_ids = list(
        (
            await db.execute(
                select(User.id).where(
                    and_(User.is_active.is_(True), User.role == UserRole.A3)
                )
            )
        )
        .scalars()
        .all()
    )
    await create_user_notifications(
        db,
        user_ids=[current_user.id, *a3_ids],
        title=f"Incident {ticket.ticket_number} — {room.code}",
        body=f"[{ticket.urgency.value.upper()}] {ticket.description}",
        metadata={
            "entity_type": "maintenance_ticket",
            "entity_id": str(ticket.id),
            "ticket_number": ticket.ticket_number,
            "room_code": room.code,
        },
    )
    await db.commit()
    await db.refresh(ticket)
    await publish_calendar_event(
        event_type="maintenance.ticket_declared",
        entity_id=ticket.id,
        room_id=room.id,
        payload={
            "ticket_number": ticket.ticket_number,
            "urgency": ticket.urgency.value,
        },
    )
    timeline = await _build_timeline(db, ticket)
    return TicketCreateResponse(
        receipt_confirmed=True,
        receipt_reference=ticket.ticket_number,
        ticket=_to_ticket_out(
            ticket,
            include_costs=current_user.role in MANAGER_ROLES,
            room_code=room.code,
            timeline=timeline,
        ),
    )


@router.get("/tickets", response_model=list[MaintenanceTicketOut])
async def list_maintenance_tickets(
    room_id: Optional[uuid.UUID] = None,
    status_filter: Optional[MaintenanceStatus] = None,
    urgency: Optional[MaintenanceUrgency] = None,
    view: Literal["active", "archive", "all"] = "active",
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MaintenanceTicketOut]:
    is_manager = current_user.role in MANAGER_ROLES
    conditions = []
    if not is_manager:
        conditions.append(MaintenanceTicket.reporter_id == current_user.id)
    if room_id is not None:
        conditions.append(MaintenanceTicket.room_id == room_id)
    if status_filter is not None:
        conditions.append(MaintenanceTicket.status == status_filter)
    elif view == "active":
        conditions.append(MaintenanceTicket.status != MaintenanceStatus.CLOTURE)
    elif view == "archive":
        conditions.append(MaintenanceTicket.status == MaintenanceStatus.CLOTURE)
    if urgency is not None:
        conditions.append(MaintenanceTicket.urgency == urgency)

    where_clause = and_(*conditions) if conditions else True
    rows = (
        await db.execute(
            select(MaintenanceTicket, Room.code)
            .join(Room, MaintenanceTicket.room_id == Room.id)
            .where(where_clause)
            .order_by(MaintenanceTicket.created_at.desc())
        )
    ).all()
    return [
        _to_ticket_out(t, include_costs=is_manager, room_code=code)
        for t, code in rows
    ]


@router.get("/tickets/{ticket_id}", response_model=MaintenanceTicketOut)
async def get_maintenance_ticket(
    ticket_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MaintenanceTicketOut:
    row = (
        await db.execute(
            select(MaintenanceTicket, Room.code)
            .join(Room, MaintenanceTicket.room_id == Room.id)
            .where(MaintenanceTicket.id == ticket_id)
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "TICKET_NOT_FOUND", "message": "Ticket introuvable."},
        )
    ticket, room_code = row
    is_manager = current_user.role in MANAGER_ROLES
    if not is_manager and ticket.reporter_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "FORBIDDEN_TICKET_ACCESS",
                "message": "Accès refusé à ce ticket.",
            },
        )
    timeline = await _build_timeline(db, ticket)
    return _to_ticket_out(
        ticket,
        include_costs=is_manager,
        room_code=room_code,
        timeline=timeline,
    )


@router.post("/tickets/{ticket_id}/plan", response_model=MaintenancePlanResponse)
async def plan_maintenance_ticket(
    ticket_id: uuid.UUID,
    body: MaintenancePlanRequest,
    current_user: User = Depends(
        require_roles(UserRole.A3, UserRole.N1, UserRole.N2, UserRole.N3)
    ),
    db: AsyncSession = Depends(get_db),
) -> MaintenancePlanResponse:
    if (
        body.scheduled_start is not None
        and body.scheduled_end is not None
        and body.scheduled_end <= body.scheduled_start
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "INVALID_SCHEDULE_WINDOW",
                "message": "scheduled_end doit être postérieur à scheduled_start.",
            },
        )

    ticket = (
        await db.execute(
            select(MaintenanceTicket)
            .where(MaintenanceTicket.id == ticket_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "TICKET_NOT_FOUND", "message": "Ticket introuvable."},
        )

    room = (
        await db.execute(
            select(Room).where(Room.id == ticket.room_id).with_for_update()
        )
    ).scalar_one()

    now = datetime.now(timezone.utc)
    eff_start = body.scheduled_start or now
    eff_end = body.scheduled_end or (eff_start + timedelta(hours=48))

    ticket.status = MaintenanceStatus.PLANIFIE
    ticket.progress_pct = max(ticket.progress_pct, 20)
    ticket.provider_type = body.provider_type
    ticket.provider_name = body.provider_name
    ticket.quote_amount = body.quote_amount
    ticket.scheduled_start = eff_start
    ticket.scheduled_end = eff_end

    room.status = RoomStatus.MAINTENANCE

    impacted_rows = (
        (
            await db.execute(
                select(Reservation)
                .where(
                    and_(
                        Reservation.room_id == room.id,
                        Reservation.status == ReservationStatus.CONFIRMEE,
                        func.tstzrange(
                            Reservation.start_time, Reservation.end_time, "[)"
                        ).op("&&")(func.tstzrange(eff_start, eff_end, "[)")),
                    )
                )
                .order_by(Reservation.start_time.asc())
            )
        )
        .scalars()
        .all()
    )

    impacted_out: list[ImpactedReservationOut] = []
    for res in impacted_rows:
        proposal, alternatives = await create_domino_proposal_for_reservation(
            db,
            trigger_type=ArbitrageTriggerType.MAINTENANCE_BLOCK,
            trigger_ref_id=ticket.id,
            trigger_label=ticket.ticket_number,
            displaced=res,
            original_room=room,
        )
        alt_codes = ", ".join(alt.room_code for alt in alternatives[:3]) or "aucune"
        await create_user_notifications(
            db,
            user_ids=[res.requester_id],
            title=f"Salle en maintenance — {room.code}",
            body=(
                f"Intervention {ticket.ticket_number} planifiée sur {room.code}. "
                f"Alternatives proposées : {alt_codes}."
            ),
            metadata={
                "entity_type": "maintenance_ticket",
                "entity_id": str(ticket.id),
                "displaced_reservation_id": str(res.id),
                "room_code": room.code,
            },
        )
        impacted_out.append(
            ImpactedReservationOut(
                reservation_id=res.id,
                requester_id=res.requester_id,
                start_time=res.start_time,
                end_time=res.end_time,
                usage_type=res.usage_type,
                alternatives=alternatives,
                arbitrage_proposal_id=proposal.id if proposal else None,
            )
        )

    await write_audit_log(
        db,
        actor_id=current_user.id,
        action="maintenance.ticket_planned",
        entity_type="maintenance_ticket",
        entity_id=ticket.id,
        payload={
            "step": MaintenanceStatus.PLANIFIE.value,
            "progress_pct": ticket.progress_pct,
            "room_code": room.code,
            "impacted_count": len(impacted_out),
        },
    )
    await db.commit()
    await db.refresh(ticket)
    await bump_rooms_cache_version()
    await publish_calendar_event(
        event_type="room.maintenance_changed",
        entity_id=room.id,
        room_id=room.id,
        payload={
            "code": room.code,
            "status": room.status.value,
            "ticket_number": ticket.ticket_number,
            "impacted_count": len(impacted_out),
        },
    )
    timeline = await _build_timeline(db, ticket)
    return MaintenancePlanResponse(
        ticket=_to_ticket_out(
            ticket,
            include_costs=True,
            room_code=room.code,
            timeline=timeline,
        ),
        room_status=room.status,
        impacted_reservations_count=len(impacted_out),
        impacted_reservations=impacted_out,
    )


@router.patch("/tickets/{ticket_id}/progress", response_model=MaintenanceTicketOut)
async def update_maintenance_progress(
    ticket_id: uuid.UUID,
    body: MaintenanceProgressRequest,
    current_user: User = Depends(
        require_roles(UserRole.A3, UserRole.N1, UserRole.N2, UserRole.N3)
    ),
    db: AsyncSession = Depends(get_db),
) -> MaintenanceTicketOut:
    ticket = (
        await db.execute(
            select(MaintenanceTicket)
            .where(MaintenanceTicket.id == ticket_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "TICKET_NOT_FOUND", "message": "Ticket introuvable."},
        )

    room = (
        await db.execute(
            select(Room).where(Room.id == ticket.room_id).with_for_update()
        )
    ).scalar_one()

    next_status = MaintenanceStatus(body.status)
    ticket.status = next_status
    if body.progress_pct is not None:
        ticket.progress_pct = body.progress_pct
    elif next_status in (MaintenanceStatus.RESOLU, MaintenanceStatus.CLOTURE):
        ticket.progress_pct = 100

    if body.final_cost is not None:
        ticket.final_cost = body.final_cost

    room_restored = False
    if next_status == MaintenanceStatus.CLOTURE:
        other_blocking = (
            await db.execute(
                select(MaintenanceTicket.id).where(
                    and_(
                        MaintenanceTicket.room_id == room.id,
                        MaintenanceTicket.id != ticket.id,
                        MaintenanceTicket.status.in_(
                            [
                                MaintenanceStatus.PLANIFIE,
                                MaintenanceStatus.EN_COURS,
                            ]
                        ),
                    )
                )
            )
        ).scalar_one_or_none()
        if other_blocking is None and room.status == RoomStatus.MAINTENANCE:
            room.status = RoomStatus.DISPONIBLE
            room_restored = True

    await write_audit_log(
        db,
        actor_id=current_user.id,
        action=f"maintenance.ticket_{next_status.value}",
        entity_type="maintenance_ticket",
        entity_id=ticket.id,
        payload={
            "step": next_status.value,
            "progress_pct": ticket.progress_pct,
            "room_code": room.code,
            "room_status": room.status.value,
            "room_restored": room_restored,
            "final_cost": (
                str(ticket.final_cost)
                if ticket.final_cost is not None
                else None
            ),
            "note": body.note,
        },
    )
    if next_status in (MaintenanceStatus.RESOLU, MaintenanceStatus.CLOTURE):
        await create_user_notifications(
            db,
            user_ids=[ticket.reporter_id],
            title=f"Intervention {next_status.value} — {ticket.ticket_number}",
            body=f"La salle {room.code} est maintenant au statut {room.status.value}.",
            metadata={
                "entity_type": "maintenance_ticket",
                "entity_id": str(ticket.id),
                "room_code": room.code,
            },
        )
    await db.commit()
    await db.refresh(ticket)
    if room_restored:
        await bump_rooms_cache_version()
        await publish_calendar_event(
            event_type="room.maintenance_changed",
            entity_id=room.id,
            room_id=room.id,
            payload={"code": room.code, "status": room.status.value},
        )
    timeline = await _build_timeline(db, ticket)
    return _to_ticket_out(
        ticket,
        include_costs=True,
        room_code=room.code,
        timeline=timeline,
    )


@router.post("/tickets/{ticket_id}/budget-check", response_model=BudgetCheckResponse)
async def check_r7_budget(
    ticket_id: uuid.UUID,
    body: BudgetCheckRequest,
    current_user: User = Depends(
        require_roles(UserRole.A3, UserRole.N1, UserRole.N2, UserRole.N3)
    ),
    db: AsyncSession = Depends(get_db),
) -> BudgetCheckResponse:
    ticket = (
        await db.execute(
            select(MaintenanceTicket)
            .where(MaintenanceTicket.id == ticket_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "TICKET_NOT_FOUND", "message": "Ticket introuvable."},
        )

    effective_quote = (
        body.quote_amount
        if body.quote_amount is not None
        else ticket.quote_amount
    )
    if effective_quote is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "QUOTE_REQUIRED",
                "message": "Un montant de devis (quote_amount) est requis.",
            },
        )

    limit_dzd = Decimal(os.getenv("R7_AUTO_APPROVE_LIMIT_DZD", "500000"))
    ticket.quote_amount = effective_quote
    if effective_quote <= limit_dzd:
        ticket.r7_budget_status = R7BudgetStatus.APPROVED
        approved = True
        reason = (
            f"Crédit disponible — imputation directe chapitre entretien R7 MGx "
            f"(<= {limit_dzd} DZD)."
        )
    else:
        ticket.r7_budget_status = R7BudgetStatus.REJECTED
        approved = False
        reason = (
            f"Dépassement du plafond R7 MGx ({limit_dzd} DZD) — "
            "validation commission des marchés Rectorat (N3) requise."
        )

    r7_ref = f"R7-MGX-{ticket.ticket_number}"
    await write_audit_log(
        db,
        actor_id=current_user.id,
        action="maintenance.r7_budget_checked",
        entity_type="maintenance_ticket",
        entity_id=ticket.id,
        payload={
            "quote_amount": str(effective_quote),
            "r7_budget_status": ticket.r7_budget_status.value,
            "r7_reference": r7_ref,
        },
    )
    await db.commit()
    return BudgetCheckResponse(
        ticket_id=ticket.id,
        quote_amount=effective_quote,
        r7_budget_status=ticket.r7_budget_status,
        approved=approved,
        r7_reference=r7_ref,
        reason=reason,
    )


class AdvanceClockRequest(BaseModel):
    hours: int = Field(ge=0, le=720)


class AdvanceClockResponse(BaseModel):
    effective_now: datetime
    total_offset_hours: int
    escalated_level_1: list[str]
    escalated_level_2: list[str]
    pending_48h_reminders_sent: int
    emails_dispatched: int


@router.post("/advance-clock", response_model=AdvanceClockResponse)
async def advance_simulated_clock(
    body: AdvanceClockRequest,
    current_user: User = Depends(
        require_roles(UserRole.A3, UserRole.N2, UserRole.N3, UserRole.ADMIN)
    ),
    db: AsyncSession = Depends(get_db),
) -> AdvanceClockResponse:
    total_offset = await increment_clock_offset_hours(body.hours)
    now_eff = await get_effective_now()

    a3_maint_users = list(
        (
            await db.execute(
                select(User).where(
                    and_(
                        User.is_active.is_(True),
                        User.role == UserRole.A3,
                    )
                )
            )
        )
        .scalars()
        .all()
    )
    a3_maint_ids = [u.id for u in a3_maint_users]
    a3_maint_emails = [
        u.email
        for u in a3_maint_users
        if u.sub_role == UserSubRole.RESPONSABLE_MAINTENANCE
    ] or [u.email for u in a3_maint_users]

    n2_users = list(
        (
            await db.execute(
                select(User).where(
                    and_(User.is_active.is_(True), User.role == UserRole.N2)
                )
            )
        )
        .scalars()
        .all()
    )
    n2_ids = [u.id for u in n2_users]
    n2_emails = [u.email for u in n2_users]

    open_tickets = list(
        (
            await db.execute(
                select(MaintenanceTicket)
                .where(
                    MaintenanceTicket.status.notin_(
                        [MaintenanceStatus.RESOLU, MaintenanceStatus.CLOTURE]
                    )
                )
                .with_for_update()
            )
        )
        .scalars()
        .all()
    )

    escalated_l1: list[str] = []
    escalated_l2: list[str] = []
    emails_dispatched = 0

    for ticket in open_tickets:
        sla_delta = ticket.due_at - ticket.created_at
        if sla_delta.total_seconds() <= 0:
            sla_delta = timedelta(hours=24)
        l2_threshold = ticket.created_at + sla_delta * 2

        if now_eff > l2_threshold and ticket.escalation_level < 2:
            ticket.escalation_level = 2
            escalated_l2.append(ticket.ticket_number)
            if n2_ids:
                await create_user_notifications(
                    db,
                    user_ids=n2_ids,
                    title=f"[RG-13 Niveau 2] Ticket critique en retard {ticket.ticket_number}",
                    body=f"Le ticket {ticket.ticket_number} dépasse 2x son délai SLA (échéance {ticket.due_at.isoformat()}).",
                    metadata={
                        "entity_type": "maintenance_ticket",
                        "entity_id": str(ticket.id),
                        "escalation_level": 2,
                        "rule_code": "RG-13",
                    },
                )
            await write_audit_log(
                db,
                actor_id=current_user.id,
                action="maintenance.escalated_l2",
                entity_type="maintenance_ticket",
                entity_id=ticket.id,
                payload={"ticket_number": ticket.ticket_number, "rule_code": "RG-13"},
            )
            emails_dispatched += await send_smtp_email(
                n2_emails,
                f"[UBMAsys][RG-13 Niveau 2] Escalade Direction {ticket.ticket_number}",
                f"Le ticket {ticket.ticket_number} a dépassé 2x le délai SLA ({ticket.due_at.isoformat()}).",
            )
        elif now_eff > ticket.due_at and ticket.escalation_level == 0:
            ticket.escalation_level = 1
            escalated_l1.append(ticket.ticket_number)
            if a3_maint_ids:
                await create_user_notifications(
                    db,
                    user_ids=a3_maint_ids,
                    title=f"[RG-13 Niveau 1] Ticket en retard {ticket.ticket_number}",
                    body=f"Le ticket {ticket.ticket_number} a dépassé son échéance SLA ({ticket.due_at.isoformat()}).",
                    metadata={
                        "entity_type": "maintenance_ticket",
                        "entity_id": str(ticket.id),
                        "escalation_level": 1,
                        "rule_code": "RG-13",
                    },
                )
            await write_audit_log(
                db,
                actor_id=current_user.id,
                action="maintenance.escalated_l1",
                entity_type="maintenance_ticket",
                entity_id=ticket.id,
                payload={"ticket_number": ticket.ticket_number, "rule_code": "RG-13"},
            )
            emails_dispatched += await send_smtp_email(
                a3_maint_emails,
                f"[UBMAsys][RG-13 Niveau 1] Ticket en retard {ticket.ticket_number}",
                f"Le ticket {ticket.ticket_number} a dépassé son échéance SLA ({ticket.due_at.isoformat()}).",
            )

    pending_48h = list(
        (
            await db.execute(
                select(Reservation)
                .where(
                    and_(
                        Reservation.status == ReservationStatus.DEMANDEE,
                        Reservation.reminder_48h_sent.is_(False),
                        Reservation.created_at <= now_eff - timedelta(hours=48),
                    )
                )
                .with_for_update()
            )
        )
        .scalars()
        .all()
    )
    approver_users = list(
        (
            await db.execute(
                select(User).where(
                    and_(
                        User.is_active.is_(True),
                        User.role.in_([UserRole.A3, UserRole.N2]),
                    )
                )
            )
        )
        .scalars()
        .all()
    )
    approver_ids = [u.id for u in approver_users]
    approver_emails = [
        u.email
        for u in approver_users
        if u.role == UserRole.N2 or u.sub_role == UserSubRole.GESTIONNAIRE_SALLES
    ] or n2_emails

    reminders_sent = 0
    for res in pending_48h:
        res.reminder_48h_sent = True
        reminders_sent += 1
        if approver_ids:
            await create_user_notifications(
                db,
                user_ids=approver_ids,
                title="Rappel 48h — Demande de réservation en attente",
                body=f"La demande {res.id} ({res.motif}) attend validation depuis plus de 48h.",
                metadata={
                    "entity_type": "reservation",
                    "entity_id": str(res.id),
                    "rule_code": "RG-10",
                },
            )
        await write_audit_log(
            db,
            actor_id=current_user.id,
            action="reservation.pending_48h_reminded",
            entity_type="reservation",
            entity_id=res.id,
            payload={"rule_code": "RG-10"},
        )
        emails_dispatched += await send_smtp_email(
            approver_emails,
            "[UBMAsys][RG-10] Rappel 48h — Demande en attente de validation",
            f"La demande {res.id} ({res.motif}) est en attente depuis plus de 48h.",
        )

    await db.commit()
    return AdvanceClockResponse(
        effective_now=now_eff,
        total_offset_hours=total_offset,
        escalated_level_1=escalated_l1,
        escalated_level_2=escalated_l2,
        pending_48h_reminders_sent=reminders_sent,
        emails_dispatched=emails_dispatched,
    )


@router.get("/preventive", response_model=PreventiveListResponse)
async def list_preventive_contracts(
    current_user: User = Depends(
        require_roles(UserRole.A3, UserRole.N1, UserRole.N2, UserRole.N3)
    ),
    db: AsyncSession = Depends(get_db),
) -> PreventiveListResponse:
    rows = (
        (
            await db.execute(
                select(PreventiveContract).order_by(
                    PreventiveContract.next_due_date.asc()
                )
            )
        )
        .scalars()
        .all()
    )
    today = date.today()
    items: list[PreventiveContractOut] = []
    due_count = 0
    for c in rows:
        days_left = (c.next_due_date - today).days
        is_due = days_left <= 7
        if is_due:
            due_count += 1
        items.append(
            PreventiveContractOut(
                id=c.id,
                provider_name=c.provider_name,
                subject=c.subject,
                frequency_days=c.frequency_days,
                covered_room_ids=c.covered_room_ids,
                last_check_date=c.last_check_date,
                next_due_date=c.next_due_date,
                days_until_due=days_left,
                due_within_7_days=is_due,
            )
        )
    return PreventiveListResponse(
        items=items, due_within_7_days_count=due_count
    )


@router.post(
    "/preventive",
    response_model=PreventiveContractOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_preventive_contract(
    body: PreventiveContractCreateRequest,
    current_user: User = Depends(
        require_roles(UserRole.A3, UserRole.N1, UserRole.N2, UserRole.N3)
    ),
    db: AsyncSession = Depends(get_db),
) -> PreventiveContractOut:
    today = date.today()
    next_due = body.next_due_date or (
        (body.last_check_date or today) + timedelta(days=body.frequency_days)
    )
    contract = PreventiveContract(
        provider_name=body.provider_name.strip(),
        subject=body.subject.strip(),
        frequency_days=body.frequency_days,
        covered_room_ids=[str(rid) for rid in body.covered_room_ids],
        last_check_date=body.last_check_date,
        next_due_date=next_due,
    )
    db.add(contract)
    await db.flush()
    await write_audit_log(
        db,
        actor_id=current_user.id,
        action="maintenance.preventive_created",
        entity_type="preventive_contract",
        entity_id=contract.id,
        payload={
            "provider_name": contract.provider_name,
            "next_due_date": next_due.isoformat(),
        },
    )
    await db.commit()
    await db.refresh(contract)
    days_left = (contract.next_due_date - today).days
    return PreventiveContractOut(
        id=contract.id,
        provider_name=contract.provider_name,
        subject=contract.subject,
        frequency_days=contract.frequency_days,
        covered_room_ids=contract.covered_room_ids,
        last_check_date=contract.last_check_date,
        next_due_date=contract.next_due_date,
        days_until_due=days_left,
        due_within_7_days=days_left <= 7,
    )
