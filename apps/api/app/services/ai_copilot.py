import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Literal, Optional
from pydantic import BaseModel
from sqlalchemy import and_, exists, not_, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import (
    PropertyUnit,
    PropertyUnitType,
    Reservation,
    ReservationStatus,
    ReservationUsageType,
    Room,
    RoomSpaceType,
    RoomStatus,
    User,
    UserRole,
)
from app.services.ubma_llm import call_ubma_deepseek_json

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
    building_name: Optional[str] = None
    diploma_program: Optional[str] = None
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
    if any(k in lowered for k in ("vp", "vidéoprojecteur", "videoprojecteur", "data show", "datashow", "projector", "عارض", "بروجكتور")):
        equipment.append("vp")
    if any(k in lowered for k in ("tbi", "interactif", "smartboard", "سبورة تفاعلية")):
        equipment.append("tbi")
    if any(k in lowered for k in ("clim", "climatisation", "climatiseur", "air cond", "ac ", "مكيف", "تكييف")):
        equipment.append("clim")
    if any(k in lowered for k in ("pmr", "handicap", "wheelchair", "accessible", "ذوي الاحتياجات", "إعاقة")):
        equipment.append("pmr")
    if any(k in lowered for k in ("réseau", "reseau", "wifi", "internet", "شبكة")):
        equipment.append("reseau")

    space_type: RoomSpaceType | None = None
    if user_role == UserRole.N4:
        space_type = RoomSpaceType.LABO_PEDAGOGIQUE
    elif any(k in lowered for k in ("amphi", "amphithéâtre", "amphitheatre", "kbira", "مدرج")):
        space_type = RoomSpaceType.AMPHITHEATRE
    elif any(k in lowered for k in ("labo", "laboratoire", "مخبر")):
        space_type = RoomSpaceType.LABO_PEDAGOGIQUE
    elif any(k in lowered for k in ("tp", "informatique", "travaux pratiques")):
        space_type = RoomSpaceType.TP
    elif any(k in lowered for k in ("visio", "visioconférence", "visioconference")):
        space_type = RoomSpaceType.VISIOCONFERENCE
    elif any(k in lowered for k in ("td", "travaux dirigés")):
        space_type = RoomSpaceType.TD

    building_name: str | None = None
    if "bloc h" in lowered:
        building_name = "Bloc H"
    elif "bloc j" in lowered:
        building_name = "Bloc J"
    elif "bloc k" in lowered:
        building_name = "Bloc K"
    elif "informatique" in lowered:
        building_name = "Département Informatique"
    elif "électronique" in lowered or "electronique" in lowered:
        building_name = "Département Électronique"

    diploma_program: str | None = None
    if "miage" in lowered:
        diploma_program = "MIAGE L2"
    elif "double diplomation" in lowered:
        diploma_program = "Double Diplomation L2"

    now_local = datetime.now(ALGIERS_TZ).replace(second=0, microsecond=0)
    if any(k in lowered for k in ("demain", "ghodwa", "tomorrow", "غدا", "غدًا")):
        target_date = (now_local + timedelta(days=1)).replace(hour=0, minute=0)
    else:
        target_date = now_local.replace(hour=0, minute=0)

    hour_match = HOUR_RANGE_PATTERN.search(query)
    if hour_match:
        h1 = max(8, min(19, int(hour_match.group(1))))
        m1 = int(hour_match.group(2) or 0)
        h2 = max(h1 + 1, min(20, int(hour_match.group(3))))
        m2 = int(hour_match.group(4) or 0)
        available_start = target_date.replace(hour=h1, minute=m1)
        available_end = target_date.replace(hour=h2, minute=m2)
    elif any(k in lowered for k in ("matin", "sbah", "morning", "صباح")):
        available_start = target_date.replace(hour=8, minute=0)
        available_end = target_date.replace(hour=10, minute=0)
        if available_start <= now_local:
            available_start = target_date.replace(hour=10, minute=0)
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
        building_name=building_name,
        diploma_program=diploma_program,
        available_start=available_start,
        available_end=available_end,
        usage_type=usage_type,
    )


