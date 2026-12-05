from datetime import date, datetime, timedelta
from typing import Optional
import uuid
from fastapi import HTTPException, status
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.security import write_audit_log
from app.models import (
    AcademicCalendar,
    AcademicEventType,
    AttributionStatus,
    MaintenanceUrgency,
    PriorityRule,
    PropertyUnit,
    ReservationSource,
    ReservationUsageType,
    Room,
    RoomAttribution,
    RoomOwnerScope,
    RoomSpaceType,
    User,
    UserRole,
)
from app.services.clock import to_algiers

WEEKDAY_KEYS = {
    0: "mon",
    1: "tue",
    2: "wed",
    3: "thu",
    4: "fri",
    5: "sat",
    6: "sun",
}

DEFAULT_OPENING_HOURS = {
    "sun": {"open": "07:30", "close": "18:30"},
    "mon": {"open": "07:30", "close": "18:30"},
    "tue": {"open": "07:30", "close": "18:30"},
    "wed": {"open": "07:30", "close": "18:30"},
    "thu": {"open": "07:30", "close": "18:30"},
    "fri": None,
    "sat": None,
    "ramadan_override": {"open": "08:30", "close": "16:30"},
}

NORMAL_PERIOD_RANKS = {
    ReservationUsageType.COURS_REGULIER: 1,
    ReservationUsageType.EXAMEN: 2,
    ReservationUsageType.MANIFESTATION: 3,
    ReservationUsageType.EVENEMENT: 3,
    ReservationUsageType.SOUTENANCE: 4,
    ReservationUsageType.REUNION: 5,
    ReservationUsageType.USAGE_LIBRE: 5,
}

EXAM_PERIOD_RANKS = {
    ReservationUsageType.EXAMEN: 1,
    ReservationUsageType.COURS_REGULIER: 2,
    ReservationUsageType.MANIFESTATION: 3,
    ReservationUsageType.EVENEMENT: 3,
    ReservationUsageType.SOUTENANCE: 4,
    ReservationUsageType.REUNION: 5,
    ReservationUsageType.USAGE_LIBRE: 5,
}


def compute_ticket_due_at(
    urgency: MaintenanceUrgency, base_time: datetime
) -> datetime:
    if urgency in (MaintenanceUrgency.URGENT, MaintenanceUrgency.CRITIQUE):
        return base_time + timedelta(hours=24)
    if urgency in (MaintenanceUrgency.IMPORTANT, MaintenanceUrgency.HAUTE):
        return base_time + timedelta(hours=72)
    return base_time + timedelta(days=7)


async def validate_rg09_student_forbidden(
    db: AsyncSession, actor: User
) -> None:
    if actor.role == UserRole.A1:
        await write_audit_log(
            db,
            actor_id=actor.id,
            action="reservation.denied_rg09",
            entity_type="user",
            entity_id=actor.id,
            payload={"role": actor.role.value, "rule_code": "RG-09"},
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "STUDENT_BOOKING_FORBIDDEN",
                "rule_code": "RG-09",
                "message": "RG-09 : Les étudiants (A1) disposent d'un accès en consultation uniquement et ne peuvent pas soumettre de réservation.",
            },
        )


def validate_rg01_rectorat_scope(
    room: Room, actor: User, source: ReservationSource
) -> None:
    if room.owner_scope == RoomOwnerScope.RECTORAT:
        if actor.role not in (UserRole.N3, UserRole.ADMIN) and source != ReservationSource.R6:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "RECTORAT_SCOPE_REQUIRED",
                    "rule_code": "RG-01",
                    "message": "RG-01 : Cette salle relève du Rectorat (N3). Accès direct refusé.",
                },
            )


def _semester_for_date(d: date) -> str:
    if d.month >= 9 or d.month <= 1:
        year = d.year if d.month >= 9 else d.year - 1
        return f"{year}-S1"
    return f"{d.year}-S2"


