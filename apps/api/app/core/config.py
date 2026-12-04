import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from dotenv import load_dotenv

API_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = API_DIR.parents[1]

load_dotenv(API_DIR / ".env", override=False)
load_dotenv(ROOT_DIR / ".env", override=False)


@dataclass(frozen=True)
class GoogleAISettings:
    api_key: str
    model: str
    timeout_seconds: float = 8.0


@lru_cache(maxsize=1)
def get_google_ai_settings() -> GoogleAISettings:
    api_key = os.getenv("GOOGLE_API_KEY", "").strip()
    model = os.getenv("GOOGLE_MODEL", "gemini-3.5-flash-lite").strip()
    return GoogleAISettings(
        api_key=api_key,
        model=model or "gemini-3.5-flash-lite",
        timeout_seconds=8.0,
    )


get_deepseek_settings = get_google_ai_settings
