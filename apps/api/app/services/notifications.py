import uuid
from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import Notification, NotificationChannel

ENTITY_TARGET_URLS: dict[str, str] = {
    "reservation": "/reservations",
    "maintenance_ticket": "/maintenance",
    "room_attribution": "/attribution",
    "inventory_item": "/inventory",
    "room": "/map",
}


async def create_user_notifications(
    db: AsyncSession,
    *,
    user_ids: list[uuid.UUID],
    title: str,
    body: str,
    metadata: dict[str, Any] | None = None,
    target_url: str | None = None,
    include_email: bool = True,
    include_sms_mock: bool = False,
) -> None:
    channels = [NotificationChannel.IN_APP]
    if include_email:
        channels.append(NotificationChannel.EMAIL)
    if include_sms_mock:
        channels.append(NotificationChannel.SMS_MOCK)

    payload = dict(metadata or {})
    if target_url:
        payload["target_url"] = target_url
    elif "target_url" not in payload:
        entity_type = str(payload.get("entity_type") or "")
        payload["target_url"] = ENTITY_TARGET_URLS.get(entity_type, "/dashboard")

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
                    metadata_payload=payload,
                    is_read=False,
                )
            )
