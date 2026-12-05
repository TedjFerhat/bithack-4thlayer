import io
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import pyotp
import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image
from sqlalchemy import delete, select, update
from app.core.config import get_google_ai_settings
from app.core.redis_client import get_redis_client
from app.db import async_session_factory, engine
from app.main import app
from app.models import (
    ArbitrageProposal,
    AuditLog,
    MaintenanceTicket,
    PreventiveContract,
    PropertyUnit,
    Reservation,
    ReservationSource,
    ReservationStatus,
    ReservationUsageType,
    Room,
    RoomSpaceType,
    RoomStatus,
    User,
)
from app.services.uploads import get_uploads_dir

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
    return str(res.json()["access_token"])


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


def _make_test_png_bytes() -> bytes:
    img = Image.new("RGB", (32, 32), color=(20, 120, 220))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.mark.asyncio
async def test_part5_maintenance_ai_domino_passport_and_reports(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created_room_ids: list[uuid.UUID] = []
    created_ticket_ids: list[uuid.UUID] = []
    created_reservation_ids: list[uuid.UUID] = []
    created_contract_ids: list[uuid.UUID] = []
    uploaded_files: list[Path] = []
    restored_room_ids: list[uuid.UUID] = []
    mfa_reset_emails = ["a3@univ-annaba.dz", "n2@univ-annaba.dz"]

    future_day = (datetime.now(ALGIERS_TZ) + timedelta(days=30)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    while future_day.weekday() in (4, 5):
        future_day += timedelta(days=1)
    slot_start = future_day.replace(hour=9)
    slot_end = future_day.replace(hour=11)
    suffix = uuid.uuid4().hex[:6].upper()

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            a1_token = await _login_direct(client, "a1@univ-annaba.dz")
            a2_token = await _login_direct(client, "a2@univ-annaba.dz")
            a3_token = await _login_with_mfa(client, "a3@univ-annaba.dz")
            n2_token = await _login_with_mfa(client, "n2@univ-annaba.dz")

            a1_headers = {"Authorization": f"Bearer {a1_token}"}
            a2_headers = {"Authorization": f"Bearer {a2_token}"}
            a3_headers = {"Authorization": f"Bearer {a3_token}"}
            n2_headers = {"Authorization": f"Bearer {n2_token}"}

            month_str_zero = datetime.now(ALGIERS_TZ).strftime("%Y-%m")
            zero_occ = await client.get(
                "/api/v1/reports/occupancy",
                headers=n2_headers,
                params={"month": month_str_zero, "format": "json"},
            )
            assert zero_occ.status_code == 200
            assert "total_booked_hours" in zero_occ.json()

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
                            code=f"H-P5-{suffix}-{idx}",
                            name=f"Salle TD P5 {idx}",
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

            monkeypatch.setenv("GOOGLE_API_KEY", "")
            monkeypatch.setenv("AI_API_KEY", "")
            get_google_ai_settings.cache_clear()
            t0 = time.perf_counter()
            copilot_res = await client.post(
                "/api/v1/ai/copilot",
                headers=a2_headers,
                json={
                    "query": "Salle 40 places avec VP et accès PMR demain matin",
                    "locale": "fr",
                },
            )
            copilot_ms = (time.perf_counter() - t0) * 1000.0
            assert copilot_res.status_code == 200
            copilot_body = copilot_res.json()
            assert copilot_ms < 300.0
            assert copilot_body["parsed_filters"]["min_capacity"] == 40
            assert "vp" in copilot_body["parsed_filters"]["equipment"]
            assert "pmr" in copilot_body["parsed_filters"]["equipment"]
            assert len(copilot_body["rooms"]) >= 1
            assert copilot_body["suggested_booking"] is not None

            rooms_res = await client.get(
                "/api/v1/rooms",
                headers=a2_headers,
                params={
                    "min_capacity": 40,
                    "equipment": ["vp", "pmr"],
                    "available_start": slot_start.isoformat(),
                    "available_end": slot_end.isoformat(),
                },
            )
            assert rooms_res.status_code == 200
            td_rooms = [
                r
                for r in rooms_res.json()["items"]
                if r["max_capacity"] <= 60 and r["status"] == "disponible"
            ]
            assert len(td_rooms) >= 6
            maint_room = td_rooms[0]
            domino_room = td_rooms[4]
            triage_room = td_rooms[5]
            restored_room_ids.append(uuid.UUID(maint_room["id"]))

            book_before_maint = await client.post(
                "/api/v1/reservations",
                headers=a2_headers,
                json={
                    "room_id": maint_room["id"],
                    "start_time": slot_start.isoformat(),
                    "end_time": slot_end.isoformat(),
                    "motif": "Réunion impactée par panne clim",
                    "usage_type": "reunion",
                    "headcount": 30,
                    "required_equipment": {"vp": True, "pmr": True},
                },
            )
            assert book_before_maint.status_code == 201
            impacted_res_id = uuid.UUID(
                book_before_maint.json()["reservation"]["id"]
            )
            created_reservation_ids.append(impacted_res_id)

            confirm_impacted = await client.post(
                f"/api/v1/reservations/{impacted_res_id}/decision",
                headers=n2_headers,
                json={"action": "confirm"},
            )
            assert confirm_impacted.status_code == 200

            png_bytes = _make_test_png_bytes()
            declare_res = await client.post(
                "/api/v1/maintenance/tickets",
                headers=a1_headers,
                data={
                    "room_id": maint_room["id"],
                    "description": "Climatisation en panne avec fuite d'eau.",
                    "urgency": "haute",
                },
                files={
                    "photo": ("ac_fault.png", png_bytes, "image/png"),
                },
            )
            assert declare_res.status_code == 201
            declare_body = declare_res.json()
            assert declare_body["receipt_confirmed"] is True
            assert declare_body["receipt_reference"].startswith("MT-2026-")
            ticket_id = uuid.UUID(declare_body["ticket"]["id"])
            created_ticket_ids.append(ticket_id)
            assert len(declare_body["ticket"]["photos"]) == 1
            photo_url = declare_body["ticket"]["photos"][0]["url"]
            uploaded_files.append(
                get_uploads_dir() / Path(photo_url).name
            )
            assert declare_body["ticket"]["quote_amount"] is None

            a1_plan_denied = await client.post(
                f"/api/v1/maintenance/tickets/{ticket_id}/plan",
                headers=a1_headers,
                json={"provider_type": "interne"},
            )
            assert a1_plan_denied.status_code == 403

            a1_prog_denied = await client.patch(
                f"/api/v1/maintenance/tickets/{ticket_id}/progress",
                headers=a1_headers,
                json={"status": "cloture", "progress_pct": 100},
            )
            assert a1_prog_denied.status_code == 403

            a1_ticket_view = await client.get(
                f"/api/v1/maintenance/tickets/{ticket_id}",
                headers=a1_headers,
            )
            assert a1_ticket_view.status_code == 200
            assert a1_ticket_view.json()["quote_amount"] is None

            plan_res = await client.post(
                f"/api/v1/maintenance/tickets/{ticket_id}/plan",
                headers=a3_headers,
                json={
                    "scheduled_start": (slot_start - timedelta(hours=1)).isoformat(),
                    "scheduled_end": (slot_end + timedelta(hours=1)).isoformat(),
                    "provider_type": "externe",
                    "provider_name": "SARL Annaba Clim",
                    "quote_amount": "120000.00",
                },
            )
            assert plan_res.status_code == 200
            plan_body = plan_res.json()
            assert plan_body["room_status"] == "maintenance"
            assert plan_body["impacted_reservations_count"] >= 1
            assert len(plan_body["impacted_reservations"][0]["alternatives"]) >= 3
            maint_prop_id = plan_body["impacted_reservations"][0][
                "arbitrage_proposal_id"
            ]
            assert maint_prop_id is not None

            exec_maint_domino = await client.post(
                f"/api/v1/arbitrage/proposals/{maint_prop_id}/execute",
                headers=a3_headers,
                json={"action": "approve"},
            )
            assert exec_maint_domino.status_code == 200
            assert exec_maint_domino.json()["status"] == "approved"
            assert (
                exec_maint_domino.json()["relocated_room_id"]
                != maint_room["id"]
            )

            budget_ok = await client.post(
                f"/api/v1/maintenance/tickets/{ticket_id}/budget-check",
                headers=a3_headers,
                json={"quote_amount": "120000.00"},
            )
            assert budget_ok.status_code == 200
            assert budget_ok.json()["approved"] is True
            assert budget_ok.json()["r7_budget_status"] == "approved"

            budget_over = await client.post(
                f"/api/v1/maintenance/tickets/{ticket_id}/budget-check",
                headers=a3_headers,
                json={"quote_amount": "650000.00"},
            )
            assert budget_over.status_code == 200
            assert budget_over.json()["approved"] is False
            assert budget_over.json()["r7_budget_status"] == "rejected"

            close_res = await client.patch(
                f"/api/v1/maintenance/tickets/{ticket_id}/progress",
                headers=a3_headers,
                json={
                    "status": "cloture",
                    "progress_pct": 100,
                    "final_cost": "115000.00",
                    "note": "Climatisation remise en service.",
                },
            )
            assert close_res.status_code == 200
            assert close_res.json()["status"] == "cloture"
            assert close_res.json()["progress_pct"] == 100
            steps = [s["step"] for s in close_res.json()["timeline"]]
            assert "declare" in steps
            assert "planifie" in steps
            assert "cloture" in steps

            restored_room = await client.get(
                f"/api/v1/rooms/{maint_room['id']}", headers=a3_headers
            )
            assert restored_room.status_code == 200
            assert restored_room.json()["status"] == "disponible"

            meeting_res = await client.post(
                "/api/v1/reservations",
                headers=a2_headers,
                json={
                    "room_id": domino_room["id"],
                    "start_time": slot_start.isoformat(),
                    "end_time": slot_end.isoformat(),
                    "motif": "Réunion à relocaliser par Domino",
                    "usage_type": "reunion",
                    "headcount": 30,
                    "required_equipment": {"vp": True, "pmr": True},
                },
            )
            assert meeting_res.status_code == 201
            meeting_id = uuid.UUID(meeting_res.json()["reservation"]["id"])
            created_reservation_ids.append(meeting_id)
            assert (
                await client.post(
                    f"/api/v1/reservations/{meeting_id}/decision",
                    headers=n2_headers,
                    json={"action": "confirm"},
                )
            ).status_code == 200

            exam_override = await client.post(
                "/api/v1/reservations",
                headers=n2_headers,
                json={
                    "room_id": domino_room["id"],
                    "start_time": slot_start.isoformat(),
                    "end_time": slot_end.isoformat(),
                    "motif": "Examen urgent Domino RE-04",
                    "usage_type": "examen",
                    "headcount": 15,
                    "required_equipment": {"vp": True, "pmr": True},
                },
            )
            assert exam_override.status_code == 202
            exam_id = uuid.UUID(exam_override.json()["reservation"]["id"])
            created_reservation_ids.append(exam_id)
            prop_id = exam_override.json()["arbitrage_proposal_id"]
            assert prop_id is not None

            proposals_list = await client.get(
                "/api/v1/arbitrage/proposals", headers=n2_headers
            )
            assert proposals_list.status_code == 200
            assert any(p["id"] == prop_id for p in proposals_list.json())

            exec_exam_domino = await client.post(
                f"/api/v1/arbitrage/proposals/{prop_id}/execute",
                headers=n2_headers,
                json={"action": "approve"},
            )
            assert exec_exam_domino.status_code == 200
            assert exec_exam_domino.json()["trigger_reservation_confirmed"] is True

            now_utc = datetime.now(timezone.utc)
            imminent_exam_id = uuid.uuid4()
            async with async_session_factory() as setup_db:
                n2_user = (
                    await setup_db.execute(
                        select(User).where(User.email == "n2@univ-annaba.dz")
                    )
                ).scalar_one()
                setup_db.add(
                    Reservation(
                        id=imminent_exam_id,
                        room_id=uuid.UUID(triage_room["id"]),
                        requester_id=n2_user.id,
                        start_time=now_utc + timedelta(minutes=30),
                        end_time=now_utc + timedelta(minutes=120),
                        motif="Examen imminent 4h escalation",
                        usage_type=ReservationUsageType.EXAMEN,
                        priority_rank=1,
                        headcount=20,
                        required_equipment={"vp": True},
                        status=ReservationStatus.CONFIRMEE,
                        source=ReservationSource.UI,
                        validated_by=n2_user.id,
                    )
                )
                await setup_db.commit()
            created_reservation_ids.append(imminent_exam_id)

            triage_res = await client.post(
                "/api/v1/ai/vision-triage",
                headers=a1_headers,
                data={
                    "room_id": triage_room["id"],
                    "note": "Vidéoprojecteur ne projette aucune image.",
                },
                files={"photo": ("vp.png", png_bytes, "image/png")},
            )
            assert triage_res.status_code == 200
            triage_body = triage_res.json()
            assert triage_body["fault_category"] == "vp"
            assert triage_body["urgency"] == "critique"
            assert triage_body["exam_escalation_flag"] is True
            if triage_body["photo_url"]:
                uploaded_files.append(
                    get_uploads_dir() / Path(triage_body["photo_url"]).name
                )

            passport_token = triage_room["qr_passport_token"]
            n2_passport = await client.get(
                f"/api/v1/rooms/passport/{passport_token}",
                headers=n2_headers,
            )
            assert n2_passport.status_code == 200
            assert n2_passport.json()["access_pass"] is not None
            assert n2_passport.json()["access_pass"]["valid"] is True

            a1_passport = await client.get(
                f"/api/v1/rooms/passport/{passport_token}",
                headers=a1_headers,
            )
            assert a1_passport.status_code == 200
            assert a1_passport.json()["access_pass"] is None
            assert a1_passport.json()["next_exam_in_minutes"] is not None

            prev_res = await client.post(
                "/api/v1/maintenance/preventive",
                headers=a3_headers,
                json={
                    "provider_name": "SARL Maintenance Préventive",
                    "subject": "Contrôle trimestriel climatisation",
                    "frequency_days": 90,
                    "covered_room_ids": [maint_room["id"]],
                    "next_due_date": (date.today() + timedelta(days=3)).isoformat(),
                },
            )
            assert prev_res.status_code == 201
            created_contract_ids.append(uuid.UUID(prev_res.json()["id"]))
            assert prev_res.json()["due_within_7_days"] is True

            prev_list = await client.get(
                "/api/v1/maintenance/preventive", headers=a3_headers
            )
            assert prev_list.status_code == 200
            assert prev_list.json()["due_within_7_days_count"] >= 1

            month_str = datetime.now(ALGIERS_TZ).strftime("%Y-%m")
            occ_json = await client.get(
                "/api/v1/reports/occupancy",
                headers=n2_headers,
                params={"month": month_str, "format": "json"},
            )
            assert occ_json.status_code == 200
            assert occ_json.json()["total_rooms"] >= 6
            assert isinstance(occ_json.json()["total_booked_hours"], (int, float))

            occ_csv = await client.get(
                "/api/v1/reports/occupancy",
                headers=n2_headers,
                params={"month": month_str, "format": "csv"},
            )
            assert occ_csv.status_code == 200
            assert "room_code,room_name" in occ_csv.text

            occ_pdf = await client.get(
                "/api/v1/reports/occupancy",
                headers=n2_headers,
                params={"month": month_str, "format": "pdf"},
            )
            assert occ_pdf.status_code == 200
            assert occ_pdf.content.startswith(b"%PDF")

            heritage_res = await client.get(
                "/api/v1/heritage/tree", headers=n2_headers
            )
            assert heritage_res.status_code == 200
            assert heritage_res.json()[0]["code"] == "UBMA"

            annual_pdf = await client.get(
                "/api/v1/reports/annual-state",
                headers=n2_headers,
                params={"format": "pdf"},
            )
            assert annual_pdf.status_code == 200
            assert annual_pdf.content.startswith(b"%PDF")
    finally:
        for file_path in uploaded_files:
            if file_path.exists():
                file_path.unlink(missing_ok=True)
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
            if created_ticket_ids:
                await db.execute(
                    delete(ArbitrageProposal).where(
                        ArbitrageProposal.trigger_ref_id.in_(created_ticket_ids)
                    )
                )
                await db.execute(
                    delete(AuditLog).where(
                        AuditLog.entity_id.in_(created_ticket_ids)
                    )
                )
                await db.execute(
                    delete(MaintenanceTicket).where(
                        MaintenanceTicket.id.in_(created_ticket_ids)
                    )
                )
            if created_contract_ids:
                await db.execute(
                    delete(PreventiveContract).where(
                        PreventiveContract.id.in_(created_contract_ids)
                    )
                )
            if restored_room_ids:
                await db.execute(
                    update(Room)
                    .where(Room.id.in_(restored_room_ids))
                    .values(status=RoomStatus.DISPONIBLE)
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
                    delete(MaintenanceTicket).where(
                        MaintenanceTicket.room_id.in_(created_room_ids)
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
        get_google_ai_settings.cache_clear()
