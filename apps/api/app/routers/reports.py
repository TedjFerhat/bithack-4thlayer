import uuid
from datetime import date, datetime, timezone
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.security import require_roles
from app.db import get_db
from app.models import (
    MaintenanceStatus,
    MaintenanceTicket,
    PropertyUnit,
    PropertyUnitType,
    Reservation,
    ReservationSource,
    ReservationStatus,
    ReservationUsageStatus,
    Room,
    RoomSpaceType,
    User,
    UserRole,
)
from app.services.reports import (
    AnnualStateReportOut,
    HeritageUnitNode,
    OccupancyReportOut,
    build_heritage_tree,
    compute_annual_state_report,
    compute_occupancy_report,
    load_inventory_export_rows,
    render_annual_state_pdf,
    render_attributions_pdf,
    render_inventory_csv,
    render_inventory_pdf,
    render_occupancy_csv,
    render_occupancy_pdf,
    render_room_plan_pdf,
    render_room_sheet_pdf,
)

router = APIRouter(
    prefix="/api/v1",
    tags=["M7 & M8 · Rapports & Patrimoine"],
)


@router.get("/reports/occupancy")
async def get_occupancy_report(
    month: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    format: Literal["json", "csv", "pdf"] = "json",
    current_user: User = Depends(
        require_roles(UserRole.N1, UserRole.N2, UserRole.N3)
    ),
    db: AsyncSession = Depends(get_db),
) -> Response:
    effective_month = month or datetime.now(timezone.utc).strftime("%Y-%m")
    try:
        report: OccupancyReportOut = await compute_occupancy_report(
            db, effective_month
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "INVALID_MONTH", "message": "Format YYYY-MM invalide."},
        ) from exc

    if format == "csv":
        csv_text = render_occupancy_csv(report)
        return Response(
            content=csv_text,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="occupancy-{effective_month}.csv"'
            },
        )
    if format == "pdf":
        pdf_bytes = render_occupancy_pdf(report)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="occupancy-{effective_month}.pdf"'
            },
        )
    return Response(
        content=report.model_dump_json(),
        media_type="application/json",
    )


@router.get("/heritage/tree", response_model=list[HeritageUnitNode])
async def get_heritage_tree(
    current_user: User = Depends(
        require_roles(UserRole.A3, UserRole.N1, UserRole.N2, UserRole.N3)
    ),
    db: AsyncSession = Depends(get_db),
) -> list[HeritageUnitNode]:
    return await build_heritage_tree(db)


@router.get("/reports/annual-state")
async def get_annual_state_report(
    year: Optional[int] = Query(default=None, ge=2020, le=2100),
    format: Literal["json", "pdf"] = "json",
    current_user: User = Depends(require_roles(UserRole.N2, UserRole.N3)),
    db: AsyncSession = Depends(get_db),
) -> Response:
    effective_year = year or datetime.now(timezone.utc).year
    report: AnnualStateReportOut = await compute_annual_state_report(
        db, effective_year
    )
    if format == "pdf":
        pdf_bytes = render_annual_state_pdf(report)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="annual-state-{effective_year}.pdf"'
            },
        )
    return Response(
        content=report.model_dump_json(),
        media_type="application/json",
    )


