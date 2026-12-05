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
    MaintenanceTicket,
    PropertyUnit,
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


@router.get("", response_model=list[ArbitrageProposalDetailOut])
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

    if not rows:
        return []

    building_ids = {
        rm.building_id
        for _, _, orig, target in rows
        for rm in (orig, target)
        if rm.building_id is not None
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

    trigger_res_ids = {
        prop.trigger_ref_id
        for prop, _, _, _ in rows
        if prop.trigger_type == ArbitrageTriggerType.PRIORITY_OVERRIDE
    }
    trigger_res_by_id: dict[uuid.UUID, Reservation] = {}
    if trigger_res_ids:
        t_res = (
            (
                await db.execute(
                    select(Reservation).where(
                        Reservation.id.in_(trigger_res_ids)
                    )
                )
            )
            .scalars()
            .all()
        )
        trigger_res_by_id = {r.id: r for r in t_res}

    trigger_ticket_ids = {
        prop.trigger_ref_id
        for prop, _, _, _ in rows
        if prop.trigger_type == ArbitrageTriggerType.MAINTENANCE_BLOCK
    }
    tickets_by_id: dict[uuid.UUID, MaintenanceTicket] = {}
    if trigger_ticket_ids:
        t_rows = (
            (
                await db.execute(
                    select(MaintenanceTicket).where(
                        MaintenanceTicket.id.in_(trigger_ticket_ids)
                    )
                )
            )
            .scalars()
            .all()
        )
        tickets_by_id = {tk.id: tk for tk in t_rows}

    user_ids = {res.requester_id for _, res, _, _ in rows} | {
        r.requester_id for r in trigger_res_by_id.values()
    }
    users_by_id: dict[uuid.UUID, User] = {}
    if user_ids:
        u_rows = (
            (await db.execute(select(User).where(User.id.in_(user_ids))))
            .scalars()
            .all()
        )
        users_by_id = {u.id: u for u in u_rows}

    results: list[ArbitrageProposalDetailOut] = []
    for prop, res, orig, target in rows:
        t_res_obj = trigger_res_by_id.get(prop.trigger_ref_id)
        t_ticket_obj = tickets_by_id.get(prop.trigger_ref_id)
        priority_motif = (
            t_res_obj.motif
            if t_res_obj is not None
            else (
                f"Maintenance bloquante ({t_ticket_obj.ticket_number})"
                if t_ticket_obj is not None
                else None
            )
        )
        eq_map = {
            k: bool(v)
            for k, v in (target.equipment or {}).items()
            if isinstance(v, bool)
        }
        disp_user = users_by_id.get(res.requester_id)
        prio_user = (
            users_by_id.get(t_res_obj.requester_id)
            if t_res_obj is not None
            else None
        )
        results.append(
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
                priority_motif=priority_motif,
                priority_usage_type=(
                    t_res_obj.usage_type if t_res_obj is not None else None
                ),
                priority_headcount=(
                    t_res_obj.headcount if t_res_obj is not None else None
                ),
                original_bloc_name=(
                    units_by_id[orig.building_id].name
                    if orig.building_id and orig.building_id in units_by_id
                    else None
                ),
                proposed_bloc_name=(
                    units_by_id[target.building_id].name
                    if target.building_id and target.building_id in units_by_id
                    else None
                ),
                proposed_room_equipment=eq_map,
                displaced_requester_role=(
                    disp_user.role.value if disp_user is not None else None
                ),
                priority_requester_role=(
                    prio_user.role.value if prio_user is not None else None
                ),
            )
        )
    return results


@router.post(
    "/{proposal_id}/approve",
    response_model=ArbitrageExecuteResponse,
)
async def approve_arbitrage_direct(
    proposal_id: uuid.UUID,
    current_user: User = Depends(
        require_roles(UserRole.A3, UserRole.N1, UserRole.N2, UserRole.N3)
    ),
    db: AsyncSession = Depends(get_db),
) -> ArbitrageExecuteResponse:
    return await execute_arbitrage_proposal(
        db,
        actor=current_user,
        proposal_id=proposal_id,
        action="approve",
    )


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
