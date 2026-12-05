import uuid
from datetime import datetime
from typing import Any, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import and_, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.security import get_current_user
from app.db import get_db
from app.models import Notification, NotificationChannel, User

router = APIRouter(
    prefix="/api/v1/notifications",
    tags=["Notifications"],
)


class NotificationOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    channel: NotificationChannel
    title: str
    body: str
    metadata: dict[str, Any]
    target_url: Optional[str] = None
    is_read: bool
    created_at: datetime


class NotificationFeedResponse(BaseModel):
    items: list[NotificationOut]
    unread_count: int


class NotificationReadAllResponse(BaseModel):
    updated: int


def _to_out(row: Notification) -> NotificationOut:
    meta = row.metadata_payload or {}
    return NotificationOut(
        id=row.id,
        user_id=row.user_id,
        channel=row.channel,
        title=row.title,
        body=row.body,
        metadata=meta,
        target_url=meta.get("target_url"),
        is_read=row.is_read,
        created_at=row.created_at,
    )


@router.get("", response_model=NotificationFeedResponse)
async def list_notifications(
    unread_only: bool = False,
    channel: Optional[NotificationChannel] = None,
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationFeedResponse:
    conditions = [Notification.user_id == current_user.id]
    if unread_only:
        conditions.append(Notification.is_read.is_(False))
    if channel is not None:
        conditions.append(Notification.channel == channel)

    rows = (
        (
            await db.execute(
                select(Notification)
                .where(and_(*conditions))
                .order_by(Notification.created_at.desc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    unread_count = int(
        (
            await db.scalar(
                select(func.count(Notification.id)).where(
                    and_(
                        Notification.user_id == current_user.id,
                        Notification.is_read.is_(False),
                    )
                )
            )
        )
        or 0
    )
    return NotificationFeedResponse(
        items=[_to_out(row) for row in rows],
        unread_count=unread_count,
    )


@router.patch("/read-all", response_model=NotificationReadAllResponse)
async def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationReadAllResponse:
    result = await db.execute(
        update(Notification)
        .where(
            and_(
                Notification.user_id == current_user.id,
                Notification.is_read.is_(False),
            )
        )
        .values(is_read=True)
    )
    await db.commit()
    return NotificationReadAllResponse(updated=int(result.rowcount or 0))


@router.patch("/{notification_id}/read", response_model=NotificationOut)
async def mark_notification_read(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationOut:
    row = (
        await db.execute(
            select(Notification).where(
                and_(
                    Notification.id == notification_id,
                    Notification.user_id == current_user.id,
                )
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "NOTIFICATION_NOT_FOUND",
                "message": "Notification introuvable.",
            },
        )
    row.is_read = True
    await db.commit()
    await db.refresh(row)
    return _to_out(row)
