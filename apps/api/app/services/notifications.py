import uuid
from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import Notification, NotificationChannel


async def create_user_notifications(
    db: AsyncSession,
    *,
    user_ids: list[uuid.UUID],
    title: str,
    body: str,
    metadata: dict[str, Any] | None = None,
    include_email: bool = True,
    include_sms_mock: bool = False,
) -> None:
    channels = [NotificationChannel.IN_APP]
    if include_email:
        channels.append(NotificationChannel.EMAIL)
    if include_sms_mock:
        channels.append(NotificationChannel.SMS_MOCK)

    seen_users: set[uuid.UUID] = set()
    for user_id in user_ids:
        if user_id in seen_users:
            continue
        seen_users.add(user_id)
        for channel in channels:
            db.add(
                Notification(
                    user_id=user_id,
                    channel=channel,
                    title=title,
                    body=body,
                    metadata_payload=metadata or {},
                    is_read=False,
                )
            )
