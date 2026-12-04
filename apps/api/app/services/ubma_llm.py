import base64
import json
import re
from typing import Any
import httpx
from app.core.config import get_google_ai_settings

UBMA_DOMAIN_SYSTEM_PROMPT = (
    "Tu es l'assistant intelligent officiel d'UBMAsys — Université Badji Mokhtar Annaba (UBMA), "
    "Faculté de Technologie, Campus Sidi Amar.\n"
    "Bâtiments officiels (5 unités uniquement) : Bloc H, Bloc J, Bloc K, Département Informatique, Département Électronique.\n"
    "Programmes de diplôme actifs : MIAGE L2, Double Diplomation L2.\n"
    "Types d'espaces CDC R13 : amphitheatre, td, tp, labo_pedagogique, reunion, visioconference, espace_sportif.\n"
    "Équipements : vp (vidéoprojecteur / data show), tbi (tableau blanc interactif), clim (climatisation / climatiseur), pmr (accès PMR), reseau (Wi-Fi / réseau).\n"
    "Hiérarchie de priorité : cours_regulier (1) > examen (2) > evenement (3) > reunion (4) > usage_libre (5).\n"
    "Compréhension multilingue : tu comprends parfaitement le français, l'arabe standard, la darija algérienne "
    "(ex: 'fiha data show' -> vp, 'clim'/'climatiseur' -> clim, 'salle kbira' -> grande capacité/amphitheatre, 'ghodwa sbah' -> demain matin 08:00-10:00) et l'anglais.\n"
    "Réponds de manière concise dans la langue de l'utilisateur (français par défaut).\n"
    "RÈGLE ANTI-HALLUCINATION STRICTE : ne cite et ne référence QUE les bâtiments et codes de salles réels fournis dans le contexte DB en direct ; n'invente jamais de code de salle."
)

FENCE_PATTERN = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def _strip_markdown_fences(raw_text: str) -> str:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = FENCE_PATTERN.sub("", cleaned).strip()
    return cleaned


def _build_gemini_endpoints(model: str, api_key: str) -> list[str]:
    studio_url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent?key={api_key}"
    )
    vertex_url = (
        f"https://aiplatform.googleapis.com/v1/publishers/google/models/"
        f"{model}:generateContent?key={api_key}"
    )
    return [studio_url, vertex_url]


async def _generate_gemini_content(
    *,
    task_instruction: str,
    user_payload: str,
    temperature: float,
    json_mode: bool,
    inline_images: list[tuple[str, bytes]] | None = None,
) -> str | None:
    settings = get_google_ai_settings()
    if not settings.api_key:
        return None

    generation_config: dict[str, Any] = {"temperature": temperature}
    if json_mode:
        generation_config["responseMimeType"] = "application/json"

    user_parts: list[dict[str, Any]] = [{"text": user_payload}]
    if inline_images:
        for mime_type, raw_bytes in inline_images:
            if mime_type and raw_bytes:
                user_parts.append(
                    {
                        "inlineData": {
                            "mimeType": mime_type,
                            "data": base64.b64encode(raw_bytes).decode("ascii"),
                        }
                    }
                )

    body: dict[str, Any] = {
        "systemInstruction": {
            "parts": [{"text": f"{UBMA_DOMAIN_SYSTEM_PROMPT}\n\n{task_instruction}"}]
        },
        "contents": [
            {
                "role": "user",
                "parts": user_parts,
            }
        ],
        "generationConfig": generation_config,
    }

    endpoints = _build_gemini_endpoints(settings.model, settings.api_key)
    try:
        async with httpx.AsyncClient(timeout=settings.timeout_seconds) as client:
            for idx, url in enumerate(endpoints):
                response = await client.post(
                    url,
                    headers={"Content-Type": "application/json"},
                    json=body,
                )
                if response.status_code == 200:
                    payload = response.json()
                    candidates = payload.get("candidates") or []
                    if not candidates:
                        return None
                    parts = (candidates[0].get("content") or {}).get("parts") or []
                    if not parts:
                        return None
                    text = str(parts[0].get("text") or "").strip()
                    return text or None
                if idx == 0 and response.status_code in (400, 401, 403, 404):
                    continue
                return None
    except Exception:
        return None
    return None


async def call_ubma_deepseek_json(
    *,
    task_instruction: str,
    user_payload: str,
    temperature: float = 0.1,
    inline_images: list[tuple[str, bytes]] | None = None,
) -> dict[str, Any] | None:
    text = await _generate_gemini_content(
        task_instruction=task_instruction,
        user_payload=user_payload,
        temperature=temperature,
        json_mode=True,
        inline_images=inline_images,
    )
    if not text:
        return None
    try:
        parsed = json.loads(_strip_markdown_fences(text))
        if not isinstance(parsed, dict):
            return None
        return parsed
    except Exception:
        return None


async def call_ubma_deepseek_text(
    *,
    task_instruction: str,
    user_payload: str,
    temperature: float = 0.2,
) -> str | None:
    return await _generate_gemini_content(
        task_instruction=task_instruction,
        user_payload=user_payload,
        temperature=temperature,
        json_mode=False,
    )
