import csv
import io
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Optional
from fpdf import FPDF
from pydantic import BaseModel
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import (
    InventoryItem,
    MaintenanceStatus,
    MaintenanceTicket,
    MaintenanceUrgency,
    PreventiveContract,
    PropertyUnit,
    PropertyUnitType,
    Reservation,
    ReservationSource,
    ReservationStatus,
    ReservationUsageStatus,
    Room,
    RoomAttribution,
    RoomSpaceType,
    RoomStatus,
)

ALGIERS_TZ = timezone(timedelta(hours=1))


class RoomOccupancyMetric(BaseModel):
    room_id: uuid.UUID
    room_code: str
    room_name: str
    space_type: RoomSpaceType
    status: RoomStatus
    booked_hours: float
    real_occupied_hours: float = 0.0
    available_hours: float
    occupancy_rate_pct: float
    real_occupancy_rate_pct: float = 0.0
    reservations_count: int


class PeakHourBucket(BaseModel):
    hour: str
    confirmed_slots: int


class OccupancyReportOut(BaseModel):
    month: str
    available_hours_per_room: float
    total_rooms: int
    average_occupancy_pct: float
    real_occupancy_pct: float = 0.0
    total_booked_hours: float = 0.0
    total_real_occupied_hours: float = 0.0
    unopened_r2_sessions_count: int = 0
    declared_unused_count: int = 0
    rooms: list[RoomOccupancyMetric]
    ghost_rooms: list[RoomOccupancyMetric]
    peak_hours_histogram: list[PeakHourBucket]


