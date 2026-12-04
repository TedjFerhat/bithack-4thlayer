import json
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Literal, Optional
import httpx
from pydantic import BaseModel
from sqlalchemy import and_, exists, not_, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import (
    Reservation,
    ReservationStatus,
    ReservationUsageType,
    Room,
    RoomSpaceType,
    RoomStatus,
    User,
    UserRole,
)

ALGIERS_TZ = timezone(timedelta(hours=1))

CAPACITY_PATTERN = re.compile(
    r"(\d{1,4})\s*(?:places?|personnes?|étudiants?|etudiants?|seats?|people|students?|مقعد|مقاعد|طالب|طلاب|شخص|أشخاص)?",
    re.IGNORECASE,
)
HOUR_RANGE_PATTERN = re.compile(
    r"(\d{1,2})(?:h|:(\d{2}))?\s*(?:-|à|a|to|إلى)\s*(\d{1,2})(?:h|:(\d{2}))?",
    re.IGNORECASE,
)


class CopilotParsedFilters(BaseModel):
    min_capacity: Optional[int] = None
    equipment: list[str] = []
    space_type: Optional[RoomSpaceType] = None
    available_start: Optional[datetime] = None
    available_end: Optional[datetime] = None
    usage_type: ReservationUsageType = ReservationUsageType.REUNION


class CopilotRoomOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    building_id: uuid.UUID
    space_type: RoomSpaceType
    max_capacity: int
    equipment: dict[str, bool]
    status: RoomStatus


class CopilotSuggestedBooking(BaseModel):
    room_id: uuid.UUID
    room_code: str
    start_time: datetime
    end_time: datetime
    headcount: int
    usage_type: ReservationUsageType
    required_equipment: dict[str, bool]


class CopilotResponse(BaseModel):
    intent: str
    provider: Literal["llm", "deterministic_fallback"]
    parsed_filters: CopilotParsedFilters
    rooms: list[CopilotRoomOut]
    suggested_booking: Optional[CopilotSuggestedBooking] = None
    assistant_message: str