async def validate_rg02_department_attribution(
    db: AsyncSession,
    *,
    room: Room,
    actor: User,
    start_time: datetime,
    end_time: datetime,
) -> None:
    if actor.role != UserRole.N1 or actor.department_id is None:
        return
    local_start = to_algiers(start_time)
    local_end = to_algiers(end_time)
    semester = _semester_for_date(local_start.date())
    attr = (
        await db.execute(
            select(RoomAttribution).where(
                and_(
                    RoomAttribution.room_id == room.id,
                    RoomAttribution.semester == semester,
                    RoomAttribution.status == AttributionStatus.PUBLIEE,
                )
            )
        )
    ).scalar_one_or_none()
    if attr is None:
        return
    if attr.department_id is not None:
        if attr.department_id != actor.department_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "DEPARTMENT_ATTRIBUTION_MISMATCH",
                    "rule_code": "RG-02",
                    "message": "RG-02 : Salle attribuée à un autre département pour ce semestre.",
                },
            )
        return
    if attr.shared_slots:
        day_key = WEEKDAY_KEYS[local_start.weekday()]
        req_start = local_start.strftime("%H:%M")
        req_end = local_end.strftime("%H:%M")
        dept_str = str(actor.department_id)
        allowed = any(
            slot.get("department_id") == dept_str
            and slot.get("day") == day_key
            and slot.get("start", "00:00") <= req_start
            and req_end <= slot.get("end", "23:59")
            for slot in attr.shared_slots
        )
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "DEPARTMENT_ATTRIBUTION_MISMATCH",
                    "rule_code": "RG-02",
                    "message": "RG-02 : Créneau hors plage partagée attribuée à votre département.",
                },
            )


async def get_holiday_for_date(
    db: AsyncSession, target_date: date
) -> Optional[AcademicCalendar]:
    return (
        await db.execute(
            select(AcademicCalendar).where(
                and_(
                    AcademicCalendar.start_date <= target_date,
                    AcademicCalendar.end_date >= target_date,
                    AcademicCalendar.event_type.in_(
                        [AcademicEventType.JOUR_FERIE, AcademicEventType.VACANCES]
                    ),
                )
            )
        )
    ).scalars().first()


async def is_ramadan_date(db: AsyncSession, target_date: date) -> bool:
    row = (
        await db.execute(
            select(AcademicCalendar.id).where(
                and_(
                    AcademicCalendar.start_date <= target_date,
                    AcademicCalendar.end_date >= target_date,
                    AcademicCalendar.event_type == AcademicEventType.RAMADAN,
                )
            )
        )
    ).scalar_one_or_none()
    return row is not None


async def is_exam_period_date(db: AsyncSession, target_date: date) -> bool:
    row = (
        await db.execute(
            select(AcademicCalendar.id).where(
                and_(
                    AcademicCalendar.start_date <= target_date,
                    AcademicCalendar.end_date >= target_date,
                    AcademicCalendar.event_type == AcademicEventType.PERIODE_EXAMENS,
                )
            )
        )
    ).scalar_one_or_none()
    return row is not None


async def validate_rg04_academic_calendar(
    db: AsyncSession,
    *,
    start_time: datetime,
    actor: User,
    override_calendar: bool,
) -> None:
    local_date = to_algiers(start_time).date()
    holiday = await get_holiday_for_date(db, local_date)
    if holiday is not None:
        if override_calendar and actor.role in (
            UserRole.N2,
            UserRole.N3,
            UserRole.ADMIN,
        ):
            return
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "ACADEMIC_HOLIDAY_OR_VACATION",
                "rule_code": "RG-04",
                "message": f"RG-04 : Réservation impossible un jour férié ou période de vacances ({holiday.label}).",
            },
        )


