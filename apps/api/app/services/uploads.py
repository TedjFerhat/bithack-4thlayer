import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from fastapi import HTTPException, UploadFile, status

ALLOWED_PHOTO_MIME_TYPES: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}
MAX_PHOTO_BYTES = 8 * 1024 * 1024


def get_uploads_dir() -> Path:
    configured = os.getenv("UPLOADS_DIR", "uploads")
    base = Path(__file__).resolve().parents[2]
    target = (base / configured).resolve()
    target.mkdir(parents=True, exist_ok=True)
    return target


async def save_uploaded_photo(photo: UploadFile) -> tuple[dict[str, str], bytes, str]:
    content_type = (photo.content_type or "application/octet-stream").lower()
    ext = ALLOWED_PHOTO_MIME_TYPES.get(content_type)
    if ext is None:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail={
                "code": "UNSUPPORTED_MEDIA_TYPE",
                "message": "Format image non supporté (JPEG, PNG ou WEBP requis).",
            },
        )
    raw = await photo.read()
    if len(raw) > MAX_PHOTO_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail={
                "code": "FILE_TOO_LARGE",
                "message": "Taille maximale de photo dépassée (8 Mo).",
            },
        )
    filename = f"mt-{uuid.uuid4().hex}{ext}"
    destination = get_uploads_dir() / filename
    destination.write_bytes(raw)
    photo_record = {
        "url": f"/uploads/{filename}",
        "mime_type": content_type,
        "captured_at": datetime.now(timezone.utc).isoformat(),
    }
    return photo_record, raw, content_type