def _parse_deterministic(
    query: str, user_role: UserRole
) -> CopilotParsedFilters:
    lowered = query.lower()

    min_capacity: int | None = None
    for match in CAPACITY_PATTERN.finditer(query):
        num = int(match.group(1))
        if 5 <= num <= 1000:
            min_capacity = num
            break

    equipment: list[str] = []
    if any(k in lowered for k in ("vp", "vidéoprojecteur", "videoprojecteur", "projector", "عارض", "بروجكتور")):
        equipment.append("vp")
    if any(k in lowered for k in ("tbi", "interactif", "smartboard", "سبورة تفاعلية")):
        equipment.append("tbi")
    if any(k in lowered for k in ("clim", "climatisation", "air cond", "ac ", "مكيف", "تكييف")):
        equipment.append("clim")
    if any(k in lowered for k in ("pmr", "handicap", "wheelchair", "accessible", "ذوي الاحتياجات", "إعاقة")):
        equipment.append("pmr")
    if any(k in lowered for k in ("réseau", "reseau", "wifi", "internet", "شبكة")):
        equipment.append("reseau")

    space_type: RoomSpaceType | None = None
    if user_role == UserRole.N4:
        space_type = RoomSpaceType.LABO_PEDAGOGIQUE
    elif any(k in lowered for k in ("amphi", "amphithéâtre", "amphitheatre", "مدرج")):
        space_type = RoomSpaceType.AMPHITHEATRE
    elif any(k in lowered for k in ("labo", "laboratoire", "lab", "مخبر")):
        space_type = RoomSpaceType.LABO_PEDAGOGIQUE
    elif any(k in lowered for k in ("visio", "visioconférence", "visioconference", "تحاضر")):
        space_type = RoomSpaceType.VISIOCONFERENCE
    elif any(k in lowered for k in ("sport", "sportif", "رياض")):
        space_type = RoomSpaceType.ESPACE_SPORTIF
    elif re.search(r"\btp\b|تطبيقية", lowered):
        space_type = RoomSpaceType.TP
    elif re.search(r"\btd\b|موجهة", lowered):
        space_type = RoomSpaceType.TD
    elif any(k in lowered for k in ("réunion", "reunion", "meeting", "اجتماع")):
        space_type = RoomSpaceType.REUNION

    now_local = datetime.now(ALGIERS_TZ)
    day_delta = 0
    if any(k in lowered for k in ("après-demain", "apres-demain", "day after tomorrow", "بعد غد")):
        day_delta = 2
    elif any(k in lowered for k in ("demain", "tomorrow", "غدا", "غداً")):
        day_delta = 1
    elif any(k in lowered for k in ("aujourd'hui", "aujourdhui", "today", "اليوم")):
        day_delta = 0
    else:
        day_delta = 1

    target_date = (now_local + timedelta(days=day_delta)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )

    hour_match = HOUR_RANGE_PATTERN.search(lowered)
    if hour_match:
        h1 = max(0, min(23, int(hour_match.group(1))))
        m1 = int(hour_match.group(2) or "0")
        h2 = max(0, min(23, int(hour_match.group(3))))
        m2 = int(hour_match.group(4) or "0")
        available_start = target_date.replace(hour=h1, minute=m1)
        available_end = target_date.replace(hour=h2, minute=m2)
        if available_end <= available_start:
            available_end = available_start + timedelta(hours=2)
    elif any(k in lowered for k in ("après-midi", "apres-midi", "afternoon", "مساء")):
        available_start = target_date.replace(hour=14, minute=0)
        available_end = target_date.replace(hour=16, minute=0)
    else:
        available_start = target_date.replace(hour=8, minute=0)
        available_end = target_date.replace(hour=10, minute=0)

    if user_role == UserRole.A1:
        usage_type = ReservationUsageType.USAGE_LIBRE
    elif any(k in lowered for k in ("examen", "exam", "اختبار", "امتحان")):
        usage_type = ReservationUsageType.EXAMEN
    elif any(k in lowered for k in ("cours", "lecture", "course", "درس", "محاضرة")):
        usage_type = ReservationUsageType.COURS_REGULIER
    elif any(k in lowered for k in ("événement", "evenement", "event", "colloque", "ندوة", "مؤتمر")):
        usage_type = ReservationUsageType.EVENEMENT
    elif any(k in lowered for k in ("libre", "révision", "revision", "study", "مراجعة")):
        usage_type = ReservationUsageType.USAGE_LIBRE
    else:
        usage_type = ReservationUsageType.REUNION

    return CopilotParsedFilters(
        min_capacity=min_capacity,
        equipment=equipment,
        space_type=space_type,
        available_start=available_start,
        available_end=available_end,
        usage_type=usage_type,
    )


async def _try_llm_parse(
    query: str, locale: str, user_role: UserRole
) -> CopilotParsedFilters | None:
    api_key = os.getenv("AI_API_KEY", "").strip()
    if not api_key:
        return None
    base_url = os.getenv("AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("AI_TEXT_MODEL", "gpt-4o-mini")
    now_iso = datetime.now(ALGIERS_TZ).isoformat()
    system_prompt = (
        "Extract campus room search filters as strict JSON with keys: "
        "min_capacity (int|null), equipment (array of vp,tbi,clim,pmr,reseau), "
        "space_type (amphitheatre|td|tp|labo_pedagogique|reunion|visioconference|espace_sportif|null), "
        "available_start (ISO8601|null), available_end (ISO8601|null), "
        "usage_type (cours_regulier|examen|evenement|reunion|usage_libre). "
        f"Reference time (UTC+01:00): {now_iso}."
    )
    try:
        async with httpx.AsyncClient(timeout=3.5) as client:
            res = await client.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": f"[{locale}] {query}"},
                    ],
                },
            )
        if res.status_code != 200:
            return None
        content = res.json()["choices"][0]["message"]["content"]
        parsed = CopilotParsedFilters.model_validate(json.loads(content))
        if user_role == UserRole.A1:
            parsed.usage_type = ReservationUsageType.USAGE_LIBRE
        if user_role == UserRole.N4:
            parsed.space_type = RoomSpaceType.LABO_PEDAGOGIQUE
        return parsed
    except Exception:
        return None