async def validate_rg05_opening_hours(
    db: AsyncSession,
    *,
    building: PropertyUnit,
    start_time: datetime,
    end_time: datetime,
) -> Optional[str]:
    local_start = to_algiers(start_time)
    local_end = to_algiers(end_time)
    if local_start.date() != local_end.date():
        return "RG-05 : La réservation doit tenir sur une seule journée ouvrable (Dim–Jeu 07:30–18:30)."

    hours_cfg = building.opening_hours or DEFAULT_OPENING_HOURS
    day_key = WEEKDAY_KEYS[local_start.weekday()]
    window = hours_cfg.get(day_key)
    if window is None:
        return "RG-05 : Établissement fermé le vendredi et le samedi (ouverture Dim–Jeu 07:30–18:30)."

    if await is_ramadan_date(db, local_start.date()):
        ramadan_win = hours_cfg.get("ramadan_override")
        if isinstance(ramadan_win, dict):
            window = ramadan_win

    open_str = window.get("open", "07:30")
    close_str = window.get("close", "18:30")
    req_start = local_start.strftime("%H:%M")
    req_end = local_end.strftime("%H:%M")
    if req_start < open_str or req_end > close_str:
        return f"RG-05 : Créneau hors horaires d'ouverture ({open_str}–{close_str}, Dim–Jeu)."
    return None


def is_space_type_compatible(
    room: Room, activity_mode: Optional[str]
) -> bool:
    if not activity_mode:
        return True
    mode = activity_mode.upper().strip()
    if mode == "CM":
        return (
            room.space_type == RoomSpaceType.AMPHITHEATRE
            or room.nominal_capacity >= 80
        )
    if mode == "TD":
        return room.space_type in (
            RoomSpaceType.TD,
            RoomSpaceType.AMPHITHEATRE,
        )
    if mode == "TP":
        return room.space_type in (
            RoomSpaceType.TP,
            RoomSpaceType.LABO_PEDAGOGIQUE,
        )
    if mode == "VISIO":
        return room.space_type == RoomSpaceType.VISIOCONFERENCE
    return True


def validate_rg07_capacity(
    room: Room,
    *,
    usage_type: ReservationUsageType,
    activity_mode: Optional[str],
    headcount: int,
) -> None:
    is_exam = usage_type == ReservationUsageType.EXAMEN or (
        activity_mode is not None and activity_mode.upper() == "EXAMEN"
    )
    if is_exam:
        if headcount > room.exam_capacity:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "code": "EXAM_CAPACITY_EXCEEDED",
                    "rule_code": "RG-07",
                    "message": (
                        f"RG-07 : Effectif ({headcount}) supérieur à la capacité examen "
                        f"({room.exam_capacity} places, 50% du nominal)."
                    ),
                },
            )
    elif headcount > room.max_capacity:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "CAPACITY_EXCEEDED",
                "rule_code": "RG-07",
                "message": f"RG-07 : Effectif ({headcount}) supérieur à la capacité maximale ({room.max_capacity}).",
            },
        )


async def get_effective_priority_rank(
    db: AsyncSession,
    *,
    usage_type: ReservationUsageType,
    start_time: datetime,
) -> tuple[int, bool]:
    local_date = to_algiers(start_time).date()
    exam_period = await is_exam_period_date(db, local_date)
    rule = (
        await db.execute(
            select(PriorityRule).where(PriorityRule.usage_type == usage_type)
        )
    ).scalar_one_or_none()
    auto_approve = bool(rule.auto_approve) if rule is not None else False
    if exam_period:
        return EXAM_PERIOD_RANKS.get(usage_type, 5), auto_approve
    if usage_type in NORMAL_PERIOD_RANKS:
        return NORMAL_PERIOD_RANKS[usage_type], auto_approve
    return (rule.rank if rule is not None else 5), auto_approve


def validate_rg10_advance_window(
    *,
    start_time: datetime,
    source: ReservationSource,
    actor: User,
    now_eff: datetime,
    override_advance_window: bool = False,
) -> None:
    if source != ReservationSource.UI:
        return
    if override_advance_window and actor.role in (
        UserRole.N2,
        UserRole.N3,
        UserRole.ADMIN,
    ):
        return
    min_start = now_eff + timedelta(hours=24)
    max_start = now_eff + timedelta(days=90)
    if start_time < min_start or start_time > max_start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "ADVANCE_WINDOW_VIOLATION",
                "rule_code": "RG-10",
                "message": "RG-10 : Les réservations UI doivent être soumises entre 24 heures et 90 jours à l'avance.",
            },
        )


