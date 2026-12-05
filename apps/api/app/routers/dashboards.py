from datetime import timedelta
from decimal import Decimal
from typing import Any
import uuid
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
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


class DashboardBlocsResponse(BaseModel):
    role: UserRole
    effective_now: str
    blocs: list[dict[str, Any]]
    shared_amphis: list[dict[str, Any]] = []


def _is_real_used(r: Reservation) -> bool:
    return not (
        (r.source == ReservationSource.R2 and r.attendance_opened is False)
        or r.usage_status == ReservationUsageStatus.NON
    )


def _duration_hours(r: Reservation) -> float:
    return max(0.0, (r.end_time - r.start_time).total_seconds() / 3600.0)


def _compute_bloc_rows(
    buildings: list[PropertyUnit],
    rooms: list[Room],
    confirmed_reservations: list[Reservation],
    tickets: list[MaintenanceTicket],
    inventory_items: list[InventoryItem],
    now_eff: Any,
    allowed_room_ids: set[uuid.UUID] | None = None,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for b in sorted(buildings, key=lambda x: x.code):
        b_rooms = [
            r
            for r in rooms
            if r.building_id == b.id
            and (allowed_room_ids is None or r.id in allowed_room_ids)
        ]
        if allowed_room_ids is not None and not b_rooms:
            continue
        b_room_ids = {r.id for r in b_rooms}
        b_conf = [r for r in confirmed_reservations if r.room_id in b_room_ids]
        res_h = sum(_duration_hours(r) for r in b_conf)
        real_h = sum(_duration_hours(r) for r in b_conf if _is_real_used(r))
        baseline_h = max(1.0, len(b_rooms) * 55.0)
        res_pct = min(100.0, round((res_h / baseline_h) * 100.0, 1))
        real_pct = min(100.0, round((real_h / baseline_h) * 100.0, 1))

        b_tickets = [t for t in tickets if t.room_id in b_room_ids]
        b_open = [
            t
            for t in b_tickets
            if t.status not in (MaintenanceStatus.RESOLU, MaintenanceStatus.CLOTURE)
        ]
        b_overdue = [t for t in b_open if now_eff > t.due_at]
        b_cost = sum(
            (t.final_cost or t.quote_amount or Decimal("0")) for t in b_tickets
        )
        b_inv = sum(1 for item in inventory_items if item.room_id in b_room_ids)

        floor_levels = {r.floor_level for r in b_rooms}
        rows.append(
            {
                "building_id": str(b.id),
                "building_code": b.code,
                "building_name": b.name,
                "surface_m2": float(b.surface_m2 or 0),
                "construction_year": b.construction_year,
                "floors_count": len(floor_levels) if floor_levels else 1,
                "condition_state": b.condition_state or "bon",
                "opening_hours": "07:30–18:30",
                "rooms_count": len(b_rooms),
                "rooms_total": len(b_rooms),
                "rooms_available": sum(
                    1 for r in b_rooms if r.status == RoomStatus.DISPONIBLE
                ),
                "rooms_maintenance": sum(
                    1 for r in b_rooms if r.status == RoomStatus.MAINTENANCE
                ),
                "nominal_capacity_total": sum(r.nominal_capacity for r in b_rooms),
                "exam_capacity_total": sum(r.exam_capacity for r in b_rooms),
                "reserved_hours": round(res_h, 2),
                "real_occupied_hours": round(real_h, 2),
                "reserved_pct": res_pct,
                "real_pct": real_pct,
                "inventory_items_count": b_inv,
                "open_tickets_count": len(b_open),
                "overdue_tickets_count": len(b_overdue),
                "maintenance_cost_dzd": float(b_cost),
            }
        )
    return rows


@router.get("/blocs", response_model=DashboardBlocsResponse)
async def get_dashboard_blocs(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DashboardBlocsResponse:
    now_eff = await get_effective_now()
    rooms = list((await db.execute(select(Room))).scalars().all())
    room_by_id = {r.id: r for r in rooms}
    units = list((await db.execute(select(PropertyUnit))).scalars().all())
    unit_by_id = {u.id: u for u in units}
    confirmed = list(
        (
            await db.execute(
                select(Reservation).where(
                    Reservation.status == ReservationStatus.CONFIRMEE
                )
            )
        )
        .scalars()
        .all()
    )
    tickets = list((await db.execute(select(MaintenanceTicket))).scalars().all())
    inventory_items = list((await db.execute(select(InventoryItem))).scalars().all())

    all_buildings = [
        u
        for u in units
        if u.type in (PropertyUnitType.BATIMENT, PropertyUnitType.BLOC)
    ]

    shared_amphis: list[dict[str, Any]] = []
    allowed_room_ids: set[uuid.UUID] | None = None
    target_buildings = all_buildings

    if current_user.role == UserRole.N1:
        dept_id = current_user.department_id or current_user.unit_id
        dept_str = str(dept_id) if dept_id else ""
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
        allowed_room_ids = set()
        for a in attrs:
            if dept_id and a.department_id == dept_id:
                allowed_room_ids.add(a.room_id)
            elif dept_id and any(
                s.get("department_id") == dept_str for s in (a.shared_slots or [])
            ):
                allowed_room_ids.add(a.room_id)
                rm = room_by_id.get(a.room_id)
                bld = unit_by_id.get(rm.building_id) if rm else None
                shared_amphis.append(
                    {
                        "room_id": str(a.room_id),
                        "room_code": rm.code if rm else "",
                        "room_name": rm.name if rm else "",
                        "building_code": bld.code if bld else "",
                        "slots": [
                            s
                            for s in (a.shared_slots or [])
                            if s.get("department_id") == dept_str
                        ],
                    }
                )
    elif current_user.role == UserRole.N2:
        faculty_id = current_user.faculty_id or current_user.unit_id
        fac_buildings = [u for u in all_buildings if u.parent_id == faculty_id]
        if fac_buildings:
            target_buildings = fac_buildings

    blocs = _compute_bloc_rows(
        buildings=target_buildings,
        rooms=rooms,
        confirmed_reservations=confirmed,
        tickets=tickets,
        inventory_items=inventory_items,
        now_eff=now_eff,
        allowed_room_ids=allowed_room_ids,
    )
    return DashboardBlocsResponse(
        role=current_user.role,
        effective_now=now_eff.isoformat(),
        blocs=blocs,
        shared_amphis=shared_amphis,
    )


@router.get("/summary", response_model=DashboardSummaryResponse)
async def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DashboardSummaryResponse:
    now_eff = await get_effective_now()
    rooms = list((await db.execute(select(Room))).scalars().all())
    room_by_id = {r.id: r for r in rooms}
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
    confirmed_all = [
        r for r in reservations if r.status == ReservationStatus.CONFIRMEE
    ]
    tickets = list((await db.execute(select(MaintenanceTicket))).scalars().all())
    open_tickets = [
        t
        for t in tickets
        if t.status not in (MaintenanceStatus.RESOLU, MaintenanceStatus.CLOTURE)
    ]
    inventory_items = list((await db.execute(select(InventoryItem))).scalars().all())
    all_buildings = [
        u
        for u in units
        if u.type in (PropertyUnitType.BATIMENT, PropertyUnitType.BLOC)
    ]

    if current_user.role == UserRole.N1:
        dept_id = current_user.department_id or current_user.unit_id
        dept_unit = unit_by_id.get(dept_id) if dept_id else None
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
        shared_amphis: list[dict[str, Any]] = []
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
                rm = room_by_id.get(a.room_id)
                bld = unit_by_id.get(rm.building_id) if rm else None
                shared_amphis.append(
                    {
                        "room_id": str(a.room_id),
                        "room_code": rm.code if rm else "",
                        "room_name": rm.name if rm else "",
                        "building_code": bld.code if bld else "",
                        "slots": [
                            s
                            for s in (a.shared_slots or [])
                            if s.get("department_id") == dept_str
                        ],
                    }
                )

        dept_rooms = [r for r in rooms if r.id in dept_room_ids]
        dept_confirmed = [r for r in confirmed_all if r.room_id in dept_room_ids]
        reserved_h = sum(_duration_hours(r) for r in dept_confirmed)
        real_h = sum(
            _duration_hours(r) for r in dept_confirmed if _is_real_used(r)
        )
        baseline_h = max(1.0, len(dept_rooms) * 55.0)
        reserved_pct = min(100.0, round((reserved_h / baseline_h) * 100.0, 1))
        real_pct = min(100.0, round((real_h / baseline_h) * 100.0, 1))
        no_show_gap_pct = (
            round(max(0.0, (reserved_h - real_h) / reserved_h * 100.0), 1)
            if reserved_h > 0
            else 0.0
        )

        r2_unused_count = sum(
            1
            for r in dept_confirmed
            if r.source == ReservationSource.R2 and r.attendance_opened is False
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
        impacted_maint_rooms = sum(
            1 for r in dept_rooms if r.status == RoomStatus.MAINTENANCE
        )
        blocs_breakdown = _compute_bloc_rows(
            buildings=all_buildings,
            rooms=rooms,
            confirmed_reservations=confirmed_all,
            tickets=tickets,
            inventory_items=inventory_items,
            now_eff=now_eff,
            allowed_room_ids=dept_room_ids,
        )

        prog_map: dict[str, dict[str, Any]] = {}
        usage_map: dict[str, dict[str, Any]] = {}
        for r in dept_confirmed:
            hrs = _duration_hours(r)
            real_hrs = hrs if _is_real_used(r) else 0.0
            motif_upper = (r.motif or "").upper()
            if "MIAGE" in motif_upper:
                prog_name = "MIAGE L2"
            elif "DOUBLE" in motif_upper:
                prog_name = "Double Diplomation L2"
            else:
                prog_name = "Tronc Commun / Autre"
            entry = prog_map.setdefault(
                prog_name,
                {"program": prog_name, "sessions": 0, "reserved_hours": 0.0, "real_hours": 0.0},
            )
            entry["sessions"] += 1
            entry["reserved_hours"] = round(entry["reserved_hours"] + hrs, 2)
            entry["real_hours"] = round(entry["real_hours"] + real_hrs, 2)

            u_key = (
                r.activity_mode.upper()
                if r.activity_mode
                else r.usage_type.value
            )
            u_entry = usage_map.setdefault(
                u_key, {"type": u_key, "sessions": 0, "reserved_hours": 0.0, "real_hours": 0.0}
            )
            u_entry["sessions"] += 1
            u_entry["reserved_hours"] = round(u_entry["reserved_hours"] + hrs, 2)
            u_entry["real_hours"] = round(u_entry["real_hours"] + real_hrs, 2)

        return DashboardSummaryResponse(
            dashboard_code="TB-01",
            role=current_user.role,
            sub_role=current_user.sub_role.value
            if current_user.sub_role
            else None,
            effective_now=now_eff.isoformat(),
            metrics={
                "department_id": str(dept_id) if dept_id else None,
                "department_name": dept_unit.name if dept_unit else "Département",
                "attributed_rooms_count": len(dept_room_ids),
                "exclusive_rooms_count": exclusive_count,
                "shared_rooms_count": shared_count,
                "total_nominal_capacity": sum(r.nominal_capacity for r in dept_rooms),
                "total_exam_capacity": sum(r.exam_capacity for r in dept_rooms),
                "reserved_hours": round(reserved_h, 2),
                "real_occupied_hours": round(real_h, 2),
                "reserved_occupancy_pct": reserved_pct,
                "real_occupancy_pct": real_pct,
                "no_show_gap_pct": no_show_gap_pct,
                "r2_unused_sessions_count": r2_unused_count,
                "pending_reservations_count": pending_count,
                "upcoming_exams_count": upcoming_exams,
                "active_tickets_count": dept_tickets,
                "impacted_maintenance_rooms_count": impacted_maint_rooms,
                "blocs_breakdown": blocs_breakdown,
                "shared_amphis": shared_amphis,
                "academic_programs": list(prog_map.values()),
                "usage_breakdown": list(usage_map.values()),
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
        hors_service_items = sum(
            1
            for item in inventory_items
            if item.condition == InventoryCondition.HORS_SERVICE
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
            u for u in all_buildings if u.parent_id == faculty_id
        ]
        if not faculty_buildings:
            faculty_buildings = all_buildings
        fac_building_ids = {b.id for b in faculty_buildings}
        fac_rooms = [r for r in rooms if r.building_id in fac_building_ids]
        fac_room_ids = {r.id for r in fac_rooms}

        fac_confirmed = [r for r in confirmed_all if r.room_id in fac_room_ids]
        total_reserved_h = sum(_duration_hours(r) for r in fac_confirmed)
        total_real_h = sum(
            _duration_hours(r) for r in fac_confirmed if _is_real_used(r)
        )
        baseline_h = max(1.0, len(fac_rooms) * 55.0)
        reserved_occ_pct = min(
            100.0, round((total_reserved_h / baseline_h) * 100.0, 1)
        )
        real_occ_pct = min(
            100.0, round((total_real_h / baseline_h) * 100.0, 1)
        )
        no_show_gap_pct = (
            round(
                max(0.0, (total_reserved_h - total_real_h) / total_reserved_h * 100.0),
                1,
            )
            if total_reserved_h > 0
            else 0.0
        )

        block_stats = _compute_bloc_rows(
            buildings=faculty_buildings,
            rooms=rooms,
            confirmed_reservations=confirmed_all,
            tickets=tickets,
            inventory_items=inventory_items,
            now_eff=now_eff,
        )

        fac_tickets = [t for t in tickets if t.room_id in fac_room_ids]
        fac_open_tickets = [t for t in open_tickets if t.room_id in fac_room_ids]
        fac_overdue_tickets = [
            t for t in fac_open_tickets if now_eff > t.due_at
        ]
        l2_tickets = sum(
            1 for t in fac_open_tickets if t.escalation_level >= 2
        )
        total_spend = sum(
            (t.final_cost or t.quote_amount or Decimal("0")) for t in fac_tickets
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
        attr_by_room = {a.room_id: a for a in attrs}
        depts = [
            u
            for u in units
            if u.type == PropertyUnitType.DEPARTEMENT
            and (faculty_id is None or u.parent_id == faculty_id)
        ]
        dept_comparison: list[dict[str, Any]] = []
        assigned_room_ids: set[uuid.UUID] = set()
        for dept in sorted(depts, key=lambda d: d.name):
            d_rids = {
                r.id
                for r in fac_rooms
                if attr_by_room.get(r.id)
                and attr_by_room[r.id].department_id == dept.id
            }
            assigned_room_ids.update(d_rids)
            d_rooms = [r for r in fac_rooms if r.id in d_rids]
            d_conf = [r for r in fac_confirmed if r.room_id in d_rids]
            d_res_h = sum(_duration_hours(r) for r in d_conf)
            d_real_h = sum(
                _duration_hours(r) for r in d_conf if _is_real_used(r)
            )
            d_base = max(1.0, len(d_rooms) * 55.0)
            dept_comparison.append(
                {
                    "department_id": str(dept.id),
                    "department_code": dept.code,
                    "department_name": dept.name,
                    "attributed_rooms_count": len(d_rooms),
                    "total_seats": sum(r.nominal_capacity for r in d_rooms),
                    "exam_seats": sum(r.exam_capacity for r in d_rooms),
                    "reserved_hours": round(d_res_h, 2),
                    "real_occupied_hours": round(d_real_h, 2),
                    "reserved_pct": min(100.0, round(d_res_h / d_base * 100.0, 1)),
                    "real_pct": min(100.0, round(d_real_h / d_base * 100.0, 1)),
                    "pending_validations_count": sum(
                        1
                        for r in reservations
                        if r.room_id in d_rids
                        and r.status == ReservationStatus.DEMANDEE
                    ),
                    "open_tickets_count": sum(
                        1 for t in fac_open_tickets if t.room_id in d_rids
                    ),
                }
            )
        unassigned_rids = fac_room_ids - assigned_room_ids
        unassigned_rooms = [r for r in fac_rooms if r.id in unassigned_rids]
        unassigned_conf = [r for r in fac_confirmed if r.room_id in unassigned_rids]
        u_res_h = sum(_duration_hours(r) for r in unassigned_conf)
        u_real_h = sum(
            _duration_hours(r) for r in unassigned_conf if _is_real_used(r)
        )
        u_base = max(1.0, len(unassigned_rooms) * 55.0)
        dept_comparison.append(
            {
                "department_id": None,
                "department_code": "FAC",
                "department_name": "Faculté (Non attribuées)",
                "attributed_rooms_count": len(unassigned_rooms),
                "total_seats": sum(r.nominal_capacity for r in unassigned_rooms),
                "exam_seats": sum(r.exam_capacity for r in unassigned_rooms),
                "reserved_hours": round(u_res_h, 2),
                "real_occupied_hours": round(u_real_h, 2),
                "reserved_pct": min(100.0, round(u_res_h / u_base * 100.0, 1)),
                "real_pct": min(100.0, round(u_real_h / u_base * 100.0, 1)),
                "pending_validations_count": sum(
                    1
                    for r in reservations
                    if r.room_id in unassigned_rids
                    and r.status == ReservationStatus.DEMANDEE
                ),
                "open_tickets_count": sum(
                    1 for t in fac_open_tickets if t.room_id in unassigned_rids
                ),
            }
        )

        start_day = (now_eff - timedelta(days=6)).date()
        trend_14d: list[dict[str, Any]] = []
        for idx in range(14):
            d_cur = start_day + timedelta(days=idx)
            day_res = [
                r for r in fac_confirmed if r.start_time.date() == d_cur
            ]
            d_res_h = sum(_duration_hours(r) for r in day_res)
            d_real_h = sum(
                _duration_hours(r) for r in day_res if _is_real_used(r)
            )
            trend_14d.append(
                {
                    "date": d_cur.isoformat(),
                    "label": d_cur.strftime("%d/%m"),
                    "reserved_hours": round(d_res_h, 1),
                    "real_occupied_hours": round(d_real_h, 1),
                }
            )

        hourly_load: list[dict[str, Any]] = []
        for hr in range(8, 19):
            res_cnt = 0
            real_cnt = 0
            for r in fac_confirmed:
                s_hr = r.start_time.hour
                e_hr = r.end_time.hour + (1 if r.end_time.minute > 0 else 0)
                if s_hr <= hr < e_hr:
                    res_cnt += 1
                    if _is_real_used(r):
                        real_cnt += 1
            hourly_load.append(
                {
                    "hour_label": f"{hr:02d}:00",
                    "reserved_sessions": res_cnt,
                    "real_sessions": real_cnt,
                }
            )

        room_util: list[dict[str, Any]] = []
        for rm in fac_rooms:
            r_conf = [r for r in fac_confirmed if r.room_id == rm.id]
            r_res_h = sum(_duration_hours(r) for r in r_conf)
            r_real_h = sum(
                _duration_hours(r) for r in r_conf if _is_real_used(r)
            )
            room_util.append(
                {
                    "room_id": str(rm.id),
                    "room_code": rm.code,
                    "room_name": rm.name,
                    "nominal_capacity": rm.nominal_capacity,
                    "reserved_hours": round(r_res_h, 1),
                    "real_occupied_hours": round(r_real_h, 1),
                    "utilization_pct": min(
                        100.0, round(r_real_h / 55.0 * 100.0, 1)
                    ),
                }
            )
        room_util_sorted = sorted(
            room_util, key=lambda x: x["real_occupied_hours"], reverse=True
        )
        top_5 = room_util_sorted[:5]
        bottom_5 = list(reversed(room_util_sorted[-5:])) if room_util_sorted else []

        fac_inv = [i for i in inventory_items if i.room_id in fac_room_ids]
        cnt_bon = sum(
            1
            for i in fac_inv
            if i.condition in (InventoryCondition.NEUF, InventoryCondition.BON)
        )
        cnt_moyen = sum(
            1 for i in fac_inv if i.condition == InventoryCondition.USURE
        )
        cnt_renover = sum(
            1 for i in fac_inv if i.condition == InventoryCondition.HORS_SERVICE
        )

        rec_rooms_map: dict[uuid.UUID, dict[str, Any]] = {}
        for t in fac_tickets:
            if t.is_recurring_alert:
                rm = room_by_id.get(t.room_id)
                entry = rec_rooms_map.setdefault(
                    t.room_id,
                    {
                        "room_id": str(t.room_id),
                        "room_code": rm.code if rm else "",
                        "room_name": rm.name if rm else "",
                        "ticket_count": 0,
                        "latest_ticket_number": t.ticket_number,
                    },
                )
                entry["ticket_count"] += 1

        return DashboardSummaryResponse(
            dashboard_code="TB-03",
            role=current_user.role,
            effective_now=now_eff.isoformat(),
            metrics={
                "faculty_id": str(faculty_id) if faculty_id else None,
                "total_rooms_count": len(fac_rooms),
                "total_nominal_capacity": sum(
                    r.nominal_capacity for r in fac_rooms
                ),
                "total_exam_capacity": sum(r.exam_capacity for r in fac_rooms),
                "reserved_hours": round(total_reserved_h, 2),
                "real_occupied_hours": round(total_real_h, 2),
                "reserved_occupancy_pct": reserved_occ_pct,
                "real_occupancy_pct": real_occ_pct,
                "no_show_gap_pct": no_show_gap_pct,
                "open_tickets_count": len(fac_open_tickets),
                "overdue_tickets_count": len(fac_overdue_tickets),
                "level_2_escalated_tickets_count": l2_tickets,
                "pending_arbitrage_count": pending_arbitrage,
                "maintenance_spend_dzd": float(total_spend),
                "blocks": block_stats,
                "departments_comparison": dept_comparison,
                "trend_14d": trend_14d,
                "hourly_load": hourly_load,
                "top_utilized_rooms": top_5,
                "bottom_utilized_rooms": bottom_5,
                "patrimony_health": {
                    "total_items": len(fac_inv),
                    "inventory_by_condition": {
                        "bon": cnt_bon,
                        "moyen": cnt_moyen,
                        "a_renover": cnt_renover,
                    },
                    "recurring_fault_rooms": list(rec_rooms_map.values()),
                },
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
        inventory_total = len(inventory_items)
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
