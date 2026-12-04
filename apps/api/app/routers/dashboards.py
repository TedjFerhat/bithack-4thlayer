from datetime import timedelta
from decimal import Decimal
from typing import Any
import uuid
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.security import get_current_user
from app.db import get_db
from app.models import (
    ArbitrageProposal,
    ArbitrageStatus,
    AttributionStatus,
    InventoryCondition,
    InventoryItem,
    MaintenanceStatus,
    MaintenanceTicket,
    PropertyUnit,
    PropertyUnitType,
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
from app.services.clock import get_effective_now
from app.services.rules_v2 import is_exam_period_date

router = APIRouter(
    prefix="/api/v1/dashboards",
    tags=["M9 · Tableaux de Bord Rôles (TB-01..TB-04)"],
)


class DashboardSummaryResponse(BaseModel):
    dashboard_code: str
    role: UserRole
    sub_role: str | None = None
    effective_now: str
    metrics: dict[str, Any]


@router.get("/summary", response_model=DashboardSummaryResponse)
async def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DashboardSummaryResponse:
    now_eff = await get_effective_now()
    rooms = list((await db.execute(select(Room))).scalars().all())
    units = list((await db.execute(select(PropertyUnit))).scalars().all())
    unit_by_id = {u.id: u for u in units}
    reservations = list(
        (
            await db.execute(
                select(Reservation).where(
                    Reservation.status.in_(
                        [
                            ReservationStatus.CONFIRMEE,
                            ReservationStatus.DEMANDEE,
                            ReservationStatus.EN_ARBITRAGE,
                        ]
                    )
                )
            )
        )
        .scalars()
        .all()
    )
    tickets = list((await db.execute(select(MaintenanceTicket))).scalars().all())
    open_tickets = [
        t
        for t in tickets
        if t.status not in (MaintenanceStatus.RESOLU, MaintenanceStatus.CLOTURE)
    ]

    if current_user.role == UserRole.N1:
        dept_id = current_user.department_id or current_user.unit_id
        attrs = list(
            (
                await db.execute(
                    select(RoomAttribution).where(
                        RoomAttribution.status == AttributionStatus.PUBLIEE
                    )
                )
            )
            .scalars()
            .all()
        )
        dept_room_ids: set[uuid.UUID] = set()
        exclusive_count = 0
        shared_count = 0
        dept_str = str(dept_id) if dept_id else ""
        for a in attrs:
            if dept_id and a.department_id == dept_id:
                dept_room_ids.add(a.room_id)
                exclusive_count += 1
            elif dept_id and any(
                s.get("department_id") == dept_str for s in (a.shared_slots or [])
            ):
                dept_room_ids.add(a.room_id)
                shared_count += 1

        dept_confirmed = [
            r
            for r in reservations
            if r.room_id in dept_room_ids
            and r.status == ReservationStatus.CONFIRMEE
        ]
        reserved_h = sum(
            (r.end_time - r.start_time).total_seconds() / 3600.0
            for r in dept_confirmed
        )
        real_h = sum(
            (r.end_time - r.start_time).total_seconds() / 3600.0
            for r in dept_confirmed
            if not (
                (r.source == ReservationSource.R2 and r.attendance_opened is False)
                or r.usage_status == ReservationUsageStatus.NON
            )
        )
        pending_count = sum(
            1
            for r in reservations
            if r.room_id in dept_room_ids
            and r.status == ReservationStatus.DEMANDEE
        )
        upcoming_exams = sum(
            1
            for r in dept_confirmed
            if r.usage_type == ReservationUsageType.EXAMEN
            and r.end_time >= now_eff
        )
        dept_tickets = sum(
            1 for t in open_tickets if t.room_id in dept_room_ids
        )
        return DashboardSummaryResponse(
            dashboard_code="TB-01",
            role=current_user.role,
            sub_role=current_user.sub_role.value
            if current_user.sub_role
            else None,
            effective_now=now_eff.isoformat(),
            metrics={
                "department_id": str(dept_id) if dept_id else None,
                "attributed_rooms_count": len(dept_room_ids),
                "exclusive_rooms_count": exclusive_count,
                "shared_rooms_count": shared_count,
                "reserved_hours": round(reserved_h, 2),
                "real_occupied_hours": round(real_h, 2),
                "pending_reservations_count": pending_count,
                "upcoming_exams_count": upcoming_exams,
                "active_tickets_count": dept_tickets,
            },
        )

    if current_user.role == UserRole.A3:
        overdue = [
            {
                "ticket_number": t.ticket_number,
                "room_id": str(t.room_id),
                "due_at": t.due_at.isoformat(),
                "escalation_level": t.escalation_level,
                "is_blocking": t.is_blocking,
            }
            for t in sorted(open_tickets, key=lambda x: x.due_at)
            if now_eff > t.due_at
        ]
        recurring = [
            t.ticket_number for t in open_tickets if t.is_recurring_alert
        ]
        blocking_rooms = sum(
            1 for r in rooms if r.status == RoomStatus.MAINTENANCE
        )
        pending_48h = sum(
            1
            for r in reservations
            if r.status == ReservationStatus.DEMANDEE
            and r.created_at <= now_eff - timedelta(hours=48)
        )
        hors_service_items = len(
            (
                await db.execute(
                    select(InventoryItem.id).where(
                        InventoryItem.condition
                        == InventoryCondition.HORS_SERVICE
                    )
                )
            )
            .scalars()
            .all()
        )
        return DashboardSummaryResponse(
            dashboard_code="TB-02",
            role=current_user.role,
            sub_role=current_user.sub_role.value
            if current_user.sub_role
            else None,
            effective_now=now_eff.isoformat(),
            metrics={
                "overdue_tickets": overdue,
                "overdue_tickets_count": len(overdue),
                "recurring_fault_tickets": recurring,
                "blocking_maintenance_rooms_count": blocking_rooms,
                "pending_48h_validation_count": pending_48h,
                "hors_service_inventory_count": hors_service_items,
            },
        )

    if current_user.role == UserRole.N2:
        faculty_id = current_user.faculty_id or current_user.unit_id
        faculty_buildings = [
            u
            for u in units
            if u.parent_id == faculty_id
            and u.type in (PropertyUnitType.BATIMENT, PropertyUnitType.BLOC)
        ]
        block_stats = []
        for b in faculty_buildings:
            b_room_ids = {r.id for r in rooms if r.building_id == b.id}
            b_conf = [
                r
                for r in reservations
                if r.room_id in b_room_ids
                and r.status == ReservationStatus.CONFIRMEE
            ]
            res_h = sum(
                (r.end_time - r.start_time).total_seconds() / 3600.0
                for r in b_conf
            )
            real_h = sum(
                (r.end_time - r.start_time).total_seconds() / 3600.0
                for r in b_conf
                if not (
                    (
                        r.source == ReservationSource.R2
                        and r.attendance_opened is False
                    )
                    or r.usage_status == ReservationUsageStatus.NON
                )
            )
            block_stats.append(
                {
                    "building_code": b.code,
                    "building_name": b.name,
                    "rooms_count": len(b_room_ids),
                    "reserved_hours": round(res_h, 2),
                    "real_occupied_hours": round(real_h, 2),
                }
            )
        pending_arbitrage = len(
            (
                await db.execute(
                    select(ArbitrageProposal.id).where(
                        ArbitrageProposal.status == ArbitrageStatus.PENDING
                    )
                )
            )
            .scalars()
            .all()
        )
        l2_tickets = sum(1 for t in open_tickets if t.escalation_level >= 2)
        total_spend = sum(
            (t.final_cost or t.quote_amount or Decimal("0")) for t in tickets
        )
        return DashboardSummaryResponse(
            dashboard_code="TB-03",
            role=current_user.role,
            effective_now=now_eff.isoformat(),
            metrics={
                "faculty_id": str(faculty_id) if faculty_id else None,
                "blocks": block_stats,
                "pending_arbitrage_count": pending_arbitrage,
                "level_2_escalated_tickets_count": l2_tickets,
                "maintenance_spend_dzd": float(total_spend),
            },
        )

    if current_user.role in (UserRole.N3, UserRole.ADMIN):
        faculties = [u for u in units if u.type == PropertyUnitType.FACULTE]
        faculty_rollup = []
        for fac in faculties:
            child_ids = {u.id for u in units if u.parent_id == fac.id}
            fac_rooms = [
                r
                for r in rooms
                if r.building_id in child_ids or r.unit_id == fac.id
            ]
            faculty_rollup.append(
                {
                    "faculty_code": fac.code,
                    "faculty_name": fac.name,
                    "surface_m2": float(fac.surface_m2 or 0),
                    "condition_state": fac.condition_state,
                    "rooms_count": len(fac_rooms),
                }
            )
        rectorat_rooms_count = sum(
            1 for r in rooms if r.owner_scope == RoomOwnerScope.RECTORAT
        )
        inventory_total = len(
            (await db.execute(select(InventoryItem.id))).scalars().all()
        )
        total_maint_cost = sum(
            (t.final_cost or t.quote_amount or Decimal("0")) for t in tickets
        )
        return DashboardSummaryResponse(
            dashboard_code="TB-04",
            role=current_user.role,
            effective_now=now_eff.isoformat(),
            metrics={
                "faculties_count": len(faculties),
                "faculties": faculty_rollup,
                "rectorat_rooms_count": rectorat_rooms_count,
                "total_rooms_count": len(rooms),
                "total_inventory_items": inventory_total,
                "cumulative_maintenance_cost_dzd": float(total_maint_cost),
            },
        )

    exam_mode = await is_exam_period_date(db, now_eff.date())
    free_rooms_now = sum(1 for r in rooms if r.status == RoomStatus.DISPONIBLE)
    own_upcoming = sum(
        1
        for r in reservations
        if r.requester_id == current_user.id and r.end_time >= now_eff
    )
    return DashboardSummaryResponse(
        dashboard_code="TB-PUBLIC",
        role=current_user.role,
        effective_now=now_eff.isoformat(),
        metrics={
            "free_rooms_now": free_rooms_now,
            "academic_period": "periode_examens" if exam_mode else "normal",
            "own_upcoming_sessions": own_upcoming,
        },
    )
