import uuid
from typing import Literal, Optional
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased
from app.core.security import require_roles
from app.db import get_db
from app.models import (
    ArbitrageProposal,
    ArbitrageStatus,
    ArbitrageTriggerType,
    Reservation,
    Room,
    User,
    UserRole,
)
from app.services.domino_arbitrage import (
    ArbitrageExecuteResponse,
    ArbitrageProposalDetailOut,
    execute_arbitrage_proposal,
)

router = APIRouter(
    prefix="/api/v1/arbitrage",
    tags=["Add-on A · Domino Arbitrage Agent"],
)


class ArbitrageExecuteRequest(BaseModel):
    action: Literal["approve", "reject"]
    reason: Optional[str] = None


@router.get("/proposals", response_model=list[ArbitrageProposalDetailOut])
async def list_arbitrage_proposals(
    status_filter: Optional[ArbitrageStatus] = Query(
        default=ArbitrageStatus.PENDING, alias="status"
    ),
    trigger_type: Optional[ArbitrageTriggerType] = None,
    current_user: User = Depends(
        require_roles(UserRole.A3, UserRole.N1, UserRole.N2, UserRole.N3)
    ),
    db: AsyncSession = Depends(get_db),
) -> list[ArbitrageProposalDetailOut]:
    orig_room = aliased(Room)
    prop_room = aliased(Room)
    conditions = []
    if status_filter is not None:
        conditions.append(ArbitrageProposal.status == status_filter)
    if trigger_type is not None:
        conditions.append(ArbitrageProposal.trigger_type == trigger_type)

    where_clause = and_(*conditions) if conditions else True
    rows = (
        await db.execute(
            select(ArbitrageProposal, Reservation, orig_room, prop_room)
            .join(
                Reservation,
                ArbitrageProposal.displaced_reservation_id == Reservation.id,
            )
            .join(orig_room, Reservation.room_id == orig_room.id)
            .join(prop_room, ArbitrageProposal.proposed_room_id == prop_room.id)
            .where(where_clause)
            .order_by(ArbitrageProposal.created_at.desc())
        )
    ).all()

    return [
        ArbitrageProposalDetailOut(
            id=prop.id,
            trigger_type=prop.trigger_type,
            trigger_ref_id=prop.trigger_ref_id,
            status=prop.status,
            created_at=prop.created_at,
            resolved_by=prop.resolved_by,
            displaced_reservation_id=res.id,
            displaced_usage_type=res.usage_type,
            displaced_motif=res.motif,
            displaced_headcount=res.headcount,
            original_room_id=orig.id,
            original_room_code=orig.code,
            original_start=res.start_time,
            original_end=res.end_time,
            proposed_room_id=target.id,
            proposed_room_code=target.code,
            proposed_room_max_capacity=target.max_capacity,
            proposed_start=prop.proposed_start,
            proposed_end=prop.proposed_end,
            same_building=(orig.building_id == target.building_id),
            ai_reasoning=prop.ai_reasoning,
        )
        for prop, res, orig, target in rows
    ]


@router.post(
    "/proposals/{proposal_id}/execute",
    response_model=ArbitrageExecuteResponse,
)
async def execute_arbitrage(
    proposal_id: uuid.UUID,
    body: ArbitrageExecuteRequest,
    current_user: User = Depends(
        require_roles(UserRole.A3, UserRole.N1, UserRole.N2, UserRole.N3)
    ),
    db: AsyncSession = Depends(get_db),
) -> ArbitrageExecuteResponse:
    return await execute_arbitrage_proposal(
        db,
        actor=current_user,
        proposal_id=proposal_id,
        action=body.action,
        reason=body.reason,
    )
