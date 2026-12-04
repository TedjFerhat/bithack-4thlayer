import uuid
import pyotp
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, func, select, update
from app.core.redis_client import get_redis_client
from app.db import async_session_factory, engine
from app.main import app
from app.models import (
    AuditLog,
    MaintenanceStatus,
    MaintenanceTicket,
    PriorityRule,
    PropertyUnit,
    PropertyUnitType,
    Reservation,
    Room,
    RoomStatus,
    User,
)

TEST_TURNSTILE_TOKEN = "XXXX.DUMMY.TOKEN.XXXX"


@pytest.mark.asyncio
async def test_part3_full_security_seed_and_mfa_suite(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created_emails: list[str] = []
    mfa_reset_emails = [
        "admin@univ-annaba.dz",
        "a3@univ-annaba.dz",
        "n3@univ-annaba.dz",
    ]

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            health_res = await client.get("/api/v1/health")
            assert health_res.status_code == 200
            health_body = health_res.json()
            assert health_body["status"] == "ok"
            assert health_body["postgres"] is True
            assert health_body["redis"] is True
            assert health_body["extensions"]["btree_gist"] is True
            assert health_body["extensions"]["pgcrypto"] is True

            async with async_session_factory() as db:
                users = (await db.execute(select(User))).scalars().all()
                assert len(users) >= 8
                demo_users = [
                    u
                    for u in users
                    if u.email.endswith("@univ-annaba.dz")
                    and (len(u.full_name) == 2 or u.full_name == "ADMIN")
                ]
                assert len(demo_users) == 8
                assert {u.full_name for u in demo_users} == {
                    "ADMIN",
                    "A1",
                    "A2",
                    "A3",
                    "N1",
                    "N2",
                    "N3",
                    "N4",
                }

                buildings_count = await db.scalar(
                    select(func.count(PropertyUnit.id)).where(
                        PropertyUnit.type == PropertyUnitType.BATIMENT
                    )
                )
                assert buildings_count == 3

                rooms_count = await db.scalar(select(func.count(Room.id)))
                assert rooms_count == 40

                maint_rooms_count = await db.scalar(
                    select(func.count(Room.id)).where(
                        Room.status == RoomStatus.MAINTENANCE
                    )
                )
                assert maint_rooms_count == 2

                rules_count = await db.scalar(
                    select(func.count(PriorityRule.id))
                )
                assert rules_count == 5

                reservations_count = await db.scalar(
                    select(func.count(Reservation.id)).where(
                        Reservation.idempotency_key.like("SEED-RES-%")
                    )
                )
                assert reservations_count == 150

                tickets = (
                    (await db.execute(select(MaintenanceTicket)))
                    .scalars()
                    .all()
                )
                assert len(tickets) == 10
                assert {t.status for t in tickets} == {
                    MaintenanceStatus.DECLARE,
                    MaintenanceStatus.PLANIFIE,
                    MaintenanceStatus.EN_COURS,
                    MaintenanceStatus.RESOLU,
                    MaintenanceStatus.CLOTURE,
                }

            bad_login = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": "test@gmail.com",
                    "password": "12345678",
                    "turnstile_token": TEST_TURNSTILE_TOKEN,
                },
            )
            assert bad_login.status_code == 403

            bad_register = await client.post(
                "/api/v1/auth/register",
                json={
                    "email": "test@gmail.com",
                    "password": "password123",
                    "full_name": "External User",
                    "turnstile_token": TEST_TURNSTILE_TOKEN,
                },
            )
            assert bad_register.status_code == 403

            missing_turnstile = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": "a1@univ-annaba.dz",
                    "password": "12345678",
                    "turnstile_token": "",
                },
            )
            assert missing_turnstile.status_code in (400, 422)

            monkeypatch.setenv(
                "TURNSTILE_SECRET_KEY", "2x0000000000000000000000000000000AA"
            )
            failed_turnstile = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": "a1@univ-annaba.dz",
                    "password": "12345678",
                    "turnstile_token": "invalid-turnstile-token",
                },
            )
            assert failed_turnstile.status_code == 403

            monkeypatch.setenv(
                "TURNSTILE_SECRET_KEY", "1x0000000000000000000000000000000AA"
            )

            reg_email = f"etudiant.{uuid.uuid4().hex[:8]}@univ-annaba.dz"
            created_emails.append(reg_email)
            reg_res = await client.post(
                "/api/v1/auth/register",
                json={
                    "email": reg_email,
                    "password": "password123",
                    "full_name": "Test Student",
                    "turnstile_token": TEST_TURNSTILE_TOKEN,
                },
            )
            assert reg_res.status_code == 201
            reg_body = reg_res.json()
            assert reg_body["user"]["role"] == "A1"
            assert reg_body["access_token"] is not None

            a1_login = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": "a1@univ-annaba.dz",
                    "password": "12345678",
                    "turnstile_token": TEST_TURNSTILE_TOKEN,
                },
            )
            assert a1_login.status_code == 200
            a1_data = a1_login.json()
            assert a1_data["mfa_required"] is False
            a1_token = a1_data["access_token"]
            assert a1_token

            a1_me = await client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {a1_token}"},
            )
            assert a1_me.status_code == 200
            assert a1_me.json()["role"] == "A1"

            a2_login = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": "a2@univ-annaba.dz",
                    "password": "12345678",
                    "turnstile_token": TEST_TURNSTILE_TOKEN,
                },
            )
            assert a2_login.status_code == 200
            a2_data = a2_login.json()
            assert a2_data["mfa_required"] is False
            a2_me = await client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {a2_data['access_token']}"},
            )
            assert a2_me.status_code == 200
            assert a2_me.json()["role"] == "A2"

            a1_rbac = await client.get(
                "/api/v1/auth/maintenance-access-check",
                headers={"Authorization": f"Bearer {a1_token}"},
            )
            assert a1_rbac.status_code == 403

            elevated_tokens: dict[str, str] = {}
            for elevated_email, expected_role in (
                ("admin@univ-annaba.dz", "ADMIN"),
                ("a3@univ-annaba.dz", "A3"),
                ("n3@univ-annaba.dz", "N3"),
            ):
                async with async_session_factory() as db:
                    await db.execute(
                        update(User)
                        .where(User.email == elevated_email)
                        .values(totp_secret=None, totp_enabled=False)
                    )
                    await db.commit()

                step1 = await client.post(
                    "/api/v1/auth/login",
                    json={
                        "email": elevated_email,
                        "password": "12345678",
                        "turnstile_token": TEST_TURNSTILE_TOKEN,
                    },
                )
                assert step1.status_code == 200
                step1_data = step1.json()
                assert step1_data["mfa_required"] is True
                assert step1_data["mfa_setup_required"] is True
                mfa_token = step1_data["mfa_token"]
                assert mfa_token

                setup_res = await client.post(
                    "/api/v1/auth/mfa/setup",
                    headers={"Authorization": f"Bearer {mfa_token}"},
                )
                assert setup_res.status_code == 200
                setup_data = setup_res.json()
                assert setup_data["otpauth_uri"].startswith("otpauth://totp/")
                assert len(setup_data["qr_png_base64"]) > 100
                secret = setup_data["secret"]

                repeat_setup_res = await client.post(
                    "/api/v1/auth/mfa/setup",
                    headers={"Authorization": f"Bearer {mfa_token}"},
                )
                assert repeat_setup_res.status_code == 200
                assert repeat_setup_res.json()["secret"] == secret
                assert repeat_setup_res.json()["otpauth_uri"] == setup_data["otpauth_uri"]

                live_code = pyotp.TOTP(secret).now()
                wrong_code = "000000" if live_code != "000000" else "999999"
                bad_verify = await client.post(
                    "/api/v1/auth/mfa/verify",
                    headers={"Authorization": f"Bearer {mfa_token}"},
                    json={"code": wrong_code},
                )
                assert bad_verify.status_code == 401

                good_verify = await client.post(
                    "/api/v1/auth/mfa/verify",
                    headers={"Authorization": f"Bearer {mfa_token}"},
                    json={"code": live_code},
                )
                assert good_verify.status_code == 200
                verify_data = good_verify.json()
                full_access = verify_data["access_token"]
                assert full_access

                me_res = await client.get(
                    "/api/v1/auth/me",
                    headers={"Authorization": f"Bearer {full_access}"},
                )
                assert me_res.status_code == 200
                assert me_res.json()["role"] == expected_role
                assert me_res.json()["totp_enabled"] is True

                rbac_res = await client.get(
                    "/api/v1/auth/maintenance-access-check",
                    headers={"Authorization": f"Bearer {full_access}"},
                )
                assert rbac_res.status_code == 200
                assert rbac_res.json()["role"] == expected_role
                elevated_tokens[expected_role] = full_access

            assert (
                "ADMIN" in elevated_tokens
                and "A3" in elevated_tokens
                and "N3" in elevated_tokens
            )

            admin_headers = {
                "Authorization": f"Bearer {elevated_tokens['ADMIN']}"
            }
            for guard_path in (
                "/api/v1/auth/maintenance-access-check",
                "/api/v1/auth/priority-rules-access-check",
                "/api/v1/auth/a3-access-check",
            ):
                guard_res = await client.get(guard_path, headers=admin_headers)
                assert guard_res.status_code == 200
                assert guard_res.json()["role"] == "ADMIN"

            a3_n3_denied = await client.get(
                "/api/v1/auth/priority-rules-access-check",
                headers={"Authorization": f"Bearer {elevated_tokens['A3']}"},
            )
            assert a3_n3_denied.status_code == 403

            async with async_session_factory() as db:
                actions = (
                    (
                        await db.execute(
                            select(AuditLog.action).distinct()
                        )
                    )
                    .scalars()
                    .all()
                )
                action_set = set(actions)
                assert "auth.domain_rejected" in action_set
                assert "auth.login_succeeded" in action_set
                assert "auth.mfa_setup" in action_set
                assert "auth.mfa_verified" in action_set
                assert "auth.rbac_denied" in action_set
    finally:
        redis_client = get_redis_client()
        async with async_session_factory() as db:
            for email in created_emails:
                user_row = (
                    await db.execute(select(User).where(User.email == email))
                ).scalar_one_or_none()
                if user_row is not None:
                    await db.execute(
                        delete(AuditLog).where(AuditLog.actor_id == user_row.id)
                    )
                    await db.execute(delete(User).where(User.id == user_row.id))
            for email in mfa_reset_emails:
                user_row = (
                    await db.execute(select(User).where(User.email == email))
                ).scalar_one_or_none()
                if user_row is not None:
                    await redis_client.delete(f"auth:mfa_fail:{user_row.id}")
                    await db.execute(
                        update(User)
                        .where(User.id == user_row.id)
                        .values(totp_secret=None, totp_enabled=False)
                    )
            await db.commit()
        await redis_client.aclose()
        await engine.dispose()