@router.get("/reports/room-sheet/{room_id}.pdf")
async def get_room_sheet_pdf(
    room_id: uuid.UUID,
    current_user: User = Depends(
        require_roles(
            UserRole.A2,
            UserRole.A3,
            UserRole.N1,
            UserRole.N2,
            UserRole.N3,
            UserRole.N4,
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> Response:
    try:
        pdf_bytes = await render_room_sheet_pdf(db, room_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ROOM_NOT_FOUND", "message": "Salle introuvable."},
        ) from exc
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="fiche-salle-{room_id}.pdf"'
        },
    )


@router.get("/reports/room-plan/{room_id}.pdf")
async def get_room_plan_pdf(
    room_id: uuid.UUID,
    week_start: Optional[date] = None,
    current_user: User = Depends(
        require_roles(
            UserRole.A1,
            UserRole.A2,
            UserRole.A3,
            UserRole.N1,
            UserRole.N2,
            UserRole.N3,
            UserRole.N4,
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> Response:
    effective_week = week_start or date.today()
    try:
        pdf_bytes = await render_room_plan_pdf(db, room_id, effective_week)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ROOM_NOT_FOUND", "message": "Salle introuvable."},
        ) from exc
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="planning-salle-{room_id}.pdf"'
        },
    )


@router.get("/reports/inventory.pdf")
async def get_inventory_pdf(
    building_id: Optional[uuid.UUID] = None,
    room_id: Optional[uuid.UUID] = None,
    current_user: User = Depends(
        require_roles(
            UserRole.A3, UserRole.N1, UserRole.N2, UserRole.N3, UserRole.N4
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> Response:
    rows = await load_inventory_export_rows(
        db, building_id=building_id, room_id=room_id
    )
    pdf_bytes = render_inventory_pdf(rows)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="inventaire-r7.pdf"'
        },
    )


@router.get("/reports/inventory.csv")
async def get_inventory_csv(
    building_id: Optional[uuid.UUID] = None,
    room_id: Optional[uuid.UUID] = None,
    current_user: User = Depends(
        require_roles(
            UserRole.A3, UserRole.N1, UserRole.N2, UserRole.N3, UserRole.N4
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> Response:
    rows = await load_inventory_export_rows(
        db, building_id=building_id, room_id=room_id
    )
    csv_text = render_inventory_csv(rows)
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="inventaire-r7.csv"'
        },
    )


@router.get("/reports/attributions.pdf")
async def get_attributions_pdf(
    semester: str = Query(default="2026-S1", pattern=r"^\d{4}-S[12]$"),
    current_user: User = Depends(
        require_roles(UserRole.A3, UserRole.N1, UserRole.N2, UserRole.N3)
    ),
    db: AsyncSession = Depends(get_db),
) -> Response:
    pdf_bytes = await render_attributions_pdf(db, semester)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="attributions-{semester}.pdf"'
        },
    )


class BlocAnalyticsOut(BaseModel):
    code: str
    name: str
    rooms_count: int
    normal_seats: int
    exam_seats: int
    open_tickets: int
    reserved_occupancy_pct: float
    real_occupancy_pct: float


class BreakdownBucketOut(BaseModel):
    key: str
    count: int
    hours: float


class RoomRankOut(BaseModel):
    room_id: uuid.UUID
    code: str
    name: str
    space_type: RoomSpaceType
    occupancy_pct: float
    real_occupancy_pct: float
    booked_hours: float


class ReportsAnalyticsOut(BaseModel):
    month: str
    reserved_occupancy_pct: float
    real_occupancy_pct: float
    no_show_gap_pct: float
    r2_unopened_count: int
    total_booked_hours: float
    sla_compliance_pct: float
    cumulative_maintenance_cost_dzd: float
    blocs: list[BlocAnalyticsOut]
    space_types: list[BreakdownBucketOut]
    usage_types: list[BreakdownBucketOut]
    peak_hours: list[dict[str, int | str]]
    top_rooms: list[RoomRankOut]
    bottom_rooms: list[RoomRankOut]


@router.get("/reports/analytics", response_model=ReportsAnalyticsOut)
async def get_reports_analytics(
    month: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    current_user: User = Depends(
        require_roles(UserRole.N1, UserRole.N2, UserRole.N3)
    ),
    db: AsyncSession = Depends(get_db),
) -> ReportsAnalyticsOut:
    effective_month = month or datetime.now(timezone.utc).strftime("%Y-%m")
    occ = await compute_occupancy_report(db, effective_month)
    room_metric_by_id = {m.room_id: m for m in occ.rooms}

    rooms = (await db.execute(select(Room))).scalars().all()
    rooms_by_id = {r.id: r for r in rooms}
    buildings = (
        (
            await db.execute(
                select(PropertyUnit).where(
                    PropertyUnit.type == PropertyUnitType.BATIMENT
                )
            )
        )
        .scalars()
        .all()
    )
    tickets = (await db.execute(select(MaintenanceTicket))).scalars().all()
    reservations = (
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

    total_tickets = len(tickets)
    now_utc = datetime.now(timezone.utc)
    sla_ok = sum(
        1
        for tk in tickets
        if (
            tk.status in (MaintenanceStatus.RESOLU, MaintenanceStatus.CLOTURE)
            or tk.due_at >= now_utc
        )
        and tk.escalation_level == 0
    )
    sla_pct = round((sla_ok / total_tickets) * 100.0, 1) if total_tickets else 100.0
    maint_cost = sum(
        float(tk.final_cost if tk.final_cost is not None else (tk.quote_amount or 0))
        for tk in tickets
    )

    blocs_out: list[BlocAnalyticsOut] = []
    for b in sorted(buildings, key=lambda x: x.code):
        b_rooms = [r for r in rooms if r.building_id == b.id]
        b_room_ids = {r.id for r in b_rooms}
        b_metrics = [room_metric_by_id[rid] for rid in b_room_ids if rid in room_metric_by_id]
        b_open = sum(
            1
            for tk in tickets
            if tk.room_id in b_room_ids and tk.status != MaintenanceStatus.CLOTURE
        )
        res_pct = (
            round(sum(m.occupancy_rate_pct for m in b_metrics) / len(b_metrics), 1)
            if b_metrics
            else 0.0
        )
        real_pct = (
            round(
                sum(m.real_occupancy_rate_pct for m in b_metrics) / len(b_metrics),
                1,
            )
            if b_metrics
            else 0.0
        )
        blocs_out.append(
            BlocAnalyticsOut(
                code=b.code,
                name=b.name,
                rooms_count=len(b_rooms),
                normal_seats=sum(r.nominal_capacity for r in b_rooms),
                exam_seats=sum(r.exam_capacity for r in b_rooms),
                open_tickets=b_open,
                reserved_occupancy_pct=res_pct,
                real_occupancy_pct=real_pct,
            )
        )

    space_agg: dict[str, dict[str, float]] = {}
    for r in rooms:
        k = r.space_type.value
        if k not in space_agg:
            space_agg[k] = {"count": 0, "hours": 0.0}
        space_agg[k]["count"] += 1
        m = room_metric_by_id.get(r.id)
        if m is not None:
            space_agg[k]["hours"] += m.booked_hours

    space_types_out = [
        BreakdownBucketOut(
            key=k,
            count=int(v["count"]),
            hours=round(v["hours"], 1),
        )
        for k, v in sorted(space_agg.items(), key=lambda x: -x[1]["hours"])
    ]

    usage_agg: dict[str, dict[str, float]] = {}
    for res in reservations:
        k = res.usage_type.value
        if k not in usage_agg:
            usage_agg[k] = {"count": 0, "hours": 0.0}
        usage_agg[k]["count"] += 1
        usage_agg[k]["hours"] += max(
            0.0, (res.end_time - res.start_time).total_seconds() / 3600.0
        )

    usage_types_out = [
        BreakdownBucketOut(
            key=k,
            count=int(v["count"]),
            hours=round(v["hours"], 1),
        )
        for k, v in sorted(usage_agg.items(), key=lambda x: -x[1]["count"])
    ]

    sorted_rooms = sorted(
        occ.rooms, key=lambda m: (-m.occupancy_rate_pct, m.room_code)
    )
    top_rooms = [
        RoomRankOut(
            room_id=m.room_id,
            code=m.room_code,
            name=m.room_name,
            space_type=m.space_type,
            occupancy_pct=m.occupancy_rate_pct,
            real_occupancy_pct=m.real_occupancy_rate_pct,
            booked_hours=m.booked_hours,
        )
        for m in sorted_rooms[:5]
    ]
    bottom_rooms = [
        RoomRankOut(
            room_id=m.room_id,
            code=m.room_code,
            name=m.room_name,
            space_type=m.space_type,
            occupancy_pct=m.occupancy_rate_pct,
            real_occupancy_pct=m.real_occupancy_rate_pct,
            booked_hours=m.booked_hours,
        )
        for m in reversed(sorted_rooms[-5:])
    ]

    no_show_gap = max(
        0.0, round(occ.average_occupancy_pct - occ.real_occupancy_pct, 1)
    )
    r2_unopened_all = sum(
        1
        for res in reservations
        if res.source == ReservationSource.R2 and res.attendance_opened is False
    )

    return ReportsAnalyticsOut(
        month=effective_month,
        reserved_occupancy_pct=occ.average_occupancy_pct,
        real_occupancy_pct=occ.real_occupancy_pct,
        no_show_gap_pct=no_show_gap,
        r2_unopened_count=max(occ.unopened_r2_sessions_count, r2_unopened_all),
        total_booked_hours=occ.total_booked_hours,
        sla_compliance_pct=sla_pct,
        cumulative_maintenance_cost_dzd=round(maint_cost, 2),
        blocs=blocs_out,
        space_types=space_types_out,
        usage_types=usage_types_out,
        peak_hours=[
            {"hour": b.hour, "confirmed_slots": b.confirmed_slots}
            for b in occ.peak_hours_histogram
        ],
        top_rooms=top_rooms,
        bottom_rooms=bottom_rooms,
    )
