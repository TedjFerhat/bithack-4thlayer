import uuid
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.redis_client import get_redis_client
from app.core.security import (
    ELEVATED_MFA_ROLES,
    ZERO_UUID,
    build_totp_provisioning_uri,
    create_access_token,
    create_mfa_challenge_token,
    create_refresh_token,
    generate_totp_secret,
    get_current_user,
    get_mfa_principal,
    hash_password,
    normalize_ubma_email,
    normalize_totp_code,
    render_qr_png_base64,
    require_roles,
    verify_dummy_password,
    verify_password,
    verify_totp_code,
    verify_turnstile_token,
    write_audit_log,
)
from app.db import get_db
from app.models import User, UserRole

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication & MFA"])


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=255)
    turnstile_token: str = Field(min_length=1, max_length=2048)


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=1, max_length=128)
    turnstile_token: str = Field(min_length=1, max_length=2048)


MFA_VERIFY_MAX_FAILURES_PER_WINDOW = 20
MFA_VERIFY_FAILURE_WINDOW_SECONDS = 60


class MfaVerifyRequest(BaseModel):
    code: str = Field(min_length=6, max_length=16)

    @field_validator("code")
    @classmethod
    def _normalize_code(cls, value: str) -> str:
        normalized = normalize_totp_code(value)
        if len(normalized) != 6 or not normalized.isdigit():
            raise ValueError("Le code TOTP doit contenir exactement 6 chiffres.")
        return normalized


class UserProfile(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    role: UserRole
    unit_id: Optional[uuid.UUID]
    totp_enabled: bool


class AuthTokenResponse(BaseModel):
    mfa_required: bool
    mfa_setup_required: bool
    mfa_token: Optional[str] = None
    otpauth_uri: Optional[str] = None
    qr_code: Optional[str] = None
    qr_png_base64: Optional[str] = None
    totp_secret: Optional[str] = None
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    token_type: str = "bearer"
    user: Optional[UserProfile] = None


class MfaSetupResponse(BaseModel):
    secret: str
    totp_secret: str
    otpauth_uri: str
    qr_png_base64: str
    qr_code: str


def _to_profile(user: User) -> UserProfile:
    return UserProfile(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        unit_id=user.unit_id,
        totp_enabled=user.totp_enabled,
    )


async def _enforce_domain_and_turnstile(
    *,
    raw_email: str,
    turnstile_token: str,
    request: Request,
    db: AsyncSession,
) -> str:
    try:
        normalized_email = normalize_ubma_email(raw_email)
    except HTTPException:
        await write_audit_log(
            db,
            actor_id=None,
            action="auth.domain_rejected",
            entity_type="user",
            entity_id=ZERO_UUID,
            payload={"email_domain": raw_email.split("@")[-1].lower()},
        )
        await db.commit()
        raise

    remote_ip = request.client.host if request.client else None
    turnstile_ok = await verify_turnstile_token(turnstile_token, remote_ip)
    if not turnstile_ok:
        await write_audit_log(
            db,
            actor_id=None,
            action="auth.turnstile_failed",
            entity_type="user",
            entity_id=ZERO_UUID,
            payload={"email": normalized_email},
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "TURNSTILE_VERIFICATION_FAILED",
                "message": "Vérification Cloudflare Turnstile échouée.",
            },
        )

    return normalized_email


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    body: RegisterRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    email = await _enforce_domain_and_turnstile(
        raw_email=body.email,
        turnstile_token=body.turnstile_token,
        request=request,
        db=db,
    )

    existing = await db.execute(select(User).where(User.email == email))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "EMAIL_EXISTS",
                "message": "Un compte avec cet email existe déjà.",
            },
        )

    user = User(
        email=email,
        password_hash=hash_password(body.password),
        full_name=body.full_name.strip(),
        role=UserRole.A1,
        is_active=True,
        totp_enabled=False,
    )
    db.add(user)
    await db.flush()

    await write_audit_log(
        db,
        actor_id=user.id,
        action="auth.register",
        entity_type="user",
        entity_id=user.id,
        payload={"role": user.role.value, "email": user.email},
    )
    await db.commit()
    await db.refresh(user)

    access_token = create_access_token(user.id, user.role, mfa_verified=False)
    refresh_token = create_refresh_token(user.id, user.role, mfa_verified=False)
    return AuthTokenResponse(
        mfa_required=False,
        mfa_setup_required=False,
        access_token=access_token,
        refresh_token=refresh_token,
        user=_to_profile(user),
    )


