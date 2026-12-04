import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Literal, Optional
from pydantic import BaseModel
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import (
    MaintenanceUrgency,
    Reservation,
    ReservationStatus,
    ReservationUsageType,
    Room,
)
from app.services.ubma_llm import call_ubma_deepseek_json

FAULT_COST_ESTIMATES_DZD: dict[str, Decimal] = {
    "mobilier": Decimal("18000.00"),
    "vp": Decimal("35000.00"),
    "reseau": Decimal("45000.00"),
    "tbi": Decimal("65000.00"),
    "electricite": Decimal("85000.00"),
    "clim": Decimal("120000.00"),
}

FAULT_FRENCH_DESCRIPTIONS: dict[str, str] = {
    "clim": "Anomalie détectée sur le système de climatisation / ventilation.",
    "vp": "Défaillance signalée sur le vidéoprojecteur (optique, lampe ou connectique).",
    "tbi": "Dysfonctionnement du tableau blanc interactif (TBI) ou calibration.",
    "reseau": "Panne de connectivité réseau / borne Wi-Fi ou prise RJ45.",
    "electricite": "Défaut électrique détecté (alimentation, disjoncteur ou éclairage).",
    "mobilier": "Dégradation de mobilier pédagogique ou équipement de salle.",
}


class VisionTriageResponse(BaseModel):
    provider: Literal["llm", "deterministic_fallback"]
    room_id: uuid.UUID
    room_code: str
    fault_category: Literal[
        "clim", "vp", "tbi", "reseau", "electricite", "mobilier"
    ]
    description_fr: str
    urgency: MaintenanceUrgency
    exam_escalation_flag: bool
    upcoming_session_type: Optional[ReservationUsageType] = None
    photo_url: Optional[str] = None
    r7_estimated_cost: Decimal
    r7_budget_precheck: Literal["approved", "review_needed"]


def _classify_deterministic(
    note: str | None,
) -> tuple[
    Literal["clim", "vp", "tbi", "reseau", "electricite", "mobilier"],
    str,
    MaintenanceUrgency,
]:
    text = (note or "").lower()
    if any(k in text for k in ("clim", "climatisation", "climatiseur", "chaud", "froid", "ac", "fuite")):
        category: Literal[
            "clim", "vp", "tbi", "reseau", "electricite", "mobilier"
        ] = "clim"
        urgency = MaintenanceUrgency.HAUTE
    elif any(k in text for k in ("vp", "projecteur", "vidéo", "video", "data show", "lampe", "hdmi")):
        category = "vp"
        urgency = MaintenanceUrgency.HAUTE
    elif any(k in text for k in ("tbi", "tableau", "tactile", "stylet")):
        category = "tbi"
        urgency = MaintenanceUrgency.MOYENNE
    elif any(k in text for k in ("réseau", "reseau", "wifi", "rj45", "switch", "internet")):
        category = "reseau"
        urgency = MaintenanceUrgency.MOYENNE
    elif any(k in text for k in ("électri", "electri", "prise", "disjoncteur", "néon", "lumière", "lumiere", "courant")):
        category = "electricite"
        urgency = MaintenanceUrgency.HAUTE
    else:
        category = "mobilier"
        urgency = MaintenanceUrgency.MOYENNE

    base_desc = FAULT_FRENCH_DESCRIPTIONS[category]
    if note and note.strip():
        base_desc = f"{base_desc} Détail signalé : {note.strip()}"
    return category, base_desc, urgency