class HeritageRoomNode(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    space_type: RoomSpaceType
    max_capacity: int
    status: RoomStatus
    cumulative_maintenance_cost_dzd: Decimal


class HeritageUnitNode(BaseModel):
    id: uuid.UUID
    parent_id: Optional[uuid.UUID]
    type: PropertyUnitType
    code: str
    name: str
    surface_m2: Optional[Decimal]
    construction_year: Optional[int]
    condition_state: Optional[str]
    estimated_value: Optional[Decimal]
    rooms_count: int
    maintenance_rooms_count: int
    cumulative_maintenance_cost_dzd: Decimal
    rooms: list[HeritageRoomNode]
    children: list["HeritageUnitNode"]


class AnnualPriorityWorkItem(BaseModel):
    kind: str
    reference: str
    description: str
    urgency: str
    estimated_cost_dzd: Decimal


class AnnualStateReportOut(BaseModel):
    year: int
    total_units: int
    total_rooms: int
    maintenance_rooms: int
    total_surface_m2: Decimal
    total_estimated_value_dzd: Decimal
    units_by_condition: dict[str, int]
    incurred_final_cost_dzd: Decimal
    approved_quotes_pending_completion_dzd: Decimal
    pending_r7_quotes_dzd: Decimal
    preventive_reserve_dzd: Decimal
    estimated_annual_budget_dzd: Decimal
    priority_works: list[AnnualPriorityWorkItem]


def _month_bounds(month_str: str) -> tuple[datetime, datetime, int]:
    parts = month_str.split("-")
    year = int(parts[0])
    month = int(parts[1])
    start_local = datetime(year, month, 1, 0, 0, 0, tzinfo=ALGIERS_TZ)
    if month == 12:
        end_local = datetime(year + 1, 1, 1, 0, 0, 0, tzinfo=ALGIERS_TZ)
    else:
        end_local = datetime(year, month + 1, 1, 0, 0, 0, tzinfo=ALGIERS_TZ)
    academic_days = 0
    cursor = start_local.date()
    end_date = end_local.date()
    while cursor < end_date:
        if cursor.weekday() < 6:
            academic_days += 1
        cursor += timedelta(days=1)
    return start_local, end_local, academic_days


async def compute_occupancy_report(
    db: AsyncSession, month_str: str
) -> OccupancyReportOut:
    start_dt, end_dt, academic_days = _month_bounds(month_str)
    avail_hours = float(max(1, academic_days) * 10)

    rooms = (
        (await db.execute(select(Room).order_by(Room.code.asc())))
        .scalars()
        .all()
    )
    reservations = (
        (
            await db.execute(
                select(Reservation).where(
                    and_(
                        Reservation.status == ReservationStatus.CONFIRMEE,
                        Reservation.start_time < end_dt,
                        Reservation.end_time > start_dt,
                    )
                )
            )
        )
        .scalars()
        .all()
    )

    hours_by_room: dict[uuid.UUID, float] = {r.id: 0.0 for r in rooms}
    real_hours_by_room: dict[uuid.UUID, float] = {r.id: 0.0 for r in rooms}
    counts_by_room: dict[uuid.UUID, int] = {r.id: 0 for r in rooms}
    hour_buckets: dict[int, int] = {h: 0 for h in range(8, 18)}
    unopened_r2 = 0
    declared_unused = 0

    for res in reservations:
        clipped_start = max(res.start_time, start_dt)
        clipped_end = min(res.end_time, end_dt)
        if clipped_end <= clipped_start:
            continue
        dur_hours = (clipped_end - clipped_start).total_seconds() / 3600.0
        is_unopened_r2 = (
            res.source == ReservationSource.R2 and res.attendance_opened is False
        )
        is_declared_unused = res.usage_status == ReservationUsageStatus.NON
        if is_unopened_r2:
            unopened_r2 += 1
        if is_declared_unused:
            declared_unused += 1
        actually_occupied = not (is_unopened_r2 or is_declared_unused)

        if res.room_id in hours_by_room:
            hours_by_room[res.room_id] += dur_hours
            if actually_occupied:
                real_hours_by_room[res.room_id] += dur_hours
            counts_by_room[res.room_id] += 1

        local_s = clipped_start.astimezone(ALGIERS_TZ)
        local_e = clipped_end.astimezone(ALGIERS_TZ)
        for h in range(8, 18):
            if local_s.hour <= h < local_e.hour or (
                local_s.hour == h and local_e.hour == h and local_e.minute > 0
            ):
                hour_buckets[h] += 1

    room_metrics: list[RoomOccupancyMetric] = []
    ghost_rooms: list[RoomOccupancyMetric] = []
    for r in rooms:
        booked = round(hours_by_room[r.id], 2)
        real_h = round(real_hours_by_room[r.id], 2)
        rate = round(min(100.0, (booked / avail_hours) * 100.0), 2)
        real_rate = round(min(100.0, (real_h / avail_hours) * 100.0), 2)
        metric = RoomOccupancyMetric(
            room_id=r.id,
            room_code=r.code,
            room_name=r.name,
            space_type=r.space_type,
            status=r.status,
            booked_hours=booked,
            real_occupied_hours=real_h,
            available_hours=avail_hours,
            occupancy_rate_pct=rate,
            real_occupancy_rate_pct=real_rate,
            reservations_count=counts_by_room[r.id],
        )
        room_metrics.append(metric)
        if r.status == RoomStatus.DISPONIBLE and rate < 20.0:
            ghost_rooms.append(metric)

    avg_occ = (
        round(
            sum(m.occupancy_rate_pct for m in room_metrics) / len(room_metrics),
            2,
        )
        if room_metrics
        else 0.0
    )
    avg_real_occ = (
        round(
            sum(m.real_occupancy_rate_pct for m in room_metrics) / len(room_metrics),
            2,
        )
        if room_metrics
        else 0.0
    )

    total_booked = round(sum(m.booked_hours for m in room_metrics), 2)
    total_real = round(sum(m.real_occupied_hours for m in room_metrics), 2)

    return OccupancyReportOut(
        month=month_str,
        available_hours_per_room=avail_hours,
        total_rooms=len(room_metrics),
        average_occupancy_pct=avg_occ,
        real_occupancy_pct=avg_real_occ,
        total_booked_hours=total_booked,
        total_real_occupied_hours=total_real,
        unopened_r2_sessions_count=unopened_r2,
        declared_unused_count=declared_unused,
        rooms=room_metrics,
        ghost_rooms=ghost_rooms,
        peak_hours_histogram=[
            PeakHourBucket(hour=f"{h:02d}:00", confirmed_slots=hour_buckets[h])
            for h in range(8, 18)
        ],
    )


def render_occupancy_csv(report: OccupancyReportOut) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "room_code",
            "room_name",
            "space_type",
            "status",
            "booked_hours",
            "real_occupied_hours",
            "available_hours",
            "occupancy_rate_pct",
            "real_occupancy_rate_pct",
            "reservations_count",
        ]
    )
    for item in report.rooms:
        writer.writerow(
            [
                item.room_code,
                item.room_name,
                item.space_type.value,
                item.status.value,
                item.booked_hours,
                item.real_occupied_hours,
                item.available_hours,
                item.occupancy_rate_pct,
                item.real_occupancy_rate_pct,
                item.reservations_count,
            ]
        )
    return buffer.getvalue()


