import uuid
from datetime import date, datetime, time, timedelta, timezone
import pyotp
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select, update
from app.core.redis_client import get_redis_client
from app.db import async_session_factory, engine
from app.main import app
from app.models import (
    AcademicCalendar,
    AcademicEventType,
    InventoryItem,
    InventoryMovement,
    MaintenanceTicket,
    PropertyUnit,
    Reservation,
    Room,
    RoomAttribution,
    RoomStatus,
    User,
)
from app.services.clock import CLOCK_OFFSET_KEY

TEST_TURNSTILE_TOKEN = "XXXX.DUMMY.TOKEN.XXXX"
ALGIERS_TZ = timezone(timedelta(hours=1))


async def _login(client: AsyncClient, email: str, password: str = "12345678") -> str:
    async with async_session_factory() as db:
        await db.execute(
            update(User)
            .where(User.email == email)
            .values(totp_secret=None, totp_enabled=False)
        )
        await db.commit()
    res = await client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password,
            "turnstile_token": TEST_TURNSTILE_TOKEN,
        },
    )
    assert res.status_code == 200, res.text
    data = res.json()
    if data.get("access_token"):
        return data["access_token"]
    mfa_token = data["mfa_token"]
    setup = await client.post(
        "/api/v1/auth/mfa/setup",
        headers={"Authorization": f"Bearer {mfa_token}"},
    )
    assert setup.status_code == 200, setup.text
    code = pyotp.TOTP(setup.json()["secret"]).now()
    verify = await client.post(
        "/api/v1/auth/mfa/verify",
        headers={"Authorization": f"Bearer {mfa_token}"},
        json={"code": code},
    )
    assert verify.status_code == 200, verify.text
    return verify.json()["access_token"]


def _next_workday(min_days_ahead: int = 5) -> date:
    d = datetime.now(ALGIERS_TZ).date() + timedelta(days=min_days_ahead)
    while d.weekday() in (4, 5):
        d += timedelta(days=1)
    return d


def _next_friday(min_days_ahead: int = 5) -> date:
    d = datetime.now(ALGIERS_TZ).date() + timedelta(days=min_days_ahead)
    while d.weekday() != 4:
        d += timedelta(days=1)
    return d