@router.post("/login", response_model=AuthTokenResponse)
async def login(
    body: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    email = await _enforce_domain_and_turnstile(
        raw_email=body.email,
        turnstile_token=body.turnstile_token,
        request=request,
        db=db,
    )

    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()

    if user is None:
        verify_dummy_password(body.password)
        await write_audit_log(
            db,
            actor_id=None,
            action="auth.login_failed",
            entity_type="user",
            entity_id=ZERO_UUID,
            payload={"email": email, "reason": "not_found"},
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "INVALID_CREDENTIALS",
                "message": "Identifiants invalides.",
            },
        )

    if not user.is_active or not verify_password(body.password, user.password_hash):
        await write_audit_log(
            db,
            actor_id=user.id,
            action="auth.login_failed",
            entity_type="user",
            entity_id=user.id,
            payload={"email": email, "reason": "invalid_password_or_inactive"},
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "INVALID_CREDENTIALS",
                "message": "Identifiants invalides.",
            },
        )

    requires_mfa = user.role == UserRole.ADMIN
    if requires_mfa:
        if not user.totp_secret:
            user.totp_secret = generate_totp_secret()
            await write_audit_log(
                db,
                actor_id=user.id,
                action="auth.mfa_setup",
                entity_type="user",
                entity_id=user.id,
                payload={"role": user.role.value},
            )
        mfa_token = create_mfa_challenge_token(user.id, user.role)
        otpauth_uri = build_totp_provisioning_uri(user.totp_secret, user.email)
        qr_b64 = render_qr_png_base64(otpauth_uri)
        await write_audit_log(
            db,
            actor_id=user.id,
            action="auth.login_mfa_challenged",
            entity_type="user",
            entity_id=user.id,
            payload={
                "role": user.role.value,
                "mfa_setup_required": not user.totp_enabled,
            },
        )
        await db.commit()
        return AuthTokenResponse(
            mfa_required=True,
            mfa_setup_required=not user.totp_enabled,
            mfa_token=mfa_token,
            otpauth_uri=otpauth_uri,
            qr_code=qr_b64,
            qr_png_base64=qr_b64,
            totp_secret=user.totp_secret,
        )

    access_token = create_access_token(user.id, user.role, mfa_verified=False)
    refresh_token = create_refresh_token(user.id, user.role, mfa_verified=False)
    await write_audit_log(
        db,
        actor_id=user.id,
        action="auth.login_succeeded",
        entity_type="user",
        entity_id=user.id,
        payload={"role": user.role.value, "mfa_used": False},
    )
    await db.commit()

    return AuthTokenResponse(
        mfa_required=False,
        mfa_setup_required=False,
        access_token=access_token,
        refresh_token=refresh_token,
        user=_to_profile(user),
    )


@router.post("/mfa/setup", response_model=MfaSetupResponse)
async def setup_mfa(
    user: User = Depends(get_mfa_principal),
    db: AsyncSession = Depends(get_db),
) -> MfaSetupResponse:
    reused_pending_secret = bool(user.totp_secret)
    secret = user.totp_secret if user.totp_secret else generate_totp_secret()
    otpauth_uri = build_totp_provisioning_uri(secret, user.email)
    qr_png_base64 = render_qr_png_base64(otpauth_uri)

    if not reused_pending_secret:
        user.totp_secret = secret
        await write_audit_log(
            db,
            actor_id=user.id,
            action="auth.mfa_setup",
            entity_type="user",
            entity_id=user.id,
            payload={"role": user.role.value},
        )
        await db.commit()

    return MfaSetupResponse(
        secret=secret,
        totp_secret=secret,
        otpauth_uri=otpauth_uri,
        qr_png_base64=qr_png_base64,
        qr_code=qr_png_base64,
    )


@router.post("/mfa/verify", response_model=AuthTokenResponse)
async def verify_mfa(
    body: MfaVerifyRequest,
    user: User = Depends(get_mfa_principal),
    db: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    if not user.totp_secret:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "MFA_NOT_CONFIGURED",
                "message": "Veuillez initialiser le secret TOTP avant vérification.",
            },
        )

    redis_client = get_redis_client()
    fail_key = f"auth:mfa_fail:{user.id}"
    fail_count_raw = await redis_client.get(fail_key)
    if (
        fail_count_raw is not None
        and int(fail_count_raw) >= MFA_VERIFY_MAX_FAILURES_PER_WINDOW
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "MFA_RATE_LIMITED",
                "message": "Trop de tentatives TOTP échouées. Réessayez dans une minute.",
            },
        )

    if not verify_totp_code(user.totp_secret, body.code):
        failures = await redis_client.incr(fail_key)
        if failures == 1:
            await redis_client.expire(fail_key, MFA_VERIFY_FAILURE_WINDOW_SECONDS)
        await write_audit_log(
            db,
            actor_id=user.id,
            action="auth.mfa_verify_failed",
            entity_type="user",
            entity_id=user.id,
            payload={"role": user.role.value},
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "INVALID_TOTP_CODE",
                "message": "Code Google Authenticator invalide.",
            },
        )

    replay_key = f"auth:totp_used:{user.id}:{body.code}"
    was_set = await redis_client.set(replay_key, "1", ex=90, nx=True)
    if not was_set:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "TOTP_REPLAYED",
                "message": "Code TOTP déjà utilisé.",
            },
        )

    await redis_client.delete(fail_key)
    user.totp_enabled = True
    await write_audit_log(
        db,
        actor_id=user.id,
        action="auth.mfa_verified",
        entity_type="user",
        entity_id=user.id,
        payload={"role": user.role.value},
    )
    await db.commit()
    await db.refresh(user)

    access_token = create_access_token(user.id, user.role, mfa_verified=True)
    refresh_token = create_refresh_token(user.id, user.role, mfa_verified=True)
    return AuthTokenResponse(
        mfa_required=False,
        mfa_setup_required=False,
        access_token=access_token,
        refresh_token=refresh_token,
        user=_to_profile(user),
    )


@router.get("/me", response_model=UserProfile)
async def get_me(current_user: User = Depends(get_current_user)) -> UserProfile:
    return _to_profile(current_user)


@router.get("/maintenance-access-check")
async def maintenance_access_check(
    current_user: User = Depends(
        require_roles(UserRole.A3, UserRole.N1, UserRole.N2, UserRole.N3)
    ),
) -> dict[str, str]:
    return {"status": "authorized", "role": current_user.role.value}


@router.get("/priority-rules-access-check")
async def priority_rules_access_check(
    current_user: User = Depends(require_roles(UserRole.N3)),
) -> dict[str, str]:
    return {"status": "authorized", "role": current_user.role.value}


@router.get("/a3-access-check")
async def a3_access_check(
    current_user: User = Depends(require_roles(UserRole.A3)),
) -> dict[str, str]:
    return {"status": "authorized", "role": current_user.role.value}
