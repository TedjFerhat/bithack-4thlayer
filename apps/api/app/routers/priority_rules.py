import uuid
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.security import get_current_user, require_roles, write_audit_log
from app.db import get_db
from app.models import PriorityRule, ReservationUsageType, User, UserRole

router = APIRouter(
    prefix="/api/v1/priority-rules",
    tags=["Gouvernance · Règles de Priorité"],
)


class PriorityRuleOut(BaseModel):
    id: uuid.UUID
    usage_type: ReservationUsageType
    rank: int
    auto_approve: bool
    updated_by: Optional[uuid.UUID]
    updated_at: datetime


class PriorityRuleUpdateRequest(BaseModel):
    rank: Optional[int] = Field(default=None, ge=1, le=5)
    auto_approve: Optional[bool] = None


def _to_out(rule: PriorityRule) -> PriorityRuleOut:
    return PriorityRuleOut(
        id=rule.id,
        usage_type=rule.usage_type,
        rank=rule.rank,
        auto_approve=rule.auto_approve,
        updated_by=rule.updated_by,
        updated_at=rule.updated_at,
    )


@router.get("", response_model=list[PriorityRuleOut])
async def list_priority_rules(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[PriorityRuleOut]:
    rows = (
        (
            await db.execute(
                select(PriorityRule).order_by(PriorityRule.rank.asc())
            )
        )
        .scalars()
        .all()
    )
    return [_to_out(row) for row in rows]


@router.patch("/{rule_id}", response_model=PriorityRuleOut)
async def update_priority_rule(
    rule_id: uuid.UUID,
    body: PriorityRuleUpdateRequest,
    current_user: User = Depends(require_roles(UserRole.N3)),
    db: AsyncSession = Depends(get_db),
) -> PriorityRuleOut:
    rule = (
        await db.execute(
            select(PriorityRule).where(PriorityRule.id == rule_id)
        )
    ).scalar_one_or_none()
    if rule is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "PRIORITY_RULE_NOT_FOUND",
                "message": "Règle de priorité introuvable.",
            },
        )
    if body.rank is not None:
        rule.rank = body.rank
    if body.auto_approve is not None:
        rule.auto_approve = body.auto_approve
    rule.updated_by = current_user.id

    await write_audit_log(
        db,
        actor_id=current_user.id,
        action="priority_rule.updated",
        entity_type="priority_rule",
        entity_id=rule.id,
        payload={
            "usage_type": rule.usage_type.value,
            "rank": rule.rank,
            "auto_approve": rule.auto_approve,
        },
    )
    await db.commit()
    await db.refresh(rule)
    return _to_out(rule)
