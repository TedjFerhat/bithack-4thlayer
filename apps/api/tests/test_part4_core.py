import asyncio
import os
import time
import uuid
from datetime import date, datetime, timedelta, timezone
import pyotp
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select, update
from app.core.redis_client import get_redis_client
from app.db import async_session_factory, engine
from app.main import app
from app.models import (
    ArbitrageProposal,
    AuditLog,
    Notification,
    PropertyUnit,
    Reservation,
    Room,
    RoomSpaceType,
    RoomStatus,
    User,
)

TEST_TURNSTILE_TOKEN = "XXXX.DUMMY.TOKEN.XXXX"
ALGIERS_TZ = timezone(timedelta(hours=1))


async def _login_direct(
    client: AsyncClient, email: str, password: str = "12345678"
) -> str:
    res = await client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password,
            "turnstile_token": TEST_TURNSTILE_TOKEN,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["mfa_required"] is False
    assert data["access_token"]
    return str(data["access_token"])


async def _login_with_mfa(
    client: AsyncClient, email: str, password: str = "12345678"
) -> str:
    async with async_session_factory() as db:
        await db.execute(
            update(User)
            .where(User.email == email)
            .values(totp_secret=None, totp_enabled=False)
        )
        await db.commit()

    step1 = await client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password,
            "turnstile_token": TEST_TURNSTILE_TOKEN,
        },
    )
    assert step1.status_code == 200
    step1_data = step1.json()
    if step1_data.get("access_token"):
        return str(step1_data["access_token"])
    mfa_token = step1_data["mfa_token"]
    setup = await client.post(
        "/api/v1/auth/mfa/setup",
        headers={"Authorization": f"Bearer {mfa_token}"},
    )
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    code = pyotp.TOTP(secret).now()
    verify = await client.post(
        "/api/v1/auth/mfa/verify",
        headers={"Authorization": f"Bearer {mfa_token}"},
        json={"code": code},
    )
    assert verify.status_code == 200
    return str(verify.json()["access_token"])