async def _try_llm_vision_triage(
    *,
    room: Room,
    note: str | None,
    photo_bytes: bytes | None,
    photo_mime: str | None,
    upcoming_session_type: ReservationUsageType | None,
    upcoming_hhmm: str | None,
) -> tuple[
    Literal["clim", "vp", "tbi", "reseau", "electricite", "mobilier"],
    str,
    MaintenanceUrgency,
    Decimal | None,
] | None:
    task_instruction = (
        "Tu effectues le triage technique d'un incident de maintenance UBMAsys.\n"
        "Retourne un JSON strict avec exactement ces clés :\n"
        "- category (clim|vp|tbi|reseau|electricite|mobilier)\n"
        "- technical_description (description technique formelle en français, 1 à 2 phrases)\n"
        "- urgency (basse|moyenne|haute|critique)\n"
        "- r7_estimated_cost (nombre positif en DZD estimant le coût de réparation)"
    )
    image_meta = (
        f"Image jointe ({photo_mime}, {len(photo_bytes)} octets)"
        if photo_bytes is not None and photo_mime is not None
        else "Aucune photo jointe"
    )
    proximity_meta = (
        f"Session imminente (<4h) : {upcoming_session_type.value} à {upcoming_hhmm}"
        if upcoming_session_type is not None
        else "Aucun examen ou cours dans les 4 prochaines heures"
    )
    user_payload = (
        f"Salle: {room.code} — {room.name} ({room.space_type.value}, capacité {room.max_capacity})\n"
        f"Note signalée: {note or 'N/A'}\n"
        f"Pièce jointe: {image_meta}\n"
        f"Contexte planning: {proximity_meta}"
    )

    inline_images = (
        [(photo_mime, photo_bytes)]
        if photo_bytes is not None and photo_mime is not None
        else None
    )
    data = await call_ubma_deepseek_json(
        task_instruction=task_instruction,
        user_payload=user_payload,
        temperature=0.1,
        inline_images=inline_images,
    )
    if data is None:
        return None
    cat = data.get("category") or data.get("fault_category")
    if cat not in FAULT_COST_ESTIMATES_DZD:
        return None
    urg_raw = str(data.get("urgency", "moyenne")).lower()
    urg = (
        MaintenanceUrgency(urg_raw)
        if urg_raw in {"basse", "moyenne", "haute", "critique"}
        else MaintenanceUrgency.MOYENNE
    )
    desc = str(
        data.get("technical_description")
        or data.get("description_fr")
        or FAULT_FRENCH_DESCRIPTIONS[cat]
    ).strip()
    est_cost: Decimal | None = None
    raw_cost = data.get("r7_estimated_cost")
    if raw_cost is not None:
        try:
            numeric_str = re.sub(r"[^0-9.]", "", str(raw_cost))
            if numeric_str:
                parsed_cost = Decimal(numeric_str)
                if parsed_cost > 0:
                    est_cost = parsed_cost.quantize(Decimal("0.01"))
        except (InvalidOperation, ValueError):
            est_cost = None
    return cat, desc, urg, est_cost


async def run_vision_triage(
    db: AsyncSession,
    *,
    room: Room,
    note: str | None,
    photo_url: str | None = None,
    photo_bytes: bytes | None = None,
    photo_mime: str | None = None,
) -> VisionTriageResponse:
    now = datetime.now(timezone.utc)
    horizon = now + timedelta(hours=4)
    upcoming_session = (
        await db.execute(
            select(Reservation)
            .where(
                and_(
                    Reservation.room_id == room.id,
                    Reservation.status == ReservationStatus.CONFIRMEE,
                    Reservation.usage_type.in_(
                        [
                            ReservationUsageType.EXAMEN,
                            ReservationUsageType.COURS_REGULIER,
                        ]
                    ),
                    Reservation.end_time > now,
                    Reservation.start_time <= horizon,
                )
            )
            .order_by(Reservation.priority_rank.asc(), Reservation.start_time.asc())
            .limit(1)
        )
    ).scalar_one_or_none()

    upcoming_type: ReservationUsageType | None = (
        upcoming_session.usage_type if upcoming_session is not None else None
    )
    session_hhmm: str | None = (
        upcoming_session.start_time.astimezone(
            timezone(timedelta(hours=1))
        ).strftime("%H:%M")
        if upcoming_session is not None
        else None
    )

    llm_result = await _try_llm_vision_triage(
        room=room,
        note=note,
        photo_bytes=photo_bytes,
        photo_mime=photo_mime,
        upcoming_session_type=upcoming_type,
        upcoming_hhmm=session_hhmm,
    )
    provider: Literal["llm", "deterministic_fallback"] = (
        "llm" if llm_result is not None else "deterministic_fallback"
    )
    if llm_result is not None:
        category, description_fr, urgency, llm_cost = llm_result
    else:
        category, description_fr, urgency = _classify_deterministic(note)
        llm_cost = None

    exam_escalation_flag = False
    if upcoming_session is not None and upcoming_type is not None:
        exam_escalation_flag = True
        urgency = MaintenanceUrgency.CRITIQUE
        description_fr = (
            f"{description_fr} [ALERTE CRITIQUE : {upcoming_type.value} programmé "
            f"dans moins de 4h ({session_hhmm}) — intervention immédiate requise.]"
        )

    limit_dzd = Decimal(os.getenv("R7_AUTO_APPROVE_LIMIT_DZD", "500000"))
    estimated_cost = llm_cost if llm_cost is not None else FAULT_COST_ESTIMATES_DZD[category]
    if note and any(
        k in note.lower() for k in ("remplacement complet", "centrale", "transformateur")
    ):
        estimated_cost = Decimal("620000.00")

    precheck: Literal["approved", "review_needed"] = (
        "approved" if estimated_cost <= limit_dzd else "review_needed"
    )

    return VisionTriageResponse(
        provider=provider,
        room_id=room.id,
        room_code=room.code,
        fault_category=category,
        description_fr=description_fr,
        urgency=urgency,
        exam_escalation_flag=exam_escalation_flag,
        upcoming_session_type=upcoming_type,
        photo_url=photo_url,
        r7_estimated_cost=estimated_cost,
        r7_budget_precheck=precheck,
    )
