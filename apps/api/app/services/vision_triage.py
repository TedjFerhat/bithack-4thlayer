import base64
import json
import os
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal, Optional
import httpx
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
    if any(k in text for k in ("clim", "climatisation", "chaud", "froid", "ac", "fuite")):
        category: Literal[
            "clim", "vp", "tbi", "reseau", "electricite", "mobilier"
        ] = "clim"
        urgency = MaintenanceUrgency.HAUTE
    elif any(k in text for k in ("vp", "projecteur", "vidéo", "video", "lampe", "hdmi")):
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
    note: str | None,
    photo_bytes: bytes | None,
    photo_mime: str | None,
) -> tuple[
    Literal["clim", "vp", "tbi", "reseau", "electricite", "mobilier"],
    str,
    MaintenanceUrgency,
] | None:
    api_key = os.getenv("AI_API_KEY", "").strip()
    if not api_key:
        return None
    base_url = os.getenv("AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("AI_VISION_MODEL", "gpt-4o-mini")

    user_content: list[dict] = [
        {
            "type": "text",
            "text": (
                "Analyze this campus room maintenance report and return strict JSON with keys: "
                "fault_category (clim|vp|tbi|reseau|electricite|mobilier), "
                "description_fr (concise French technical summary), "
                "urgency (basse|moyenne|haute). "
                f"User note: {note or 'N/A'}"
            ),
        }
    ]
    if photo_bytes is not None and photo_mime is not None:
        b64 = base64.b64encode(photo_bytes).decode("ascii")
        user_content.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:{photo_mime};base64,{b64}"},
            }
        )

    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            res = await client.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "response_format": {"type": "json_object"},
                    "messages": [{"role": "user", "content": user_content}],
                },
            )
        if res.status_code != 200:
            return None
        data = json.loads(res.json()["choices"][0]["message"]["content"])
        cat = data.get("fault_category")
        if cat not in FAULT_COST_ESTIMATES_DZD:
            return None
        urg_raw = str(data.get("urgency", "moyenne")).lower()
        urg = (
            MaintenanceUrgency(urg_raw)
            if urg_raw in {"basse", "moyenne", "haute", "critique"}
            else MaintenanceUrgency.MOYENNE
        )
        desc = str(data.get("description_fr") or FAULT_FRENCH_DESCRIPTIONS[cat])
        return cat, desc, urg
    except Exception:
        return None


async def run_vision_triage(
    db: AsyncSession,
    *,
    room: Room,
    note: str | None,
    photo_url: str | None = None,
    photo_bytes: bytes | None = None,
    photo_mime: str | None = None,
) -> VisionTriageResponse:
    llm_result = await _try_llm_vision_triage(
        note=note, photo_bytes=photo_bytes, photo_mime=photo_mime
    )
    provider: Literal["llm", "deterministic_fallback"] = (
        "llm" if llm_result is not None else "deterministic_fallback"
    )
    category, description_fr, urgency = (
        llm_result if llm_result is not None else _classify_deterministic(note)
    )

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

    exam_escalation_flag = False
    upcoming_type: ReservationUsageType | None = None
    if upcoming_session is not None:
        exam_escalation_flag = True
        upcoming_type = upcoming_session.usage_type
        urgency = MaintenanceUrgency.CRITIQUE
        session_hhmm = upcoming_session.start_time.astimezone(
            timezone(timedelta(hours=1))
        ).strftime("%H:%M")
        description_fr = (
            f"{description_fr} [ALERTE CRITIQUE : {upcoming_type.value} programmé "
            f"dans moins de 4h ({session_hhmm}) — intervention immédiate requise.]"
        )

    limit_dzd = Decimal(os.getenv("R7_AUTO_APPROVE_LIMIT_DZD", "500000"))
    estimated_cost = FAULT_COST_ESTIMATES_DZD[category]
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
