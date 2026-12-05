import base64
import io
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable
import httpx
import pyotp
import qrcode
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.db import get_db
from app.models import AuditLog, User, UserRole

UBMA_EMAIL_PATTERN = re.compile(r"^[a-z0-9._%+-]+@univ-annaba\.dz$")
ELEVATED_MFA_ROLES: frozenset[UserRole] = frozenset({UserRole.ADMIN})
ZERO_UUID = uuid.UUID("00000000-0000-0000-0000-000000000000")

JWT_SECRET = os.getenv(
    "JWT_SECRET", "dev-r13-ubma-jwt-secret-change-in-production"
)
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
JWT_ISSUER = os.getenv("JWT_ISSUER", "ubma-r13-api")
JWT_AUDIENCE = os.getenv("JWT_AUDIENCE", "ubma-r13-client")
ACCESS_TOKEN_EXPIRE_MINUTES = int(
    os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
)
REFRESH_TOKEN_EXPIRE_DAYS = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7"))
MFA_CHALLENGE_EXPIRE_MINUTES = int(
    os.getenv("MFA_CHALLENGE_EXPIRE_MINUTES", "5")
)
TOTP_ISSUER_NAME = os.getenv("TOTP_ISSUER_NAME", "UBMA-R13-Patrimo")
TURNSTILE_VERIFY_URL = os.getenv(
    "TURNSTILE_VERIFY_URL",
    "https://challenges.cloudflare.com/turnstile/v0/siteverify",
)

_password_hasher = PasswordHasher(memory_cost=4096, time_cost=2, parallelism=1)
_DUMMY_PASSWORD_HASH = _password_hasher.hash("dummy-ubma-timing-guard")
_bearer_scheme = HTTPBearer(auto_error=False)


def normalize_ubma_email(raw_email: str) -> str:
    normalized = raw_email.strip().lower()
    if not UBMA_EMAIL_PATTERN.match(normalized):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "DOMAIN_FORBIDDEN",
                "message": "Accès strictement réservé aux comptes institutionnels @univ-annaba.dz.",
            },
        )
    return normalized


async def verify_turnstile_token(
    token: str, remote_ip: str | None = None
) -> bool:
    if not token or not token.strip():
        return False
    secret_key = os.getenv(
        "TURNSTILE_SECRET_KEY", "1x0000000000000000000000000000000AA"
    )
    if (
        secret_key == "1x0000000000000000000000000000000AA"
        and token.strip() in {"XXXX.DUMMY.TOKEN.XXXX", "turnstile-dev-ok"}
    ):
        return True
    payload: dict[str, str] = {
        "secret": secret_key,
        "response": token.strip(),
    }
    if remote_ip:
        payload["remoteip"] = remote_ip
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.post(TURNSTILE_VERIFY_URL, data=payload)
        if response.status_code != 200:
            return False
        data = response.json()
        return bool(data.get("success"))
    except httpx.HTTPError:
        return False


def hash_password(plain_password: str) -> str:
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


def verify_dummy_password(plain_password: str) -> None:
    try:
        _password_hasher.verify(_DUMMY_PASSWORD_HASH, plain_password)
    except Exception:
        return None


def _encode_jwt(
    *,
    subject: str,
    role: str,
    token_use: str,
    expires_delta: timedelta,
    mfa_verified: bool,
) -> str:
    now = datetime.now(timezone.utc)
    claims: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "token_use": token_use,
        "mfa_verified": mfa_verified,
        "jti": str(uuid.uuid4()),
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    return jwt.encode(claims, JWT_SECRET, algorithm=JWT_ALGORITHM)


def create_access_token(
    user_id: uuid.UUID, role: UserRole, *, mfa_verified: bool
) -> str:
    return _encode_jwt(
        subject=str(user_id),
        role=role.value,
        token_use="access",
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
        mfa_verified=mfa_verified,
    )