def _build_assistant_message(
    locale: str,
    filters: CopilotParsedFilters,
    rooms: list[CopilotRoomOut],
) -> str:
    cap_txt = f"{filters.min_capacity}+" if filters.min_capacity else ""
    eq_txt = ", ".join(filters.equipment) if filters.equipment else "—"
    if locale == "ar":
        if not rooms:
            return "لم يتم العثور على قاعات مطابقة في هذه الفترة الزمنية."
        return f"تم العثور على {len(rooms)} قاعة مطابقة ({cap_txt} · {eq_txt}). الاقتراح الأول: {rooms[0].code}."
    if locale == "en":
        if not rooms:
            return "No compatible rooms found for the requested time window."
        return f"Found {len(rooms)} compatible room(s) ({cap_txt} · {eq_txt}). Suggested: {rooms[0].code}."
    if not rooms:
        return "Aucune salle compatible disponible sur ce créneau."
    return f"{len(rooms)} salle(s) compatible(s) trouvée(s) ({cap_txt} · {eq_txt}). Proposition : {rooms[0].code}."


async def run_copilot_query(
    db: AsyncSession,
    *,
    user: User,
    query: str,
    locale: str,
) -> CopilotResponse:
    llm_filters = await _try_llm_parse(query, locale, user.role)
    provider: Literal["llm", "deterministic_fallback"] = (
        "llm" if llm_filters is not None else "deterministic_fallback"
    )
    filters = llm_filters or _parse_deterministic(query, user.role)

    conditions: list[Any] = [Room.status == RoomStatus.DISPONIBLE]
    if filters.space_type is not None:
        conditions.append(Room.space_type == filters.space_type)
    if filters.min_capacity is not None:
        conditions.append(Room.max_capacity >= filters.min_capacity)
    if filters.equipment:
        eq_dict = {flag: True for flag in filters.equipment}
        conditions.append(Room.equipment.cast(JSONB).contains(eq_dict))
    if filters.available_start is not None and filters.available_end is not None:
        overlap_subquery = select(Reservation.id).where(
            and_(
                Reservation.room_id == Room.id,
                Reservation.status == ReservationStatus.CONFIRMEE,
                Reservation.start_time < filters.available_end,
                Reservation.end_time > filters.available_start,
            )
        )
        conditions.append(not_(exists(overlap_subquery)))

    rows = (
        (
            await db.execute(
                select(Room)
                .where(and_(*conditions))
                .order_by(Room.max_capacity.asc(), Room.code.asc())
                .limit(5)
            )
        )
        .scalars()
        .all()
    )

    rooms_out = [
        CopilotRoomOut(
            id=r.id,
            code=r.code,
            name=r.name,
            building_id=r.building_id,
            space_type=r.space_type,
            max_capacity=r.max_capacity,
            equipment={
                key: bool((r.equipment or {}).get(key, False))
                for key in ("vp", "tbi", "clim", "pmr", "reseau")
            },
            status=r.status,
        )
        for r in rows
    ]

    suggested: CopilotSuggestedBooking | None = None
    if (
        rooms_out
        and filters.available_start is not None
        and filters.available_end is not None
    ):
        top = rooms_out[0]
        suggested = CopilotSuggestedBooking(
            room_id=top.id,
            room_code=top.code,
            start_time=filters.available_start,
            end_time=filters.available_end,
            headcount=min(
                filters.min_capacity or 20,
                top.max_capacity,
            ),
            usage_type=filters.usage_type,
            required_equipment={flag: True for flag in filters.equipment},
        )

    return CopilotResponse(
        intent="room_search_and_prefill",
        provider=provider,
        parsed_filters=filters,
        rooms=rooms_out,
        suggested_booking=suggested,
        assistant_message=_build_assistant_message(locale, filters, rooms_out),
    )