@pytest.mark.asyncio
async def test_v2_cdc_compliance_full_suite() -> None:
    try:
        try:
            await get_redis_client().set(CLOCK_OFFSET_KEY, "0")
        except Exception:
            pass

        async with async_session_factory() as session:
            room_h101 = (
                await session.execute(select(Room).where(Room.code == "H01"))
            ).scalar_one()
            room_h102 = (
                await session.execute(select(Room).where(Room.code == "H02"))
            ).scalar_one()
            room_j02 = (
                await session.execute(select(Room).where(Room.code == "J02"))
            ).scalar_one()
            room_j04 = (
                await session.execute(select(Room).where(Room.code == "J04"))
            ).scalar_one()
            dept_info = (
                await session.execute(
                    select(PropertyUnit).where(PropertyUnit.code == "DEPT-INFO")
                )
            ).scalar_one()
            inv_item = (
                await session.execute(
                    select(InventoryItem).where(
                        InventoryItem.inventory_number == "INV-R7-0001"
                    )
                )
            ).scalar_one()
            holiday = (
                await session.execute(
                    select(AcademicCalendar)
                    .where(
                        AcademicCalendar.event_type.in_(
                            [AcademicEventType.JOUR_FERIE, AcademicEventType.VACANCES]
                        ),
                        AcademicCalendar.start_date
                        >= datetime.now(ALGIERS_TZ).date() + timedelta(days=2),
                    )
                    .order_by(AcademicCalendar.start_date.asc())
                )
            ).scalars().first()
            assert holiday is not None

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            tok_a1 = await _login(client, "a1@univ-annaba.dz")
            tok_a3_salles = await _login(client, "a3_salles@univ-annaba.dz")
            tok_a3_maint = await _login(client, "a3_maint@univ-annaba.dz")
            tok_a3_agent = await _login(client, "a3_agent@univ-annaba.dz")
            tok_n1 = await _login(client, "n1_info@univ-annaba.dz")
            tok_n2 = await _login(client, "n2@univ-annaba.dz")
            tok_n3 = await _login(client, "n3@univ-annaba.dz")

            for direct_email in (
                "n2@univ-annaba.dz",
                "n1_info@univ-annaba.dz",
                "a3_salles@univ-annaba.dz",
            ):
                d_res = await client.post(
                    "/api/v1/auth/login",
                    json={
                        "email": direct_email,
                        "password": "12345678",
                        "turnstile_token": TEST_TURNSTILE_TOKEN,
                    },
                )
                assert d_res.status_code == 200
                assert d_res.json()["mfa_required"] is False
                assert d_res.json()["access_token"]

            adm_res = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": "admin@univ-annaba.dz",
                    "password": "12345678",
                    "turnstile_token": TEST_TURNSTILE_TOKEN,
                },
            )
            assert adm_res.status_code == 200
            assert adm_res.json()["mfa_required"] is True

            workday = _next_workday(7)
            s_work = datetime.combine(workday, time(9, 0), tzinfo=ALGIERS_TZ)
            e_work = datetime.combine(workday, time(11, 0), tzinfo=ALGIERS_TZ)

            for blocked_tok in (tok_a3_maint, tok_a3_agent):
                res_blocked = await client.post(
                    "/api/v1/reservations",
                    headers={"Authorization": f"Bearer {blocked_tok}"},
                    json={
                        "room_id": str(room_h101.id),
                        "start_time": s_work.isoformat(),
                        "end_time": e_work.isoformat(),
                        "motif": "Test blocage maintenance",
                        "usage_type": "reunion",
                        "headcount": 10,
                    },
                )
                assert res_blocked.status_code == 403

            res_a1 = await client.post(
                "/api/v1/reservations",
                headers={"Authorization": f"Bearer {tok_a1}"},
                json={
                    "room_id": str(room_h101.id),
                    "start_time": s_work.isoformat(),
                    "end_time": e_work.isoformat(),
                    "motif": "Tentative étudiant A1",
                    "usage_type": "usage_libre",
                    "headcount": 10,
                },
            )
            assert res_a1.status_code == 403, res_a1.text
            assert res_a1.json()["detail"]["rule_code"] == "RG-09"

            fri = _next_friday(7)
            res_fri = await client.post(
                "/api/v1/reservations",
                headers={"Authorization": f"Bearer {tok_n1}"},
                json={
                    "room_id": str(room_h101.id),
                    "start_time": datetime.combine(fri, time(9, 0), tzinfo=ALGIERS_TZ).isoformat(),
                    "end_time": datetime.combine(fri, time(11, 0), tzinfo=ALGIERS_TZ).isoformat(),
                    "motif": "Cours vendredi interdit",
                    "usage_type": "cours_regulier",
                    "headcount": 20,
                },
            )
            assert res_fri.status_code == 422, res_fri.text
            assert res_fri.json()["detail"]["rule_code"] == "RG-05"

            hol_date = holiday.start_date
            res_hol = await client.post(
                "/api/v1/reservations",
                headers={"Authorization": f"Bearer {tok_n1}"},
                json={
                    "room_id": str(room_h101.id),
                    "start_time": datetime.combine(hol_date, time(9, 0), tzinfo=ALGIERS_TZ).isoformat(),
                    "end_time": datetime.combine(hol_date, time(11, 0), tzinfo=ALGIERS_TZ).isoformat(),
                    "motif": "Cours jour férié",
                    "usage_type": "cours_regulier",
                    "headcount": 20,
                    "override_advance_window": True,
                },
            )
            assert res_hol.status_code == 422, res_hol.text
            assert res_hol.json()["detail"]["rule_code"] == "RG-04"

            res_exam_cap = await client.post(
                "/api/v1/reservations",
                headers={"Authorization": f"Bearer {tok_n2}"},
                json={
                    "room_id": str(room_h101.id),
                    "start_time": s_work.isoformat(),
                    "end_time": e_work.isoformat(),
                    "motif": "EMD Programmation",
                    "usage_type": "examen",
                    "activity_mode": "EXAMEN",
                    "headcount": room_h101.exam_capacity + 5,
                },
            )
            assert res_exam_cap.status_code == 422, res_exam_cap.text
            assert res_exam_cap.json()["detail"]["rule_code"] == "RG-07"

            async with async_session_factory() as session:
                await session.execute(
                    delete(RoomAttribution).where(RoomAttribution.semester == "2026-S1")
                )
                await session.commit()

            copy_res = await client.post(
                "/api/v1/attributions/copy",
                headers={"Authorization": f"Bearer {tok_a3_salles}"},
                json={"source_semester": "2025-S2", "target_semester": "2026-S1"},
            )
            assert copy_res.status_code == 200, copy_res.text
            assert copy_res.json()["copied_count"] >= 40

            pub_res = await client.post(
                "/api/v1/attributions/publish",
                headers={"Authorization": f"Bearer {tok_n2}"},
                json={"semester": "2026-S1"},
            )
            assert pub_res.status_code == 200, pub_res.text
            assert pub_res.json()["published_count"] >= 40
            assert pub_res.json()["notified_n1_count"] >= 1

            ap01_res = await client.get(
                f"/api/v1/interop/accessible-rooms?department_id={dept_info.id}&semester=2026-S1",
                headers={"X-Service-Key": "r2-edt-ubma-service-key-dev"},
            )
            assert ap01_res.status_code == 200, ap01_res.text
            ap01_items = ap01_res.json()
            assert len(ap01_items) >= 10
            assert any(item["access_mode"] == "shared" for item in ap01_items)

            series_start = hol_date - timedelta(days=7)
            while series_start.weekday() != hol_date.weekday():
                series_start += timedelta(days=1)
            series_end = hol_date + timedelta(days=7)
            idem_key = f"TEST-W4-{uuid.uuid4()}"
            series_res = await client.post(
                "/api/v1/interop/series",
                headers={
                    "X-Service-Key": "r2-edt-ubma-service-key-dev",
                    "Idempotency-Key": idem_key,
                },
                json={
                    "room_id": str(room_h102.id),
                    "motif": "Cours W4 — Systèmes d'information",
                    "usage_type": "cours_regulier",
                    "activity_mode": "TD",
                    "headcount": 30,
                    "start_date": series_start.isoformat(),
                    "end_date": series_end.isoformat(),
                    "days_of_week": [hol_date.weekday()],
                    "start_clock": "14:00:00",
                    "end_clock": "16:00:00",
                    "tz_offset_minutes": 60,
                },
            )
            assert series_res.status_code == 201, series_res.text
            series_data = series_res.json()
            assert any(
                h["date"] == hol_date.isoformat() and h["rule_code"] == "RG-04"
                for h in series_data["skipped_holidays"]
            )
            created_ids = [item["id"] for item in series_data["created"]]
            if created_ids:
                usage_res = await client.patch(
                    f"/api/v1/reservations/{created_ids[0]}/declare-usage",
                    headers={"Authorization": f"Bearer {tok_n2}"},
                    json={"usage_status": "oui"},
                )
                assert usage_res.status_code == 200, usage_res.text
                assert usage_res.json()["usage_status"] == "oui"

            ma05_res = await client.post(
                "/api/v1/maintenance/tickets",
                headers={"Authorization": f"Bearer {tok_n1}"},
                json={
                    "room_id": str(room_j02.id),
                    "description": "3e panne projecteur J02 sur 30 jours (test MA-05)",
                    "urgency": "haute",
                },
            )
            assert ma05_res.status_code == 201, ma05_res.text
            ma05_ticket = ma05_res.json()["ticket"]
            assert ma05_ticket["is_recurring_alert"] is True

            clk1 = await client.post(
                "/api/v1/maintenance/advance-clock",
                headers={"Authorization": f"Bearer {tok_a3_maint}"},
                json={"hours": 1},
            )
            assert clk1.status_code == 200, clk1.text
            assert "MT-2026-0003" in clk1.json()["escalated_level_1"]

            clk2 = await client.post(
                "/api/v1/maintenance/advance-clock",
                headers={"Authorization": f"Bearer {tok_a3_maint}"},
                json={"hours": 24},
            )
            assert clk2.status_code == 200, clk2.text
            assert "MT-2026-0003" in clk2.json()["escalated_level_2"]

            await client.post(
                "/api/v1/maintenance/advance-clock",
                headers={"Authorization": f"Bearer {tok_a3_maint}"},
                json={"hours": 0},
            )

            target_room_id = room_j04.id if inv_item.room_id != room_j04.id else room_h101.id
            orig_room_id = inv_item.room_id
            move_res = await client.post(
                f"/api/v1/inventory/{inv_item.id}/move",
                headers={"Authorization": f"Bearer {tok_a3_salles}"},
                json={"to_room_id": str(target_room_id), "reason": "Test transfert SA-03"},
            )
            assert move_res.status_code == 200, move_res.text
            assert move_res.json()["item"]["room_id"] == str(target_room_id)
            await client.post(
                f"/api/v1/inventory/{inv_item.id}/move",
                headers={"Authorization": f"Bearer {tok_a3_salles}"},
                json={"to_room_id": str(orig_room_id), "reason": "Retour salle initiale"},
            )

            d01 = await client.get(
                f"/api/v1/reports/room-sheet/{room_h101.id}.pdf",
                headers={"Authorization": f"Bearer {tok_n2}"},
            )
            assert d01.status_code == 200 and d01.content.startswith(b"%PDF")

            d02 = await client.get(
                f"/api/v1/reports/room-plan/{room_h101.id}.pdf",
                headers={"Authorization": f"Bearer {tok_a1}"},
            )
            assert d02.status_code == 200 and d02.content.startswith(b"%PDF")

            d03_pdf = await client.get(
                "/api/v1/reports/inventory.pdf",
                headers={"Authorization": f"Bearer {tok_a3_salles}"},
            )
            assert d03_pdf.status_code == 200 and d03_pdf.content.startswith(b"%PDF")

            d03_csv = await client.get(
                "/api/v1/reports/inventory.csv",
                headers={"Authorization": f"Bearer {tok_a3_salles}"},
            )
            assert d03_csv.status_code == 200 and "INV-R7-0001" in d03_csv.text

            d04_json = await client.get(
                "/api/v1/reports/occupancy?format=json",
                headers={"Authorization": f"Bearer {tok_n2}"},
            )
            assert d04_json.status_code == 200
            assert "total_real_occupied_hours" in d04_json.json()

            d05_pdf = await client.get(
                "/api/v1/reports/attributions.pdf?semester=2026-S1",
                headers={"Authorization": f"Bearer {tok_n2}"},
            )
            assert d05_pdf.status_code == 200 and d05_pdf.content.startswith(b"%PDF")

            for tok, expected_code in (
                (tok_n1, "TB-01"),
                (tok_a3_maint, "TB-02"),
                (tok_n2, "TB-03"),
                (tok_n3, "TB-04"),
            ):
                dash = await client.get(
                    "/api/v1/dashboards/summary",
                    headers={"Authorization": f"Bearer {tok}"},
                )
                assert dash.status_code == 200, dash.text
                assert dash.json()["dashboard_code"] == expected_code

            async with async_session_factory() as session:
                if created_ids:
                    await session.execute(
                        delete(Reservation).where(
                            Reservation.id.in_([uuid.UUID(i) for i in created_ids])
                        )
                    )
                await session.execute(
                    delete(MaintenanceTicket).where(
                        MaintenanceTicket.id == uuid.UUID(ma05_ticket["id"])
                    )
                )
                await session.commit()
    finally:
        await engine.dispose()