def create_refresh_token(
    user_id: uuid.UUID, role: UserRole, *, mfa_verified: bool
) -> str:
    return _encode_jwt(
        subject=str(user_id),
        role=role.value,
        token_use="refresh",
        expires_delta=timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
        mfa_verified=mfa_verified,
    )


def create_mfa_challenge_token(user_id: uuid.UUID, role: UserRole) -> str:
    return _encode_jwt(
        subject=str(user_id),
        role=role.value,
        token_use="mfa_challenge",
        expires_delta=timedelta(minutes=MFA_CHALLENGE_EXPIRE_MINUTES),
        mfa_verified=False,
    )


def decode_jwt_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(
            token,
            JWT_SECRET,
            algorithms=[JWT_ALGORITHM],
            issuer=JWT_ISSUER,
            audience=JWT_AUDIENCE,
        )
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "Token invalide ou expiré."},
        ) from exc


def generate_totp_secret() -> str:
    return pyotp.random_base32()


def build_totp_provisioning_uri(secret: str, email: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(
        name=email,
        issuer_name=TOTP_ISSUER_NAME,
    )


def render_qr_png_base64(otpauth_uri: str) -> str:
    qr = qrcode.QRCode(border=2, box_size=8)
    qr.add_data(otpauth_uri)
    qr.make(fit=True)
    image = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


TOTP_CLOCK_DRIFT_WINDOW = 2


def normalize_totp_code(raw_code: str) -> str:
    return "".join(ch for ch in raw_code if ch not in " -\t")


def verify_totp_code(secret: str, code: str) -> bool:
    normalized = normalize_totp_code(code)
    if len(normalized) != 6 or not normalized.isdigit():
        return False
    return bool(
        pyotp.TOTP(secret).verify(normalized, valid_window=TOTP_CLOCK_DRIFT_WINDOW)
    )


async def write_audit_log(
    db: AsyncSession,
    *,
    actor_id: uuid.UUID | None,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID,
    payload: dict[str, Any] | None = None,
) -> None:
    entry = AuditLog(
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        payload=payload or {},
    )
    db.add(entry)


async def _load_user_from_claims(
    claims: dict[str, Any], db: AsyncSession
) -> User:
    subject = claims.get("sub")
    if not isinstance(subject, str):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "Sujet de token invalide."},
        )
    try:
        user_id = uuid.UUID(subject)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "Identifiant de token invalide."},
        ) from exc

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "USER_INACTIVE", "message": "Compte introuvable ou désactivé."},
        )
    return user


async def get_mfa_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "NOT_AUTHENTICATED", "message": "Authentification requise."},
        )
    claims = decode_jwt_token(credentials.credentials)
    if claims.get("token_use") not in {"mfa_challenge", "access"}:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN_USE", "message": "Type de token invalide."},
        )
    return await _load_user_from_claims(claims, db)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "NOT_AUTHENTICATED", "message": "Authentification requise."},
        )
    claims = decode_jwt_token(credentials.credentials)
    if claims.get("token_use") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN_USE", "message": "Token d'accès requis."},
        )
    user = await _load_user_from_claims(claims, db)
    if user.role in ELEVATED_MFA_ROLES and (
        not user.totp_enabled or not bool(claims.get("mfa_verified"))
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "MFA_REQUIRED", "message": "Validation TOTP MFA requise."},
        )
    return user


def require_roles(*allowed_roles: UserRole) -> Callable[..., Any]:
    allowed_set = frozenset(allowed_roles)

    async def _guard(
        current_user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> User:
        if current_user.role == UserRole.ADMIN:
            return current_user
        if current_user.role not in allowed_set:
            await write_audit_log(
                db,
                actor_id=current_user.id,
                action="auth.rbac_denied",
                entity_type="user",
                entity_id=current_user.id,
                payload={
                    "role": current_user.role.value,
                    "required_roles": [r.value for r in allowed_roles],
                },
            )
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "FORBIDDEN_ROLE",
                    "message": "Permissions insuffisantes pour cette action.",
                },
            )
        return current_user

    return _guard
