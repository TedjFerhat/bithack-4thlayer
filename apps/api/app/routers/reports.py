from datetime import datetime, timezone
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.security import require_roles
from app.db import get_db
from app.models import User, UserRole
from app.services.reports import (
    AnnualStateReportOut,
    HeritageUnitNode,
    OccupancyReportOut,
    build_heritage_tree,
    compute_annual_state_report,
    compute_occupancy_report,
    render_annual_state_pdf,
    render_occupancy_csv,
    render_occupancy_pdf,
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
