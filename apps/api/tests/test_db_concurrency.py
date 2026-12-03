import asyncio
import uuid
from datetime import datetime, timedelta, timezone
import pytest
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from app.db import async_session_factory, engine
from app.models import (
    PropertyUnit,
    PropertyUnitType,
    Reservation,
    ReservationSource,
    ReservationStatus,
    ReservationUsageType,
    Room,
    RoomSpaceType,
    RoomStatus,
    User,
    UserRole,
)


@pytest.mark.asyncio
async def test_concurrent_overlapping_confirmee_reservations_allow_only_one() -> None:
    suffix = uuid.uuid4().hex[:8]
    unit_id = uuid.uuid4()
    room_id = uuid.uuid4()
    user_id = uuid.uuid4()

    async with async_session_factory() as setup_session:
        unit = PropertyUnit(
            id=unit_id,
            type=PropertyUnitType.BATIMENT,
            code=f"BAT-TEST-{suffix}",
            name="Test Building",
        )
        user = User(
            id=user_id,
            email=f"conc-{suffix}@univ-annaba.dz",
            password_hash="hashed-secret",
            full_name="Concurrency Tester",
            role=UserRole.A2,
        )
        room = Room(
            id=room_id,
            code=f"SALLE-TEST-{suffix}",
            name="Test Room",
            unit_id=unit_id,
            building_id=unit_id,
            floor_level=1,
            space_type=RoomSpaceType.TD,
            nominal_capacity=40,
            max_capacity=45,
            equipment={
                "vp": True,
                "tbi": False,
                "clim": True,
                "pmr": True,
                "reseau": True,
            },
            status=RoomStatus.DISPONIBLE,
        )
        setup_session.add_all([unit, user, room])
        await setup_session.commit()

    start_at = datetime.now(timezone.utc) + timedelta(hours=2)
    end_at = start_at + timedelta(hours=2)

    async def attempt_insert(idx: int) -> str:
        async with async_session_factory() as session:
            reservation = Reservation(
                room_id=room_id,
                requester_id=user_id,
                start_time=start_at,
                end_time=end_at,
                motif=f"Concurrent attempt {idx}",
                usage_type=ReservationUsageType.REUNION,
                priority_rank=4,
                headcount=20,
                required_equipment={"vp": True},
                status=ReservationStatus.CONFIRMEE,
                source=ReservationSource.UI,
            )
            session.add(reservation)
            try:
                await session.commit()
                return "ok"
            except IntegrityError:
                await session.rollback()
                return "conflict"

    try:
        results = await asyncio.gather(*(attempt_insert(i) for i in range(5)))
        assert results.count("ok") == 1
        assert results.count("conflict") == 4
    finally:
        async with async_session_factory() as cleanup_session:
            await cleanup_session.execute(
                delete(Reservation).where(Reservation.room_id == room_id)
            )
            await cleanup_session.execute(
                delete(Room).where(Room.id == room_id)
            )
            await cleanup_session.execute(
                delete(User).where(User.id == user_id)
            )
            await cleanup_session.execute(
                delete(PropertyUnit).where(PropertyUnit.id == unit_id)
            )
            await cleanup_session.commit()
        await engine.dispose()
