import asyncio
from decimal import Decimal
from typing import Any
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.security import hash_password
from app.db import async_session_factory, engine
from app.models import (
    MaintenanceTicket,
    PriorityRule,
    PropertyUnit,
    PropertyUnitType,
    Reservation,
    ReservationUsageType,
    Room,
    User,
    UserRole,
)


async def _upsert_property_units(session: AsyncSession) -> dict[str, PropertyUnit]:
    units_spec: list[dict[str, Any]] = [
        {
            "code": "UBMA",
            "parent_code": None,
            "type": PropertyUnitType.UNIVERSITE,
            "name": "Université Badji Mokhtar Annaba",
            "surface_m2": Decimal("420000.00"),
            "construction_year": 1975,
            "condition_state": "bon",
            "estimated_value": Decimal("18500000000.00"),
        },
        {
            "code": "FAC-TECH",
            "parent_code": "UBMA",
            "type": PropertyUnitType.FACULTE,
            "name": "Faculté de Technologie",
            "surface_m2": Decimal("68500.00"),
            "construction_year": 1982,
            "condition_state": "bon",
            "estimated_value": Decimal("4200000000.00"),
        },
        {
            "code": "BLOC-H",
            "parent_code": "FAC-TECH",
            "type": PropertyUnitType.BATIMENT,
            "name": "Bloc H",
            "surface_m2": Decimal("14200.00"),
            "construction_year": 1985,
            "condition_state": "bon",
            "estimated_value": Decimal("980000000.00"),
        },
        {
            "code": "BLOC-J",
            "parent_code": "FAC-TECH",
            "type": PropertyUnitType.BATIMENT,
            "name": "Bloc J",
            "surface_m2": Decimal("19500.00"),
            "construction_year": 2008,
            "condition_state": "bon",
            "estimated_value": Decimal("1620000000.00"),
        },
        {
            "code": "BLOC-K",
            "parent_code": "FAC-TECH",
            "type": PropertyUnitType.BATIMENT,
            "name": "Bloc K",
            "surface_m2": Decimal("16800.00"),
            "construction_year": 1994,
            "condition_state": "bon",
            "estimated_value": Decimal("1350000000.00"),
        },
        {
            "code": "DEPT-INFO",
            "parent_code": "FAC-TECH",
            "type": PropertyUnitType.BATIMENT,
            "name": "Département Informatique",
            "surface_m2": Decimal("12400.00"),
            "construction_year": 1998,
            "condition_state": "bon",
            "estimated_value": Decimal("1120000000.00"),
        },
        {
            "code": "DEPT-ELEC",
            "parent_code": "FAC-TECH",
            "type": PropertyUnitType.BATIMENT,
            "name": "Département Électronique",
            "surface_m2": Decimal("11800.00"),
            "construction_year": 1992,
            "condition_state": "bon",
            "estimated_value": Decimal("1040000000.00"),
        },
    ]

    units_by_code: dict[str, PropertyUnit] = {}
    for item in units_spec:
        parent_id = (
            units_by_code[item["parent_code"]].id
            if item["parent_code"] is not None
            else None
        )
        stmt = (
            pg_insert(PropertyUnit)
            .values(
                code=item["code"],
                parent_id=parent_id,
                type=item["type"],
                name=item["name"],
                surface_m2=item["surface_m2"],
                construction_year=item["construction_year"],
                condition_state=item["condition_state"],
                estimated_value=item["estimated_value"],
            )
            .on_conflict_do_update(
                index_elements=[PropertyUnit.code],
                set_={
                    "parent_id": parent_id,
                    "type": item["type"],
                    "name": item["name"],
                    "surface_m2": item["surface_m2"],
                    "construction_year": item["construction_year"],
                    "condition_state": item["condition_state"],
                    "estimated_value": item["estimated_value"],
                },
            )
            .returning(PropertyUnit)
        )
        result = await session.execute(stmt)
        units_by_code[item["code"]] = result.scalar_one()

    return units_by_code