async def _try_llm_parse(
    *,
    query: str,
    locale: str,
    user_role: UserRole,
    live_context: dict[str, Any],
) -> tuple[CopilotParsedFilters, str | None] | None:
    now_iso = datetime.now(ALGIERS_TZ).isoformat()
    task_instruction = (
        "Extrais les filtres de recherche de salle UBMA en JSON strict avec exactement ces clés :\n"
        "- min_capacity (int|null)\n"
        "- equipment (tableau parmi: vp, tbi, clim, pmr, reseau)\n"
        "- space_type (amphitheatre|td|tp|labo_pedagogique|reunion|visioconference|espace_sportif|null)\n"
        "- building_name (Bloc H|Bloc J|Bloc K|Département Informatique|Département Électronique|null)\n"
        "- diploma_program (MIAGE L2|Double Diplomation L2|null)\n"
        "- available_start (ISO8601 avec +01:00|null)\n"
        "- available_end (ISO8601 avec +01:00|null)\n"
        "- usage_type (cours_regulier|examen|evenement|reunion|usage_libre)\n"
        "- assistant_message (réponse brève et utile dans la langue demandée, sans inventer de code salle)\n"
        f"Heure actuelle (UTC+01:00): {now_iso}."
    )
    user_payload = (
        f"Locale: {locale}\n"
        f"Rôle utilisateur: {user_role.value}\n"
        f"Requête: {query}\n"
        f"Contexte campus DB en direct: {live_context}"
    )
    raw = await call_ubma_deepseek_json(
        task_instruction=task_instruction,
        user_payload=user_payload,
        temperature=0.1,
    )
    if raw is None:
        return None
    try:
        assistant_msg = raw.pop("assistant_message", None)
        parsed = CopilotParsedFilters.model_validate(raw)
        allowed_eq = {"vp", "tbi", "clim", "pmr", "reseau"}
        parsed.equipment = [eq for eq in parsed.equipment if eq in allowed_eq]
        if user_role == UserRole.A1:
            parsed.usage_type = ReservationUsageType.USAGE_LIBRE
        if user_role == UserRole.N4:
            parsed.space_type = RoomSpaceType.LABO_PEDAGOGIQUE
        msg_str = str(assistant_msg).strip() if assistant_msg else None
        return parsed, msg_str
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
    building_name_by_id = {b.id: b.name for b in buildings}
    sample_rooms = (
        (
            await db.execute(
                select(Room).order_by(Room.code.asc()).limit(40)
            )
        )
        .scalars()
        .all()
    )
    live_context = {
        "buildings": [
            {"code": b.code, "name": b.name} for b in buildings
        ],
        "rooms": [
            {
                "code": r.code,
                "name": r.name,
                "building": building_name_by_id.get(r.building_id, ""),
                "space_type": r.space_type.value,
                "max_capacity": r.max_capacity,
                "diploma_programs": (r.equipment or {}).get(
                    "diploma_programs", []
                ),
                "status": r.status.value,
            }
            for r in sample_rooms
        ],
    }

    llm_outcome = await _try_llm_parse(
        query=query,
        locale=locale,
        user_role=user.role,
        live_context=live_context,
    )
    provider: Literal["llm", "deterministic_fallback"] = (
        "llm" if llm_outcome is not None else "deterministic_fallback"
    )
    if llm_outcome is not None:
        filters, llm_message = llm_outcome
    else:
        filters = _parse_deterministic(query, user.role)
        llm_message = None

    conditions: list[Any] = [Room.status == RoomStatus.DISPONIBLE]
    if filters.space_type is not None:
        conditions.append(Room.space_type == filters.space_type)
    if filters.min_capacity is not None:
        conditions.append(Room.max_capacity >= filters.min_capacity)
    if filters.building_name:
        needle = filters.building_name.strip().lower()
        matched_building_ids = [
            b.id
            for b in buildings
            if needle in b.name.lower() or needle in b.code.lower()
        ]
        if matched_building_ids:
            conditions.append(Room.building_id.in_(matched_building_ids))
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
                .limit(20)
            )
        )
        .scalars()
        .all()
    )

    if filters.diploma_program:
        dip_needle = filters.diploma_program.strip().lower()
        diploma_matched = [
            r
            for r in rows
            if any(
                dip_needle in str(d).lower()
                for d in ((r.equipment or {}).get("diploma_programs") or [])
            )
        ]
        if diploma_matched:
            rows = diploma_matched

    rows = rows[:5]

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

    fallback_message = _build_assistant_message(locale, filters, rooms_out)
    final_message = (
        llm_message if (llm_message and rooms_out) else fallback_message
    )

    return CopilotResponse(
        intent="room_search_and_prefill",
        provider=provider,
        parsed_filters=filters,
        rooms=rooms_out,
        suggested_booking=suggested,
        assistant_message=final_message,
    )