def _ascii_safe(value: str) -> str:
    return value.encode("latin-1", "replace").decode("latin-1")


def render_occupancy_pdf(report: OccupancyReportOut) -> bytes:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(
        0,
        10,
        _ascii_safe(
            f"UBMAsys - Rapport d'Occupation ({report.month})"
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(
        0,
        7,
        _ascii_safe(
            f"Salles: {report.total_rooms} | Reserve: {report.average_occupancy_pct}% ({report.total_booked_hours}h) | Reel: {report.real_occupancy_pct}% ({report.total_real_occupied_hours}h) | Sous-utilisees (<20%): {len(report.ghost_rooms)}"
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(32, 7, "Code", border=1)
    pdf.cell(42, 7, "Type", border=1)
    pdf.cell(28, 7, "Reserve (h)", border=1)
    pdf.cell(28, 7, "Reel (h)", border=1)
    pdf.cell(28, 7, "Taux Reel", border=1)
    pdf.cell(30, 7, "Statut", border=1, new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "", 9)
    for item in report.rooms[:45]:
        pdf.cell(32, 6, _ascii_safe(item.room_code), border=1)
        pdf.cell(42, 6, _ascii_safe(item.space_type.value), border=1)
        pdf.cell(28, 6, f"{item.booked_hours:.1f}", border=1)
        pdf.cell(28, 6, f"{item.real_occupied_hours:.1f}", border=1)
        pdf.cell(28, 6, f"{item.real_occupancy_rate_pct:.1f}%", border=1)
        pdf.cell(
            30,
            6,
            _ascii_safe(item.status.value),
            border=1,
            new_x="LMARGIN",
            new_y="NEXT",
        )
    return bytes(pdf.output())


async def build_heritage_tree(db: AsyncSession) -> list[HeritageUnitNode]:
    units = (
        (
            await db.execute(
                select(PropertyUnit).order_by(PropertyUnit.code.asc())
            )
        )
        .scalars()
        .all()
    )
    rooms = (
        (await db.execute(select(Room).order_by(Room.code.asc())))
        .scalars()
        .all()
    )
    tickets = (await db.execute(select(MaintenanceTicket))).scalars().all()

    cost_by_room: dict[uuid.UUID, Decimal] = {}
    for t in tickets:
        cost = t.final_cost if t.final_cost is not None else (t.quote_amount or Decimal("0.00"))
        cost_by_room[t.room_id] = cost_by_room.get(t.room_id, Decimal("0.00")) + cost

    rooms_by_unit: dict[uuid.UUID, list[HeritageRoomNode]] = {}
    for r in rooms:
        node = HeritageRoomNode(
            id=r.id,
            code=r.code,
            name=r.name,
            space_type=r.space_type,
            max_capacity=r.max_capacity,
            status=r.status,
            cumulative_maintenance_cost_dzd=cost_by_room.get(
                r.id, Decimal("0.00")
            ),
        )
        rooms_by_unit.setdefault(r.building_id, []).append(node)

    children_by_parent: dict[uuid.UUID | None, list[PropertyUnit]] = {}
    for u in units:
        children_by_parent.setdefault(u.parent_id, []).append(u)

    def _build_node(unit: PropertyUnit) -> HeritageUnitNode:
        child_nodes = [
            _build_node(child)
            for child in children_by_parent.get(unit.id, [])
        ]
        direct_rooms = rooms_by_unit.get(unit.id, [])
        rooms_count = len(direct_rooms) + sum(c.rooms_count for c in child_nodes)
        maint_count = sum(
            1 for r in direct_rooms if r.status == RoomStatus.MAINTENANCE
        ) + sum(c.maintenance_rooms_count for c in child_nodes)
        total_cost = sum(
            (r.cumulative_maintenance_cost_dzd for r in direct_rooms),
            Decimal("0.00"),
        ) + sum(
            (c.cumulative_maintenance_cost_dzd for c in child_nodes),
            Decimal("0.00"),
        )
        return HeritageUnitNode(
            id=unit.id,
            parent_id=unit.parent_id,
            type=unit.type,
            code=unit.code,
            name=unit.name,
            surface_m2=unit.surface_m2,
            construction_year=unit.construction_year,
            condition_state=unit.condition_state,
            estimated_value=unit.estimated_value,
            rooms_count=rooms_count,
            maintenance_rooms_count=maint_count,
            cumulative_maintenance_cost_dzd=total_cost,
            rooms=direct_rooms,
            children=child_nodes,
        )

    return [_build_node(root) for root in children_by_parent.get(None, [])]


async def compute_annual_state_report(
    db: AsyncSession, year: int
) -> AnnualStateReportOut:
    units = (await db.execute(select(PropertyUnit))).scalars().all()
    rooms = (await db.execute(select(Room))).scalars().all()
    tickets = (await db.execute(select(MaintenanceTicket))).scalars().all()
    contracts = (await db.execute(select(PreventiveContract))).scalars().all()

    total_surface = sum(
        (u.surface_m2 or Decimal("0.00") for u in units if u.type == PropertyUnitType.BATIMENT),
        Decimal("0.00"),
    )
    total_value = sum(
        (u.estimated_value or Decimal("0.00") for u in units if u.type == PropertyUnitType.FACULTE),
        Decimal("0.00"),
    )
    if total_value == Decimal("0.00"):
        total_value = sum(
            (u.estimated_value or Decimal("0.00") for u in units),
            Decimal("0.00"),
        )

    units_by_condition: dict[str, int] = {}
    for u in units:
        cond = u.condition_state or "non_evalue"
        units_by_condition[cond] = units_by_condition.get(cond, 0) + 1

    incurred = sum(
        (t.final_cost or Decimal("0.00") for t in tickets),
        Decimal("0.00"),
    )
    approved_quotes = sum(
        (
            t.quote_amount or Decimal("0.00")
            for t in tickets
            if t.final_cost is None
            and t.status in (MaintenanceStatus.PLANIFIE, MaintenanceStatus.EN_COURS)
        ),
        Decimal("0.00"),
    )
    pending_quotes = sum(
        (
            t.quote_amount or Decimal("50000.00")
            for t in tickets
            if t.status == MaintenanceStatus.DECLARE
        ),
        Decimal("0.00"),
    )
    preventive_reserve = Decimal(len(contracts) * 150000)
    estimated_budget = incurred + approved_quotes + pending_quotes + preventive_reserve

    priority_works: list[AnnualPriorityWorkItem] = []
    for t in tickets:
        if t.status in (
            MaintenanceStatus.DECLARE,
            MaintenanceStatus.PLANIFIE,
            MaintenanceStatus.EN_COURS,
        ) and t.urgency in (
            MaintenanceUrgency.CRITIQUE,
            MaintenanceUrgency.HAUTE,
        ):
            priority_works.append(
                AnnualPriorityWorkItem(
                    kind="maintenance_ticket",
                    reference=t.ticket_number,
                    description=t.description,
                    urgency=t.urgency.value,
                    estimated_cost_dzd=t.quote_amount or Decimal("50000.00"),
                )
            )
    today = date.today()
    for c in contracts:
        if (c.next_due_date - today).days <= 7:
            priority_works.append(
                AnnualPriorityWorkItem(
                    kind="preventive_contract",
                    reference=c.provider_name,
                    description=c.subject,
                    urgency="haute",
                    estimated_cost_dzd=Decimal("150000.00"),
                )
            )

    return AnnualStateReportOut(
        year=year,
        total_units=len(units),
        total_rooms=len(rooms),
        maintenance_rooms=sum(
            1 for r in rooms if r.status == RoomStatus.MAINTENANCE
        ),
        total_surface_m2=total_surface,
        total_estimated_value_dzd=total_value,
        units_by_condition=units_by_condition,
        incurred_final_cost_dzd=incurred,
        approved_quotes_pending_completion_dzd=approved_quotes,
        pending_r7_quotes_dzd=pending_quotes,
        preventive_reserve_dzd=preventive_reserve,
        estimated_annual_budget_dzd=estimated_budget,
        priority_works=priority_works,
    )


def render_annual_state_pdf(report: AnnualStateReportOut) -> bytes:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(
        0,
        10,
        _ascii_safe(
            f"UBMAsys - Etat Annuel du Patrimoine ({report.year})"
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(
        0,
        7,
        _ascii_safe(
            f"Unites: {report.total_units} | Salles: {report.total_rooms} (Maintenance: {report.maintenance_rooms})"
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.cell(
        0,
        7,
        _ascii_safe(
            f"Surface batiments: {report.total_surface_m2} m2 | Budget annuel estime: {report.estimated_annual_budget_dzd} DZD"
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "Travaux prioritaires", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    for item in report.priority_works[:25]:
        pdf.cell(
            0,
            6,
            _ascii_safe(
                f"[{item.urgency.upper()}] {item.reference} - {item.description[:70]} ({item.estimated_cost_dzd} DZD)"
            ),
            new_x="LMARGIN",
            new_y="NEXT",
        )
    return bytes(pdf.output())


async def render_room_sheet_pdf(db: AsyncSession, room_id: uuid.UUID) -> bytes:
    room = (
        await db.execute(select(Room).where(Room.id == room_id))
    ).scalar_one_or_none()
    if room is None:
        raise ValueError("ROOM_NOT_FOUND")
    building = (
        await db.execute(
            select(PropertyUnit).where(PropertyUnit.id == room.building_id)
        )
    ).scalar_one_or_none()
    items = (
        (
            await db.execute(
                select(InventoryItem)
                .where(InventoryItem.room_id == room.id)
                .order_by(InventoryItem.inventory_number.asc())
            )
        )
        .scalars()
        .all()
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
    cumulative_maint_cost = sum(
        (t.final_cost or t.quote_amount or Decimal("0")) for t in tickets
    )

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(
        0,
        10,
        _ascii_safe(
            f"UBMAsys - Fiche Technique Salle (D-01) : {room.code}"
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(
        0,
        7,
        _ascii_safe(
            f"Salle: {room.name} | Batiment: {building.name if building else '-'} | Etage: {room.floor_level}"
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.cell(
        0,
        7,
        _ascii_safe(
            f"Type: {room.space_type.value} | Statut: {room.status.value} | Scope: {room.owner_scope.value}"
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.cell(
        0,
        7,
        _ascii_safe(
            f"Capacite nominale: {room.nominal_capacity} | Max: {room.max_capacity} | Examen (RG-07): {room.exam_capacity}"
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    eq_active = [k.upper() for k, v in (room.equipment or {}).items() if v]
    pdf.cell(
        0,
        7,
        _ascii_safe(
            f"Equipements: {', '.join(eq_active) if eq_active else 'Aucun'} | QR: {room.qr_passport_token}"
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(
        0,
        8,
        _ascii_safe(f"Inventaire R7 rattache ({len(items)} equipements)"),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(38, 7, "N Inventaire", border=1)
    pdf.cell(80, 7, "Designation", border=1)
    pdf.cell(35, 7, "Categorie", border=1)
    pdf.cell(35, 7, "Etat", border=1, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    for item in items[:35]:
        pdf.cell(38, 6, _ascii_safe(item.inventory_number), border=1)
        pdf.cell(80, 6, _ascii_safe(item.designation[:42]), border=1)
        pdf.cell(35, 6, _ascii_safe(item.category), border=1)
        pdf.cell(
            35,
            6,
            _ascii_safe(item.condition.value),
            border=1,
            new_x="LMARGIN",
            new_y="NEXT",
        )

    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(
        0,
        8,
        _ascii_safe(
            f"Historique Maintenance (MA-07) : {len(tickets)} tickets | Cout cumule : {cumulative_maint_cost} DZD"
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    if tickets:
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(34, 7, "Ticket", border=1)
        pdf.cell(26, 7, "Urgence", border=1)
        pdf.cell(26, 7, "Statut", border=1)
        pdf.cell(72, 7, "Description", border=1)
        pdf.cell(30, 7, "Cout (DZD)", border=1, new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 9)
        for t in tickets[:20]:
            cost_val = t.final_cost or t.quote_amount or Decimal("0")
            pdf.cell(34, 6, _ascii_safe(t.ticket_number), border=1)
            pdf.cell(26, 6, _ascii_safe(t.urgency.value), border=1)
            pdf.cell(26, 6, _ascii_safe(t.status.value), border=1)
            pdf.cell(72, 6, _ascii_safe(t.description[:36]), border=1)
            pdf.cell(
                30,
                6,
                f"{cost_val:.2f}",
                border=1,
                new_x="LMARGIN",
                new_y="NEXT",
            )
    return bytes(pdf.output())


async def render_room_plan_pdf(
    db: AsyncSession, room_id: uuid.UUID, week_start: date
) -> bytes:
    room = (
        await db.execute(select(Room).where(Room.id == room_id))
    ).scalar_one_or_none()
    if room is None:
        raise ValueError("ROOM_NOT_FOUND")
    start_dt = datetime(
        week_start.year, week_start.month, week_start.day, 0, 0, tzinfo=ALGIERS_TZ
    )
    end_dt = start_dt + timedelta(days=7)
    reservations = (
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
                        Reservation.start_time < end_dt,
                        Reservation.end_time > start_dt,
                    )
                )
                .order_by(Reservation.start_time.asc())
            )
        )
        .scalars()
        .all()
    )

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(
        0,
        10,
        _ascii_safe(
            f"UBMAsys - Planning Hebdomadaire Salle (D-02) : {room.code}"
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(
        0,
        7,
        _ascii_safe(
            f"Semaine du {week_start.isoformat()} au {(week_start + timedelta(days=4)).isoformat()} (Dim-Jeu 07:30-18:30)"
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(35, 7, "Date", border=1)
    pdf.cell(28, 7, "Horaire", border=1)
    pdf.cell(32, 7, "Usage", border=1)
    pdf.cell(70, 7, "Motif", border=1)
    pdf.cell(25, 7, "Statut", border=1, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    for res in reservations[:45]:
        ls = res.start_time.astimezone(ALGIERS_TZ)
        le = res.end_time.astimezone(ALGIERS_TZ)
        pdf.cell(35, 6, ls.strftime("%Y-%m-%d (%a)"), border=1)
        pdf.cell(28, 6, f"{ls.strftime('%H:%M')}-{le.strftime('%H:%M')}", border=1)
        pdf.cell(32, 6, _ascii_safe(res.usage_type.value), border=1)
        pdf.cell(70, 6, _ascii_safe(res.motif[:35]), border=1)
        pdf.cell(
            25,
            6,
            _ascii_safe(res.status.value),
            border=1,
            new_x="LMARGIN",
            new_y="NEXT",
        )
    return bytes(pdf.output())


async def load_inventory_export_rows(
    db: AsyncSession,
    *,
    building_id: Optional[uuid.UUID] = None,
    room_id: Optional[uuid.UUID] = None,
) -> list[tuple[InventoryItem, Room]]:
    stmt = select(InventoryItem, Room).join(Room, InventoryItem.room_id == Room.id)
    conditions = []
    if building_id is not None:
        conditions.append(Room.building_id == building_id)
    if room_id is not None:
        conditions.append(InventoryItem.room_id == room_id)
    if conditions:
        stmt = stmt.where(and_(*conditions))
    stmt = stmt.order_by(InventoryItem.inventory_number.asc())
    return list((await db.execute(stmt)).all())


def render_inventory_csv(rows: list[tuple[InventoryItem, Room]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "inventory_number",
            "designation",
            "category",
            "condition",
            "room_code",
            "entry_date",
        ]
    )
    for item, room in rows:
        writer.writerow(
            [
                item.inventory_number,
                item.designation,
                item.category,
                item.condition.value,
                room.code,
                item.entry_date.isoformat(),
            ]
        )
    return buffer.getvalue()


def render_inventory_pdf(rows: list[tuple[InventoryItem, Room]]) -> bytes:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(
        0,
        10,
        _ascii_safe("UBMAsys - Etat d'Inventaire Physique R7 (D-03)"),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(
        0,
        7,
        _ascii_safe(f"Total articles inventaire R7 : {len(rows)}"),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(35, 7, "N R7", border=1)
    pdf.cell(65, 7, "Designation", border=1)
    pdf.cell(30, 7, "Categorie", border=1)
    pdf.cell(28, 7, "Etat", border=1)
    pdf.cell(30, 7, "Salle", border=1, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    for item, room in rows[:120]:
        pdf.cell(35, 6, _ascii_safe(item.inventory_number), border=1)
        pdf.cell(65, 6, _ascii_safe(item.designation[:34]), border=1)
        pdf.cell(30, 6, _ascii_safe(item.category), border=1)
        pdf.cell(28, 6, _ascii_safe(item.condition.value), border=1)
        pdf.cell(
            30,
            6,
            _ascii_safe(room.code),
            border=1,
            new_x="LMARGIN",
            new_y="NEXT",
        )
    return bytes(pdf.output())


async def render_attributions_pdf(db: AsyncSession, semester: str) -> bytes:
    units = {
        u.id: u
        for u in (await db.execute(select(PropertyUnit))).scalars().all()
    }
    rooms = list(
        (await db.execute(select(Room).order_by(Room.code.asc())))
        .scalars()
        .all()
    )
    attrs = {
        a.room_id: a
        for a in (
            await db.execute(
                select(RoomAttribution).where(
                    RoomAttribution.semester == semester
                )
            )
        )
        .scalars()
        .all()
    }

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(
        0,
        10,
        _ascii_safe(
            f"UBMAsys - Tableau Officiel d'Attribution Semestrielle (D-05) : {semester}"
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(
        0,
        7,
        _ascii_safe(
            f"Universite Badji Mokhtar Annaba | Salles: {len(rooms)} | Attributions: {len(attrs)}"
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(30, 7, "Salle", border=1)
    pdf.cell(28, 7, "Bloc", border=1)
    pdf.cell(22, 7, "Cap.", border=1)
    pdf.cell(75, 7, "Departement / Partage", border=1)
    pdf.cell(33, 7, "Statut", border=1, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    for room in rooms[:60]:
        building = units.get(room.building_id)
        attr = attrs.get(room.id)
        if attr and attr.department_id:
            dept = units.get(attr.department_id)
            dept_label = dept.name if dept else str(attr.department_id)
        elif attr and attr.shared_slots:
            dept_label = f"Partage ({len(attr.shared_slots)} creneaux)"
        else:
            dept_label = "Pool Faculte / Non attribue"
        status_label = attr.status.value if attr else "non_attribuee"
        pdf.cell(30, 6, _ascii_safe(room.code), border=1)
        pdf.cell(
            28,
            6,
            _ascii_safe(building.code if building else "-"),
            border=1,
        )
        pdf.cell(22, 6, str(room.nominal_capacity), border=1)
        pdf.cell(75, 6, _ascii_safe(dept_label[:40]), border=1)
        pdf.cell(
            33,
            6,
            _ascii_safe(status_label),
            border=1,
            new_x="LMARGIN",
            new_y="NEXT",
        )
    return bytes(pdf.output())