async def _upsert_demo_users(
    session: AsyncSession, units_by_code: dict[str, PropertyUnit]
) -> dict[UserRole, User]:
    demo_password_hash = hash_password("12345678")
    users_spec: list[tuple[str, str, UserRole, str]] = [
        ("admin@univ-annaba.dz", "ADMIN", UserRole.ADMIN, "UBMA"),
        ("a1@univ-annaba.dz", "A1", UserRole.A1, "FAC-TECH"),
        ("a2@univ-annaba.dz", "A2", UserRole.A2, "BLOC-H"),
        ("a3@univ-annaba.dz", "A3", UserRole.A3, "UBMA"),
        ("n1@univ-annaba.dz", "N1", UserRole.N1, "BLOC-H"),
        ("n2@univ-annaba.dz", "N2", UserRole.N2, "FAC-TECH"),
        ("n3@univ-annaba.dz", "N3", UserRole.N3, "UBMA"),
        ("n4@univ-annaba.dz", "N4", UserRole.N4, "BLOC-K"),
    ]

    users_by_role: dict[UserRole, User] = {}
    for email, full_name, role, unit_code in users_spec:
        unit_id = units_by_code[unit_code].id
        stmt = (
            pg_insert(User)
            .values(
                email=email,
                password_hash=demo_password_hash,
                full_name=full_name,
                role=role,
                unit_id=unit_id,
                is_active=True,
            )
            .on_conflict_do_update(
                index_elements=[User.email],
                set_={
                    "password_hash": demo_password_hash,
                    "full_name": full_name,
                    "role": role,
                    "unit_id": unit_id,
                    "is_active": True,
                },
            )
            .returning(User)
        )
        result = await session.execute(stmt)
        users_by_role[role] = result.scalar_one()

    return users_by_role


async def _cleanup_legacy_units(session: AsyncSession) -> None:
    await session.execute(
        delete(PropertyUnit).where(
            PropertyUnit.code.in_(["BLOC-A", "BLOC-B", "BLOC-C"])
        )
    )


async def _upsert_priority_rules(
    session: AsyncSession, users_by_role: dict[UserRole, User]
) -> None:
    n3_user_id = users_by_role[UserRole.N3].id
    rules_spec = [
        (ReservationUsageType.COURS_REGULIER, 1, True),
        (ReservationUsageType.EXAMEN, 2, False),
        (ReservationUsageType.EVENEMENT, 3, False),
        (ReservationUsageType.REUNION, 4, False),
        (ReservationUsageType.USAGE_LIBRE, 5, False),
    ]
    for usage_type, rank, auto_approve in rules_spec:
        stmt = (
            pg_insert(PriorityRule)
            .values(
                usage_type=usage_type,
                rank=rank,
                auto_approve=auto_approve,
                updated_by=n3_user_id,
            )
            .on_conflict_do_update(
                index_elements=[PriorityRule.usage_type],
                set_={
                    "rank": rank,
                    "auto_approve": auto_approve,
                    "updated_by": n3_user_id,
                },
            )
        )
        await session.execute(stmt)


async def seed_database() -> None:
    async with async_session_factory() as session:
        units_by_code = await _upsert_property_units(session)
        users_by_role = await _upsert_demo_users(session, units_by_code)
        await _cleanup_legacy_units(session)
        await _upsert_priority_rules(session, users_by_role)
        await session.commit()

        user_count = len((await session.execute(select(User))).scalars().all())
        unit_count = len(
            (await session.execute(select(PropertyUnit))).scalars().all()
        )
        room_count = len((await session.execute(select(Room))).scalars().all())
        res_count = len(
            (await session.execute(select(Reservation))).scalars().all()
        )
        ticket_count = len(
            (await session.execute(select(MaintenanceTicket))).scalars().all()
        )
        print(
            f"Seeded UBMA R13 clean baseline: units={unit_count}, users={user_count}, rooms={room_count}, reservations={res_count}, tickets={ticket_count}"
        )


async def main() -> None:
    try:
        await seed_database()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