@pytest.mark.asyncio
async def test_part4_core_m1_m2_m3_m5_flows() -> None:
    created_room_ids: list[uuid.UUID] = []
    created_reservation_ids: list[uuid.UUID] = []
    created_audit_entity_ids: list[uuid.UUID] = []
    mfa_reset_emails = ["n1@univ-annaba.dz", "n2@univ-annaba.dz"]

    future_day = (datetime.now(ALGIERS_TZ) + timedelta(days=25)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    while future_day.weekday() != 6:
        future_day += timedelta(days=1)
    slot_start = future_day.replace(hour=9)
    slot_end = future_day.replace(hour=11)
    suffix = uuid.uuid4().hex[:6].upper()

    try:
        async with async_session_factory() as setup_db:
            bloc_h = (
                await setup_db.execute(
                    select(PropertyUnit).where(PropertyUnit.code == "BLOC-H")
                )
            ).scalar_one()
            for idx in range(8):
                r_id = uuid.uuid4()
                created_room_ids.append(r_id)
                setup_db.add(
                    Room(
                        id=r_id,
                        code=f"H-P4-{suffix}-{idx}",
                        name=f"Salle TD P4 {idx}",
                        unit_id=bloc_h.id,
                        building_id=bloc_h.id,
                        floor_level=1,
                        space_type=RoomSpaceType.TD,
                        nominal_capacity=40,
                        max_capacity=50,
                        exam_capacity=20,
                        equipment={
                            "vp": True,
                            "tbi": True,
                            "clim": True,
                            "pmr": True,
                            "reseau": True,
                            "diploma_programs": ["MIAGE L2"],
                        },
                        status=RoomStatus.DISPONIBLE,
                        qr_passport_token=uuid.uuid4(),
                    )
                )
            await setup_db.commit()
        setup_redis = get_redis_client()
        await setup_redis.incr("rooms:cache_version")
        await setup_redis.aclose()

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            a1_token = await _login_direct(client, "a1@univ-annaba.dz")
            a2_token = await _login_direct(client, "a2@univ-annaba.dz")
            n1_token = await _login_with_mfa(client, "n1@univ-annaba.dz")
            n2_token = await _login_with_mfa(client, "n2@univ-annaba.dz")

            a1_headers = {"Authorization": f"Bearer {a1_token}"}
            a2_headers = {"Authorization": f"Bearer {a2_token}"}
            n1_headers = {"Authorization": f"Bearer {n1_token}"}
            n2_headers = {"Authorization": f"Bearer {n2_token}"}

            search_params = {
                "min_capacity": 40,
                "equipment": ["vp", "pmr"],
                "available_start": slot_start.isoformat(),
                "available_end": slot_end.isoformat(),
            }
            t0 = time.perf_counter()
            search_res_1 = await client.get(
                "/api/v1/rooms", headers=a2_headers, params=search_params
            )
            elapsed_ms_1 = (time.perf_counter() - t0) * 1000.0
            assert search_res_1.status_code == 200
            search_body_1 = search_res_1.json()
            assert search_body_1["total"] >= 4
            assert elapsed_ms_1 < 300.0

            t1 = time.perf_counter()
            search_res_2 = await client.get(
                "/api/v1/rooms", headers=a2_headers, params=search_params
            )
            elapsed_ms_2 = (time.perf_counter() - t1) * 1000.0
            assert search_res_2.status_code == 200
            assert search_res_2.json()["cache_hit"] is True
            assert elapsed_ms_2 < 300.0

            td_rooms = [
                r
                for r in search_body_1["items"]
                if r["max_capacity"] <= 60 and r["status"] == "disponible"
            ]
            assert len(td_rooms) >= 7
            target_room = td_rooms[0]
            race_room = td_rooms[4]
            recur_room = td_rooms[5]
            interop_room = td_rooms[6]

            detail_res = await client.get(
                f"/api/v1/rooms/{target_room['id']}", headers=a2_headers
            )
            assert detail_res.status_code == 200
            assert detail_res.json()["code"] == target_room["code"]

            re01_res = await client.post(
                "/api/v1/reservations",
                headers=a2_headers,
                json={
                    "room_id": target_room["id"],
                    "start_time": slot_start.isoformat(),
                    "end_time": slot_end.isoformat(),
                    "motif": "Test dépassement capacité RE-01",
                    "usage_type": "reunion",
                    "headcount": target_room["max_capacity"] + 50,
                    "required_equipment": {"vp": True},
                },
            )
            assert re01_res.status_code == 422

            a2_book = await client.post(
                "/api/v1/reservations",
                headers=a2_headers,
                json={
                    "room_id": target_room["id"],
                    "start_time": slot_start.isoformat(),
                    "end_time": slot_end.isoformat(),
                    "motif": "Réunion pédagogique RE-02",
                    "usage_type": "reunion",
                    "headcount": 30,
                    "required_equipment": {"vp": True, "pmr": True},
                },
            )
            assert a2_book.status_code == 201
            a2_res_id = uuid.UUID(a2_book.json()["reservation"]["id"])
            created_reservation_ids.append(a2_res_id)
            assert a2_book.json()["reservation"]["status"] == "demandee"

            a1_pending = await client.get(
                "/api/v1/reservations",
                headers=a1_headers,
                params={"status": "demandee"},
            )
            assert a1_pending.status_code == 200
            assert all(r["id"] != str(a2_res_id) for r in a1_pending.json())

            a1_other_detail = await client.get(
                f"/api/v1/reservations/{a2_res_id}", headers=a1_headers
            )
            assert a1_other_detail.status_code == 403

            n2_pending = await client.get(
                "/api/v1/reservations",
                headers=n2_headers,
                params={"status": "demandee"},
            )
            assert n2_pending.status_code == 200
            assert any(r["id"] == str(a2_res_id) for r in n2_pending.json())

            confirm_a2 = await client.post(
                f"/api/v1/reservations/{a2_res_id}/decision",
                headers=n2_headers,
                json={"action": "confirm"},
            )
            assert confirm_a2.status_code == 200
            assert confirm_a2.json()["status"] == "confirmee"

            a1_blocked = await client.post(
                "/api/v1/reservations",
                headers=a1_headers,
                json={
                    "room_id": target_room["id"],
                    "start_time": slot_start.isoformat(),
                    "end_time": slot_end.isoformat(),
                    "motif": "Révision club RE-03",
                    "usage_type": "usage_libre",
                    "headcount": 20,
                    "required_equipment": {"vp": True},
                },
            )
            assert a1_blocked.status_code == 403
            assert a1_blocked.json()["detail"]["rule_code"] == "RG-09"

            a2_conflict = await client.post(
                "/api/v1/reservations",
                headers=a2_headers,
                json={
                    "room_id": target_room["id"],
                    "start_time": slot_start.isoformat(),
                    "end_time": slot_end.isoformat(),
                    "motif": "Réunion conflit RE-03",
                    "usage_type": "reunion",
                    "headcount": 20,
                    "required_equipment": {"vp": True},
                },
            )
            assert a2_conflict.status_code == 409
            a2_detail = a2_conflict.json()["detail"]
            assert len(a2_detail["alternatives"]) >= 3

            exam_arb = await client.post(
                "/api/v1/reservations",
                headers=n1_headers,
                json={
                    "room_id": target_room["id"],
                    "start_time": slot_start.isoformat(),
                    "end_time": slot_end.isoformat(),
                    "motif": "Examen Algorithmique RE-04",
                    "usage_type": "examen",
                    "headcount": 15,
                    "required_equipment": {"vp": True, "pmr": True},
                },
            )
            assert exam_arb.status_code == 202
            arb_body = exam_arb.json()
            assert arb_body["arbitrage_required"] is True
            assert arb_body["displaced_reservation_id"] == str(a2_res_id)
            assert len(arb_body["alternatives"]) >= 3
            exam_res_id = uuid.UUID(arb_body["reservation"]["id"])
            created_reservation_ids.append(exam_res_id)
            assert arb_body["reservation"]["status"] == "en_arbitrage"

            a2_notifs = await client.get(
                "/api/v1/notifications", headers=a2_headers
            )
            assert a2_notifs.status_code == 200
            assert a2_notifs.json()["unread_count"] >= 1

            read_all_res = await client.patch(
                "/api/v1/notifications/read-all", headers=a2_headers
            )
            assert read_all_res.status_code == 200
            assert read_all_res.json()["updated"] >= 1

            a2_notifs_after = await client.get(
                "/api/v1/notifications", headers=a2_headers
            )
            assert a2_notifs_after.status_code == 200
            assert a2_notifs_after.json()["unread_count"] == 0

            approve_arb = await client.post(
                f"/api/v1/reservations/{exam_res_id}/decision",
                headers=n2_headers,
                json={"action": "approve_arbitrage"},
            )
            assert approve_arb.status_code == 200
            assert approve_arb.json()["status"] == "confirmee"

            async with async_session_factory() as db:
                arb_audit = (
                    await db.execute(
                        select(AuditLog).where(
                            AuditLog.entity_id == exam_res_id,
                            AuditLog.action == "arbitrage.approved",
                        )
                    )
                ).scalar_one_or_none()
                assert arb_audit is not None

            async def _race_attempt(idx: int) -> tuple[int, dict]:
                res = await client.post(
                    "/api/v1/reservations",
                    headers=n1_headers,
                    json={
                        "room_id": race_room["id"],
                        "start_time": slot_start.isoformat(),
                        "end_time": slot_end.isoformat(),
                        "motif": f"Race attempt {idx}",
                        "usage_type": "cours_regulier",
                        "headcount": 30,
                        "required_equipment": {"vp": True},
                    },
                )
                return res.status_code, res.json()

            race_results = await asyncio.gather(
                *(_race_attempt(i) for i in range(10))
            )
            created_in_race = [
                body["reservation"]["id"]
                for code, body in race_results
                if code == 201
            ]
            conflicts_in_race = [
                body for code, body in race_results if code == 409
            ]
            assert len(created_in_race) == 1
            assert len(conflicts_in_race) == 9
            for c_body in conflicts_in_race:
                assert len(c_body["detail"]["alternatives"]) >= 3
            created_reservation_ids.append(uuid.UUID(created_in_race[0]))

            recur_start_date = future_day.date()
            recur_end_date = recur_start_date + timedelta(days=14)
            pre_block = await client.post(
                "/api/v1/reservations",
                headers=n1_headers,
                json={
                    "room_id": recur_room["id"],
                    "start_time": (
                        future_day + timedelta(days=7)
                    ).replace(hour=14).isoformat(),
                    "end_time": (
                        future_day + timedelta(days=7)
                    ).replace(hour=16).isoformat(),
                    "motif": "Blocage conflit récurrence",
                    "usage_type": "cours_regulier",
                    "headcount": 25,
                    "required_equipment": {"vp": True},
                },
            )
            assert pre_block.status_code == 201
            created_reservation_ids.append(
                uuid.UUID(pre_block.json()["reservation"]["id"])
            )

            recur_res = await client.post(
                "/api/v1/reservations/recurring",
                headers=n1_headers,
                json={
                    "room_id": recur_room["id"],
                    "motif": "TD Récurrent RE-07",
                    "usage_type": "cours_regulier",
                    "headcount": 25,
                    "required_equipment": {"vp": True},
                    "start_date": recur_start_date.isoformat(),
                    "end_date": recur_end_date.isoformat(),
                    "days_of_week": [future_day.weekday()],
                    "start_clock": "14:00:00",
                    "end_clock": "16:00:00",
                    "tz_offset_minutes": 60,
                },
            )
            assert recur_res.status_code == 200
            recur_body = recur_res.json()
            assert len(recur_body["booked"]) == 2
            assert len(recur_body["conflicts"]) == 1
            for b in recur_body["booked"]:
                created_reservation_ids.append(uuid.UUID(b["id"]))

            r2_key = os.getenv("R2_SERVICE_KEY", "r2-edt-ubma-service-key-dev")
            avail_res = await client.post(
                "/api/v1/interop/availability",
                headers={"X-Service-Key": r2_key},
                json={
                    "room_ids": [interop_room["id"]],
                    "start_time": slot_start.isoformat(),
                    "end_time": slot_end.isoformat(),
                },
            )
            assert avail_res.status_code == 200
            assert avail_res.json()["rooms"][0]["availability"] == "libre"

            idem_key = f"R2-IDEM-{uuid.uuid4().hex[:8]}"
            interop_payload = {
                "room_id": interop_room["id"],
                "start_time": slot_start.isoformat(),
                "end_time": slot_end.isoformat(),
                "motif": "Cours R2 Interop M5",
                "usage_type": "cours_regulier",
                "headcount": 35,
                "required_equipment": {"vp": True},
            }
            r2_first = await client.post(
                "/api/v1/interop/reservations",
                headers={"X-Service-Key": r2_key, "Idempotency-Key": idem_key},
                json=interop_payload,
            )
            assert r2_first.status_code == 201
            r2_id = r2_first.json()["reservation"]["id"]
            created_reservation_ids.append(uuid.UUID(r2_id))

            r2_replay = await client.post(
                "/api/v1/interop/reservations",
                headers={"X-Service-Key": r2_key, "Idempotency-Key": idem_key},
                json=interop_payload,
            )
            assert r2_replay.status_code == 200
            assert r2_replay.json()["idempotent_replay"] is True
            assert r2_replay.json()["reservation"]["id"] == r2_id

            cal_res = await client.get(
                "/api/v1/calendar",
                headers=a2_headers,
                params={
                    "start": (future_day - timedelta(days=1)).isoformat(),
                    "end": (future_day + timedelta(days=2)).isoformat(),
                    "room_id": interop_room["id"],
                },
            )
            assert cal_res.status_code == 200
            cal_ids = {ev["id"] for ev in cal_res.json()["events"]}
            assert r2_id in cal_ids

            sse_start = future_day.replace(hour=17)
            sse_end = future_day.replace(hour=18)
            sse_frames: list[str] = []

            async def _consume_sse() -> None:
                async with client.stream(
                    "GET",
                    "/api/v1/calendar/stream",
                    params={"token": a2_token, "max_events": 1},
                ) as stream_res:
                    assert stream_res.status_code == 200
                    async for line in stream_res.aiter_lines():
                        if line:
                            sse_frames.append(line)

            sse_task = asyncio.create_task(_consume_sse())
            await asyncio.sleep(0.25)
            sse_book = await client.post(
                "/api/v1/reservations",
                headers=n1_headers,
                json={
                    "room_id": interop_room["id"],
                    "start_time": sse_start.isoformat(),
                    "end_time": sse_end.isoformat(),
                    "motif": "Test SSE Broadcast M3",
                    "usage_type": "cours_regulier",
                    "headcount": 20,
                    "required_equipment": {"vp": True},
                },
            )
            assert sse_book.status_code == 201
            created_reservation_ids.append(
                uuid.UUID(sse_book.json()["reservation"]["id"])
            )
            await asyncio.wait_for(sse_task, timeout=5.0)
            joined_sse = "\n".join(sse_frames)
            assert "event: connected" in joined_sse
            assert "event: reservation.created" in joined_sse
    finally:
        redis_client = get_redis_client()
        async with async_session_factory() as db:
            if created_reservation_ids:
                await db.execute(
                    delete(ArbitrageProposal).where(
                        ArbitrageProposal.trigger_ref_id.in_(
                            created_reservation_ids
                        )
                    )
                )
                await db.execute(
                    delete(ArbitrageProposal).where(
                        ArbitrageProposal.displaced_reservation_id.in_(
                            created_reservation_ids
                        )
                    )
                )
                await db.execute(
                    delete(AuditLog).where(
                        AuditLog.entity_id.in_(created_reservation_ids)
                    )
                )
                await db.execute(
                    delete(Reservation).where(
                        Reservation.id.in_(created_reservation_ids)
                    )
                )
            if created_room_ids:
                await db.execute(
                    delete(ArbitrageProposal).where(
                        ArbitrageProposal.proposed_room_id.in_(created_room_ids)
                    )
                )
                await db.execute(
                    delete(Reservation).where(
                        Reservation.room_id.in_(created_room_ids)
                    )
                )
                await db.execute(
                    delete(AuditLog).where(
                        AuditLog.entity_id.in_(created_room_ids)
                    )
                )
                await db.execute(
                    delete(Room).where(Room.id.in_(created_room_ids))
                )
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
        await redis_client.incr("rooms:cache_version")
        await redis_client.aclose()
        await engine.dispose()