async def validate_rg03_decision_authority(
    db: AsyncSession,
    *,
    room: Room,
    actor: User,
    start_time: datetime,
    action: str,
) -> None:
    if action == "cancel":
        return
    if actor.role == UserRole.ADMIN:
        return
    if room.owner_scope == RoomOwnerScope.RECTORAT:
        if actor.role != UserRole.N3:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "RG03_RECTORAT_VALIDATION_REQUIRED",
                    "rule_code": "RG-03",
                    "message": "RG-03 : La validation des salles centrales du Rectorat est réservée à N3.",
                },
            )
        return

    local_date = to_algiers(start_time).date()
    semester = _semester_for_date(local_date)
    attr = (
        await db.execute(
            select(RoomAttribution).where(
                and_(
                    RoomAttribution.room_id == room.id,
                    RoomAttribution.semester == semester,
                    RoomAttribution.status == AttributionStatus.PUBLIEE,
                )
            )
        )
    ).scalar_one_or_none()

    if actor.role == UserRole.N2:
        return

    if attr is not None:
        if attr.department_id is not None:
            if (
                actor.role == UserRole.N1
                and actor.department_id == attr.department_id
            ):
                return
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "RG03_DEPARTMENT_VALIDATOR_REQUIRED",
                    "rule_code": "RG-03",
                    "message": "RG-03 : Cette salle attribuée doit être validée par le chef du département attributaire (N1) ou N2.",
                },
            )
        if attr.shared_slots:
            dept_str = str(actor.department_id) if actor.department_id else ""
            if actor.role == UserRole.N1 and any(
                s.get("department_id") == dept_str for s in attr.shared_slots
            ):
                return
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "RG03_SHARED_AMPHI_VALIDATOR_REQUIRED",
                    "rule_code": "RG-03",
                    "message": "RG-03 : Cet amphi partagé relève des départements attributaires (N1) ou de la faculté (N2).",
                },
            )

    if actor.role == UserRole.A3:
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={
            "code": "RG03_FACULTY_MANAGER_REQUIRED",
            "rule_code": "RG-03",
            "message": "RG-03 : Une salle de faculté non attribuée doit être validée par le gestionnaire de salles (A3) ou N2.",
        },
    )


async def validate_at02_shared_amphi_slot(
    db: AsyncSession,
    *,
    room: Room,
    department_id: uuid.UUID,
    start_time: datetime,
    end_time: datetime,
    semester: Optional[str] = None,
) -> Optional[str]:
    local_start = to_algiers(start_time)
    local_end = to_algiers(end_time)
    eff_semester = semester or _semester_for_date(local_start.date())
    attr = (
        await db.execute(
            select(RoomAttribution).where(
                and_(
                    RoomAttribution.room_id == room.id,
                    RoomAttribution.semester == eff_semester,
                    RoomAttribution.status == AttributionStatus.PUBLIEE,
                )
            )
        )
    ).scalar_one_or_none()
    if attr is None:
        return None
    if attr.department_id is not None:
        if attr.department_id != department_id:
            return "AT-01 / RG-02 : Salle attribuée à un autre département pour ce semestre."
        return None
    if attr.shared_slots:
        day_key = WEEKDAY_KEYS[local_start.weekday()]
        req_start = local_start.strftime("%H:%M")
        req_end = local_end.strftime("%H:%M")
        dept_str = str(department_id)
        allowed = any(
            slot.get("department_id") == dept_str
            and slot.get("day") == day_key
            and slot.get("start", "00:00") <= req_start
            and req_end <= slot.get("end", "23:59")
            for slot in attr.shared_slots
        )
        if not allowed:
            return f"AT-02 : Créneau ({day_key} {req_start}-{req_end}) réservé à un autre département sur cet amphi partagé."
    return None
