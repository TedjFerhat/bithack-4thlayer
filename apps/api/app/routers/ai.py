import uuid
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Request, status
from starlette.datastructures import UploadFile as StarletteUploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.security import get_current_user
from app.db import get_db
from app.models import Room, User
from app.services.ai_copilot import CopilotResponse, run_copilot_query
from app.services.uploads import save_uploaded_photo
from app.services.vision_triage import VisionTriageResponse, run_vision_triage

router = APIRouter(
    prefix="/api/v1/ai",
    tags=["Add-ons A & B · Copilot ⌘K & Vision Triage"],
)


class CopilotQueryRequest(BaseModel):
    query: str = Field(min_length=2, max_length=500)
    locale: Literal["fr", "ar", "en"] = "fr"


@router.post("/copilot", response_model=CopilotResponse)
async def ai_copilot_search(
    body: CopilotQueryRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CopilotResponse:
    return await run_copilot_query(
        db,
        user=current_user,
        query=body.query,
        locale=body.locale,
    )


@router.post("/vision-triage", response_model=VisionTriageResponse)
async def ai_vision_triage(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> VisionTriageResponse:
    content_type = request.headers.get("content-type", "").lower()
    note: str | None = None
    photo_url: str | None = None
    photo_bytes: bytes | None = None
    photo_mime: str | None = None

    if "multipart/form-data" in content_type:
        form = await request.form()
        raw_room_id = form.get("room_id")
        raw_note = form.get("note")
        note = str(raw_note).strip() if raw_note is not None else None
        uploaded = form.get("photo")
        if isinstance(uploaded, StarletteUploadFile) and uploaded.filename:
            photo_record, photo_bytes, photo_mime = await save_uploaded_photo(
                uploaded
            )
            photo_url = photo_record["url"]
    else:
        payload = await request.json()
        raw_room_id = payload.get("room_id")
        raw_note = payload.get("note")
        note = str(raw_note).strip() if raw_note is not None else None

    try:
        room_id = uuid.UUID(str(raw_room_id))
    except (ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "INVALID_ROOM_ID", "message": "room_id invalide."},
        ) from exc

    room = (
        await db.execute(select(Room).where(Room.id == room_id))
    ).scalar_one_or_none()
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ROOM_NOT_FOUND", "message": "Salle introuvable."},
        )

    return await run_vision_triage(
        db,
        room=room,
        note=note,
        photo_url=photo_url,
        photo_bytes=photo_bytes,
        photo_mime=photo_mime,
    )
