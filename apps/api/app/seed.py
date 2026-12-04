import asyncio
import uuid
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Any
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.redis_client import get_redis_client
from app.core.security import hash_password
from app.db import async_session_factory, engine
from app.models import (
    AcademicCalendar,
    AcademicEventType,
    ArbitrageProposal,
    AttributionStatus,
    AuditLog,
    InventoryCondition,
    InventoryItem,
    InventoryMovement,
    MaintenanceProviderType,
    MaintenanceStatus,
    MaintenanceTicket,
    MaintenanceUrgency,
    Notification,
    PreventiveContract,
    PriorityRule,
    PropertyUnit,
    PropertyUnitType,
    R7BudgetStatus,
    Reservation,
    ReservationSource,
    ReservationStatus,
    ReservationUsageStatus,
    ReservationUsageType,
    Room,
    RoomAttribution,
    RoomOwnerScope,
    RoomSpaceType,
    RoomStatus,
    User,
    UserRole,
    UserSubRole,
)
from app.services.clock import CLOCK_OFFSET_KEY
from app.services.rules_v2 import DEFAULT_OPENING_HOURS, compute_ticket_due_at

ALGIERS_TZ = timezone(timedelta(hours=1))

MIAGE_MODULES: tuple[str, ...] = (
    "Information systems",
    "Advanced programming",
    "Microeconomics",
    "Financial accounting",
    "Introduction to management",
    "Data analysis 1",
    "English",
    "Public finance",
    "Commercial law",
)

DD2_MODULES: tuple[str, ...] = (
    "Fichiers et structure de données",
    "Algorithmique et structure de données 3",
    "Systèmes d'information",
    "Théorie des graphes",
    "Théorie du Signal",
    "Electricité 1",
    "Electronique générale 1",
    "Programmation 3",
    "TP Electronique générale 1",
    "Méthodes numérique",
    "Systèmes Automatisés Industriels",
    "English for Technical Communication 1",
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
            "is_map_anchor": False,
        },
        {
            "code": "RECTORAT",
            "parent_code": "UBMA",
            "type": PropertyUnitType.RECTORAT,
            "name": "Rectorat & Services Centraux UBMA",
            "surface_m2": Decimal("12000.00"),
            "construction_year": 1978,
            "condition_state": "bon",
            "estimated_value": Decimal("1450000000.00"),
            "is_map_anchor": False,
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
            "is_map_anchor": False,
        },
        {
            "code": "FAC-SCI",
            "parent_code": "UBMA",
            "type": PropertyUnitType.FACULTE,
            "name": "Faculté des Sciences",
            "surface_m2": Decimal("54000.00"),
            "construction_year": 1979,
            "condition_state": "bon",
            "estimated_value": Decimal("3200000000.00"),
            "is_map_anchor": False,
        },
        {
            "code": "FAC-MED",
            "parent_code": "UBMA",
            "type": PropertyUnitType.FACULTE,
            "name": "Faculté de Médecine",
            "surface_m2": Decimal("48000.00"),
            "construction_year": 1988,
            "condition_state": "bon",
            "estimated_value": Decimal("3800000000.00"),
            "is_map_anchor": False,
        },
        {
            "code": "FAC-DROIT",
            "parent_code": "UBMA",
            "type": PropertyUnitType.FACULTE,
            "name": "Faculté de Droit et Sciences Politiques",
            "surface_m2": Decimal("36000.00"),
            "construction_year": 1995,
            "condition_state": "bon",
            "estimated_value": Decimal("2100000000.00"),
            "is_map_anchor": False,
        },
        {
            "code": "FAC-ECO",
            "parent_code": "UBMA",
            "type": PropertyUnitType.FACULTE,
            "name": "Faculté des Sciences Économiques et de Gestion",
            "surface_m2": Decimal("41000.00"),
            "construction_year": 2001,
            "condition_state": "bon",
            "estimated_value": Decimal("2600000000.00"),
            "is_map_anchor": False,
        },
        {
            "code": "FAC-LET",
            "parent_code": "UBMA",
            "type": PropertyUnitType.FACULTE,
            "name": "Faculté des Lettres et Sciences Humaines",
            "surface_m2": Decimal("39000.00"),
            "construction_year": 1986,
            "condition_state": "moyen",
            "estimated_value": Decimal("1950000000.00"),
            "is_map_anchor": False,
        },
        {
            "code": "FAC-TERRE",
            "parent_code": "UBMA",
            "type": PropertyUnitType.FACULTE,
            "name": "Faculté des Sciences de la Terre",
            "surface_m2": Decimal("31000.00"),
            "construction_year": 1990,
            "condition_state": "moyen",
            "estimated_value": Decimal("1800000000.00"),
            "is_map_anchor": False,
        },
        {
            "code": "FAC-ING",
            "parent_code": "UBMA",
            "type": PropertyUnitType.FACULTE,
            "name": "Faculté des Sciences de l'Ingéniorat",
            "surface_m2": Decimal("52000.00"),
            "construction_year": 2004,
            "condition_state": "bon",
            "estimated_value": Decimal("3400000000.00"),
            "is_map_anchor": False,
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
            "is_map_anchor": True,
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
            "is_map_anchor": True,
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
            "is_map_anchor": True,
        },
        {
            "code": "DEPT-INFO",
            "parent_code": "FAC-TECH",
            "type": PropertyUnitType.DEPARTEMENT,
            "name": "Département Informatique",
            "surface_m2": Decimal("12400.00"),
            "construction_year": 1998,
            "condition_state": "bon",
            "estimated_value": Decimal("1120000000.00"),
            "is_map_anchor": True,
        },
        {
            "code": "DEPT-ELEC",
            "parent_code": "FAC-TECH",
            "type": PropertyUnitType.DEPARTEMENT,
            "name": "Département Électronique",
            "surface_m2": Decimal("11800.00"),
            "construction_year": 1992,
            "condition_state": "bon",
            "estimated_value": Decimal("1040000000.00"),
            "is_map_anchor": True,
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
                opening_hours=DEFAULT_OPENING_HOURS,
                is_map_anchor=item["is_map_anchor"],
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
                    "opening_hours": DEFAULT_OPENING_HOURS,
                    "is_map_anchor": item["is_map_anchor"],
                },
            )
            .returning(PropertyUnit)
        )
        result = await session.execute(stmt)
        units_by_code[item["code"]] = result.scalar_one()

    return units_by_code


async def _upsert_demo_users(
    session: AsyncSession, units_by_code: dict[str, PropertyUnit]
) -> dict[str, User]:
    demo_password_hash = hash_password("12345678")
    users_spec: list[
        tuple[str, str, UserRole, UserSubRole | None, str, str | None, str | None]
    ] = [
        ("admin@univ-annaba.dz", "ADMIN", UserRole.ADMIN, None, "UBMA", None, None),
        ("a1@univ-annaba.dz", "A1", UserRole.A1, None, "FAC-TECH", None, "FAC-TECH"),
        ("a2@univ-annaba.dz", "A2", UserRole.A2, None, "BLOC-H", "DEPT-INFO", "FAC-TECH"),
        ("a2_1@univ-annaba.dz", "A2-1", UserRole.A2, None, "DEPT-INFO", "DEPT-INFO", "FAC-TECH"),
        ("a2_2@univ-annaba.dz", "A2-2", UserRole.A2, None, "DEPT-ELEC", "DEPT-ELEC", "FAC-TECH"),
        ("a3@univ-annaba.dz", "A3", UserRole.A3, UserSubRole.RESPONSABLE_MAINTENANCE, "UBMA", None, "FAC-TECH"),
        ("a3_salles@univ-annaba.dz", "A3-SALLES", UserRole.A3, UserSubRole.GESTIONNAIRE_SALLES, "FAC-TECH", None, "FAC-TECH"),
        ("a3_maint@univ-annaba.dz", "A3-MAINT", UserRole.A3, UserSubRole.RESPONSABLE_MAINTENANCE, "FAC-TECH", None, "FAC-TECH"),
        ("a3_agent@univ-annaba.dz", "A3-AGENT", UserRole.A3, UserSubRole.AGENT_MAINTENANCE, "FAC-TECH", None, "FAC-TECH"),
        ("n1@univ-annaba.dz", "N1", UserRole.N1, None, "BLOC-H", "DEPT-INFO", "FAC-TECH"),
        ("n1_info@univ-annaba.dz", "N1-INFO", UserRole.N1, None, "DEPT-INFO", "DEPT-INFO", "FAC-TECH"),
        ("n1_elec@univ-annaba.dz", "N1-ELEC", UserRole.N1, None, "DEPT-ELEC", "DEPT-ELEC", "FAC-TECH"),
        ("n2@univ-annaba.dz", "N2", UserRole.N2, None, "FAC-TECH", None, "FAC-TECH"),
        ("n3@univ-annaba.dz", "N3", UserRole.N3, None, "RECTORAT", None, None),
        ("n4@univ-annaba.dz", "N4", UserRole.N4, None, "BLOC-K", "DEPT-ELEC", "FAC-TECH"),
    ]

    users_by_email: dict[str, User] = {}
    for email, full_name, role, sub_role, unit_code, dept_code, fac_code in users_spec:
        unit_id = units_by_code[unit_code].id
        dept_id = units_by_code[dept_code].id if dept_code else None
        fac_id = units_by_code[fac_code].id if fac_code else None
        stmt = (
            pg_insert(User)
            .values(
                email=email,
                password_hash=demo_password_hash,
                full_name=full_name,
                role=role,
                sub_role=sub_role,
                unit_id=unit_id,
                department_id=dept_id,
                faculty_id=fac_id,
                is_active=True,
            )
            .on_conflict_do_update(
                index_elements=[User.email],
                set_={
                    "password_hash": demo_password_hash,
                    "full_name": full_name,
                    "role": role,
                    "sub_role": sub_role,
                    "unit_id": unit_id,
                    "department_id": dept_id,
                    "faculty_id": fac_id,
                    "is_active": True,
                },
            )
            .returning(User)
        )
        result = await session.execute(stmt)
        users_by_email[email] = result.scalar_one()

    return users_by_email


async def _reset_operational_data(session: AsyncSession) -> None:
    await session.execute(delete(InventoryMovement))
    await session.execute(delete(InventoryItem))
    await session.execute(delete(RoomAttribution))
    await session.execute(delete(AcademicCalendar))
    await session.execute(delete(ArbitrageProposal))
    await session.execute(delete(Notification))
    await session.execute(delete(AuditLog))
    await session.execute(delete(MaintenanceTicket))
    await session.execute(delete(Reservation))
    await session.execute(delete(PreventiveContract))
    await session.execute(delete(Room))
    await session.execute(
        delete(PropertyUnit).where(
            PropertyUnit.code.in_(["BLOC-A", "BLOC-B", "BLOC-C"])
        )
    )


async def _upsert_priority_rules(
    session: AsyncSession, users_by_email: dict[str, User]
) -> None:
    n3_user_id = users_by_email["n3@univ-annaba.dz"].id
    rules_spec = [
        (ReservationUsageType.COURS_REGULIER, 1, True),
        (ReservationUsageType.EXAMEN, 2, False),
        (ReservationUsageType.MANIFESTATION, 3, False),
        (ReservationUsageType.EVENEMENT, 3, False),
        (ReservationUsageType.SOUTENANCE, 4, False),
        (ReservationUsageType.REUNION, 5, False),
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


def _room_specs() -> list[dict[str, Any]]:
    specs: list[tuple] = [
        ("BLOC-H", "H-101", "Salle TD H-101", 1, RoomSpaceType.TD, 40, 48, True, False, True, True, True, ["MIAGE L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-H", "H-102", "Salle TD H-102", 1, RoomSpaceType.TD, 40, 48, True, True, True, True, True, ["MIAGE L2", "Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-H", "H-103", "Salle TD H-103", 1, RoomSpaceType.TD, 36, 42, True, False, True, True, False, ["Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-H", "H-104", "Salle TD H-104", 1, RoomSpaceType.TD, 36, 42, True, False, True, False, True, ["MIAGE L2"], RoomStatus.MAINTENANCE, RoomOwnerScope.FACULTE),
        ("BLOC-H", "H-105", "Salle TD H-105", 1, RoomSpaceType.TD, 44, 52, True, True, True, True, True, ["MIAGE L2", "Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-H", "H-106", "Salle TD H-106", 1, RoomSpaceType.TD, 40, 45, True, False, False, True, True, ["Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-H", "H-107", "Salle TP H-107", 1, RoomSpaceType.TP, 28, 32, True, True, True, True, True, ["MIAGE L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-H", "H-108", "Salle TP H-108", 1, RoomSpaceType.TP, 28, 32, True, False, True, True, True, ["Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-H", "H-201", "Salle TD H-201", 2, RoomSpaceType.TD, 42, 50, True, False, True, False, True, ["MIAGE L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-H", "H-202", "Salle TD H-202", 2, RoomSpaceType.TD, 42, 50, True, True, True, False, True, ["Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-H", "H-203", "Salle Réunion H-203", 2, RoomSpaceType.REUNION, 24, 30, True, True, True, False, True, ["MIAGE L2", "Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-H", "H-204", "Salle Visio H-204", 2, RoomSpaceType.VISIOCONFERENCE, 32, 38, True, True, True, False, True, ["MIAGE L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-H", "AMPHI-H1", "Amphithéâtre H1", 0, RoomSpaceType.AMPHITHEATRE, 180, 210, True, False, True, True, True, ["MIAGE L2", "Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-H", "LABO-H1", "Laboratoire Systèmes H1", 0, RoomSpaceType.LABO_PEDAGOGIQUE, 24, 28, True, False, True, True, True, ["Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-J", "J-01", "Salle TD J-01", 0, RoomSpaceType.TD, 40, 48, True, False, True, True, True, ["MIAGE L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-J", "J-02", "Salle TD J-02", 0, RoomSpaceType.TD, 40, 48, True, True, True, True, True, ["Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-J", "J-03", "Salle TD J-03", 0, RoomSpaceType.TD, 45, 55, True, False, True, True, True, ["MIAGE L2", "Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-J", "J-04", "Salle TP Informatique J-04", 1, RoomSpaceType.TP, 30, 34, True, True, True, True, True, ["MIAGE L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-J", "J-05", "Salle TP Informatique J-05", 1, RoomSpaceType.TP, 30, 34, True, True, True, True, True, ["Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-J", "J-06", "Salle TD J-06", 1, RoomSpaceType.TD, 38, 44, True, False, True, False, True, ["MIAGE L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-J", "J-07", "Salle TD J-07", 1, RoomSpaceType.TD, 38, 44, True, False, True, False, True, ["Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-J", "J-08", "Salle TD J-08", 2, RoomSpaceType.TD, 44, 52, True, True, True, False, True, ["MIAGE L2", "Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-J", "J-09", "Salle TP Réseaux J-09", 2, RoomSpaceType.TP, 26, 30, True, False, True, False, True, ["Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-J", "J-10", "Salle TP Bases de Données J-10", 2, RoomSpaceType.TP, 26, 30, True, True, True, False, True, ["MIAGE L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-J", "J-11", "Salle Réunion J-11", 2, RoomSpaceType.REUNION, 20, 26, True, True, True, False, True, ["MIAGE L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-J", "AMPHI-J1", "Amphithéâtre J1", 0, RoomSpaceType.AMPHITHEATRE, 220, 250, True, False, True, True, True, ["MIAGE L2", "Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-J", "CONF-J1", "Salle de Conférences J1", 0, RoomSpaceType.VISIOCONFERENCE, 90, 110, True, True, True, True, True, ["MIAGE L2", "Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-K", "K-01", "Salle TD K-01", 0, RoomSpaceType.TD, 40, 46, True, False, True, True, True, ["Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-K", "K-02", "Salle TD K-02", 0, RoomSpaceType.TD, 40, 46, True, False, True, True, False, ["MIAGE L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-K", "K-03", "Salle TD K-03", 1, RoomSpaceType.TD, 36, 42, True, True, True, True, True, ["Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-K", "K-04", "Salle TP Électronique K-04", 1, RoomSpaceType.TP, 24, 28, True, False, True, True, True, ["Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-K", "K-05", "Salle TP Automatisme K-05", 1, RoomSpaceType.TP, 24, 28, True, False, True, False, True, ["Double Diplomation L2"], RoomStatus.MAINTENANCE, RoomOwnerScope.FACULTE),
        ("BLOC-K", "K-06", "Salle TD K-06", 1, RoomSpaceType.TD, 42, 50, True, False, True, False, True, ["MIAGE L2", "Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-K", "K-07", "Salle TD K-07", 2, RoomSpaceType.TD, 42, 50, True, True, True, False, True, ["MIAGE L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-K", "K-08", "Salle TP Signal K-08", 2, RoomSpaceType.TP, 26, 30, True, False, True, False, True, ["Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-K", "K-09", "Salle TD K-09", 2, RoomSpaceType.TD, 36, 40, True, False, False, False, True, ["MIAGE L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-K", "K-10", "Salle TD K-10", 2, RoomSpaceType.TD, 36, 40, True, False, True, False, True, ["Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-K", "K-11", "Salle Réunion K-11", 2, RoomSpaceType.REUNION, 22, 28, True, True, True, False, True, ["MIAGE L2", "Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-K", "LABO-K1", "Labo Électronique Générale K1", 0, RoomSpaceType.LABO_PEDAGOGIQUE, 24, 28, True, False, True, True, True, ["Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("BLOC-K", "LABO-K2", "Labo Automates Industriels K2", 0, RoomSpaceType.LABO_PEDAGOGIQUE, 24, 28, True, True, True, True, True, ["Double Diplomation L2"], RoomStatus.DISPONIBLE, RoomOwnerScope.FACULTE),
        ("RECTORAT", "RECT-AUD-01", "Auditorium Central", 0, RoomSpaceType.AMPHITHEATRE, 400, 450, True, True, True, True, True, ["UBMA Central"], RoomStatus.DISPONIBLE, RoomOwnerScope.RECTORAT),
        ("RECTORAT", "RECT-CONF-01", "Salle des Conférences Rectorat", 1, RoomSpaceType.VISIOCONFERENCE, 80, 100, True, True, True, True, True, ["UBMA Central"], RoomStatus.DISPONIBLE, RoomOwnerScope.RECTORAT),
    ]
    rows: list[dict[str, Any]] = []
    for (
        b_code,
        code,
        name,
        floor,
        space_type,
        nom_cap,
        max_cap,
        vp,
        tbi,
        clim,
        pmr,
        reseau,
        diplomas,
        status_val,
        owner_scope,
    ) in specs:
        rows.append(
            {
                "building_code": b_code,
                "code": code,
                "name": name,
                "floor_level": floor,
                "space_type": space_type,
                "nominal_capacity": nom_cap,
                "max_capacity": max_cap,
                "exam_capacity": max(1, nom_cap // 2),
                "owner_scope": owner_scope,
                "equipment": {
                    "vp": vp,
                    "tbi": tbi,
                    "clim": clim,
                    "pmr": pmr,
                    "reseau": reseau,
                    "diploma_programs": diplomas,
                },
                "status": status_val,
            }
        )
    return rows


async def _seed_rooms(
    session: AsyncSession,
    units_by_code: dict[str, PropertyUnit],
    users_by_email: dict[str, User],
) -> dict[str, Room]:
    rooms_by_code: dict[str, Room] = {}
    for spec in _room_specs():
        building_id = units_by_code[spec["building_code"]].id
        if spec["owner_scope"] == RoomOwnerScope.RECTORAT:
            responsible = users_by_email["n3@univ-annaba.dz"].id
        elif spec["space_type"] == RoomSpaceType.LABO_PEDAGOGIQUE:
            responsible = users_by_email["n4@univ-annaba.dz"].id
        else:
            responsible = users_by_email["n1@univ-annaba.dz"].id
        room = Room(
            code=spec["code"],
            name=spec["name"],
            unit_id=building_id,
            building_id=building_id,
            floor_level=spec["floor_level"],
            space_type=spec["space_type"],
            nominal_capacity=spec["nominal_capacity"],
            max_capacity=spec["max_capacity"],
            exam_capacity=spec["exam_capacity"],
            owner_scope=spec["owner_scope"],
            equipment=spec["equipment"],
            responsible_user_id=responsible,
            status=spec["status"],
            qr_passport_token=uuid.uuid4(),
        )
        session.add(room)
        rooms_by_code[spec["code"]] = room
    await session.flush()
    return rooms_by_code


async def _seed_attributions_2025_s2(
    session: AsyncSession,
    rooms_by_code: dict[str, Room],
    units_by_code: dict[str, PropertyUnit],
    users_by_email: dict[str, User],
) -> int:
    dept_info_id = units_by_code["DEPT-INFO"].id
    dept_elec_id = units_by_code["DEPT-ELEC"].id
    n2_id = users_by_email["n2@univ-annaba.dz"].id
    now_utc = datetime.now(timezone.utc)
    count = 0

    for code, room in rooms_by_code.items():
        if room.owner_scope == RoomOwnerScope.RECTORAT:
            continue
        if code in ("AMPHI-H1", "AMPHI-J1"):
            dept_id = None
            shared = [
                {"day": "sun", "start": "08:00", "end": "18:00", "department_id": str(dept_info_id)},
                {"day": "mon", "start": "08:00", "end": "18:00", "department_id": str(dept_info_id)},
                {"day": "tue", "start": "08:00", "end": "18:00", "department_id": str(dept_elec_id)},
                {"day": "wed", "start": "08:00", "end": "18:00", "department_id": str(dept_elec_id)},
                {"day": "thu", "start": "08:00", "end": "18:00", "department_id": str(dept_elec_id)},
            ]
        elif code.startswith("K-") or code.startswith("LABO-K"):
            dept_id = dept_elec_id
            shared = []
        else:
            dept_id = dept_info_id
            shared = []

        session.add(
            RoomAttribution(
                room_id=room.id,
                semester="2025-S2",
                department_id=dept_id,
                shared_slots=shared,
                status=AttributionStatus.PUBLIEE,
                attributed_by_id=n2_id,
                published_at=now_utc - timedelta(days=90),
            )
        )
        count += 1
    await session.flush()
    return count


async def _seed_academic_calendar(session: AsyncSession) -> int:
    today_local = datetime.now(ALGIERS_TZ).date()
    entries = [
        AcademicCalendar(
            event_type=AcademicEventType.JOUR_FERIE,
            label="1er Novembre — Fête de la Révolution",
            start_date=date(today_local.year, 11, 1),
            end_date=date(today_local.year, 11, 1),
        ),
        AcademicCalendar(
            event_type=AcademicEventType.JOUR_FERIE,
            label="12 Janvier — Yennayer",
            start_date=date(today_local.year + 1, 1, 12),
            end_date=date(today_local.year + 1, 1, 12),
        ),
        AcademicCalendar(
            event_type=AcademicEventType.VACANCES,
            label="Vacances d'Hiver Universitaires",
            start_date=date(today_local.year, 12, 20),
            end_date=date(today_local.year, 12, 26),
        ),
        AcademicCalendar(
            event_type=AcademicEventType.PERIODE_EXAMENS,
            label="Session d'Examens Semestre Impair",
            start_date=date(today_local.year + 1, 1, 14),
            end_date=date(today_local.year + 1, 1, 28),
        ),
    ]
    for entry in entries:
        session.add(entry)
    await session.flush()
    return len(entries)


async def _seed_inventory_items(
    session: AsyncSession,
    rooms_by_code: dict[str, Room],
    users_by_email: dict[str, User],
) -> int:
    fac_rooms = [
        r for r in rooms_by_code.values() if r.owner_scope == RoomOwnerScope.FACULTE
    ]
    mover_id = users_by_email["a3_salles@univ-annaba.dz"].id
    catalog = [
        ("Vidéoprojecteur Laser Epson EB-L200F", "audiovisuel", InventoryCondition.BON),
        ("Climatiseur Split Condor 24000 BTU", "climatisation", InventoryCondition.BON),
        ("Tableau Blanc Interactif (TBI)", "audiovisuel", InventoryCondition.NEUF),
        ("Poste PC TP Dell OptiPlex 7010", "informatique", InventoryCondition.BON),
        ("Oscilloscope Numérique Rigol DS1104Z", "laboratoire", InventoryCondition.USURE),
        ("Lot 20 Tables & Chaises Pédagogiques", "mobilier", InventoryCondition.BON),
        ("Switch Cisco Catalyst 2960-X 24P", "informatique", InventoryCondition.NEUF),
        ("Micro-cravate & Amplificateur Salle", "audiovisuel", InventoryCondition.HORS_SERVICE),
    ]
    items: list[InventoryItem] = []
    for idx in range(300):
        room = fac_rooms[idx % len(fac_rooms)]
        desig, cat, cond = catalog[idx % len(catalog)]
        if idx % 25 != 7 and cond == InventoryCondition.HORS_SERVICE:
            cond = InventoryCondition.BON
        item = InventoryItem(
            inventory_number=f"INV-R7-{idx + 1:04d}",
            designation=desig,
            category=cat,
            condition=cond,
            room_id=room.id,
            entry_date=date(2025, 9, 15),
        )
        session.add(item)
        items.append(item)
    await session.flush()

    for item in items:
        session.add(
            InventoryMovement(
                item_id=item.id,
                from_room_id=None,
                to_room_id=item.room_id,
                moved_by_id=mover_id,
                reason="Dotation initiale inventaire R7",
            )
        )
    await session.flush()
    return len(items)


async def _seed_reservations(
    session: AsyncSession,
    rooms_by_code: dict[str, Room],
    users_by_email: dict[str, User],
) -> int:
    today_local = datetime.now(ALGIERS_TZ).date()
    start_anchor = today_local - timedelta(days=7)
    academic_days: list[date] = []
    cursor = start_anchor
    while len(academic_days) < 10:
        if cursor.weekday() in (6, 0, 1, 2, 3):
            academic_days.append(cursor)
        cursor += timedelta(days=1)

    slots: list[tuple[time, time]] = [
        (time(8, 0), time(10, 0)),
        (time(10, 0), time(12, 0)),
        (time(13, 0), time(15, 0)),
        (time(15, 0), time(17, 0)),
    ]

    available_rooms = [
        r
        for r in rooms_by_code.values()
        if r.status == RoomStatus.DISPONIBLE
        and r.owner_scope == RoomOwnerScope.FACULTE
    ]

    all_modules = [("MIAGE", m) for m in MIAGE_MODULES] + [
        ("DD2", m) for m in DD2_MODULES
    ]

    statuses_cycle: list[ReservationStatus] = [
        ReservationStatus.CONFIRMEE,
        ReservationStatus.CONFIRMEE,
        ReservationStatus.CONFIRMEE,
        ReservationStatus.CONFIRMEE,
        ReservationStatus.CONFIRMEE,
        ReservationStatus.CONFIRMEE,
        ReservationStatus.CONFIRMEE,
        ReservationStatus.DEMANDEE,
        ReservationStatus.DEMANDEE,
        ReservationStatus.EN_ARBITRAGE,
        ReservationStatus.ANNULEE,
        ReservationStatus.REFUSEE,
    ]

    usage_by_prefix: dict[str, tuple[ReservationUsageType, int]] = {
        "Cours": (ReservationUsageType.COURS_REGULIER, 1),
        "TD": (ReservationUsageType.COURS_REGULIER, 1),
        "TP": (ReservationUsageType.COURS_REGULIER, 1),
        "Examen": (ReservationUsageType.EXAMEN, 2),
        "Rattrapage": (ReservationUsageType.EXAMEN, 2),
    }

    prefixes = ("Cours", "TD", "TP", "Examen", "Rattrapage")
    requester_emails = (
        "a2@univ-annaba.dz",
        "n1@univ-annaba.dz",
        "n2@univ-annaba.dz",
        "a2_1@univ-annaba.dz",
        "a2_2@univ-annaba.dz",
        "n4@univ-annaba.dz",
    )

    candidate_pairs: list[tuple[Room, date, tuple[time, time]]] = []
    for day in academic_days:
        for slot in slots:
            for room in available_rooms:
                candidate_pairs.append((room, day, slot))

    r2_unopened_count = 0
    ui_unused_count = 0
    created = 0
    for idx in range(150):
        room, day, (st, et) = candidate_pairs[idx]
        start_dt = datetime.combine(day, st, tzinfo=ALGIERS_TZ)
        end_dt = datetime.combine(day, et, tzinfo=ALGIERS_TZ)

        prog_tag, mod_name = all_modules[idx % len(all_modules)]
        prefix = prefixes[idx % len(prefixes)]
        if room.space_type == RoomSpaceType.AMPHITHEATRE:
            prefix = "Cours" if idx % 3 != 0 else "Examen"
        elif room.space_type in (RoomSpaceType.TP, RoomSpaceType.LABO_PEDAGOGIQUE):
            prefix = "TP"
        elif room.space_type == RoomSpaceType.REUNION:
            prefix = "TD" if idx % 2 == 0 else "Rattrapage"

        usage_type, rank = usage_by_prefix[prefix]
        status_val = statuses_cycle[idx % len(statuses_cycle)]
        req_email = requester_emails[idx % len(requester_emails)]
        requester = users_by_email[req_email]
        validator = (
            users_by_email["n2@univ-annaba.dz"].id
            if status_val in (ReservationStatus.CONFIRMEE, ReservationStatus.REFUSEE)
            else None
        )
        if usage_type == ReservationUsageType.EXAMEN:
            headcount = max(10, min(room.exam_capacity, room.nominal_capacity // 2))
        else:
            headcount = max(12, min(room.nominal_capacity - 2, room.max_capacity))

        source = ReservationSource.UI
        attendance_opened: bool | None = None
        usage_status = ReservationUsageStatus.INCONNU
        if status_val == ReservationStatus.CONFIRMEE:
            if r2_unopened_count < 20 and usage_type == ReservationUsageType.COURS_REGULIER:
                source = ReservationSource.R2
                attendance_opened = False
                r2_unopened_count += 1
            elif ui_unused_count < 10:
                usage_status = ReservationUsageStatus.NON
                ui_unused_count += 1
            else:
                usage_status = ReservationUsageStatus.OUI

        session.add(
            Reservation(
                room_id=room.id,
                requester_id=requester.id,
                start_time=start_dt,
                end_time=end_dt,
                motif=f"{prefix} — {mod_name} ({prog_tag})",
                usage_type=usage_type,
                priority_rank=rank,
                headcount=headcount,
                required_equipment={"vp": True},
                status=status_val,
                rejection_reason=(
                    "Créneau réservé pour session d'examen prioritaire."
                    if status_val == ReservationStatus.REFUSEE
                    else None
                ),
                source=source,
                attendance_opened=attendance_opened,
                usage_status=usage_status,
                idempotency_key=f"SEED-RES-{idx + 1:03d}",
                validated_by=validator,
            )
        )
        created += 1

    await session.flush()
    return created


async def _seed_maintenance_tickets(
    session: AsyncSession,
    rooms_by_code: dict[str, Room],
    users_by_email: dict[str, User],
) -> int:
    reporter_a2 = users_by_email["a2@univ-annaba.dz"].id
    reporter_n1 = users_by_email["n1@univ-annaba.dz"].id
    now_utc = datetime.now(timezone.utc)

    tickets_spec: list[dict[str, Any]] = [
        {
            "number": "MT-2026-0001",
            "room_code": "H-104",
            "reporter": reporter_n1,
            "desc": "Climatiseur central en fuite d'eau sur le mur est — mise hors tension requise.",
            "urgency": MaintenanceUrgency.HAUTE,
            "status": MaintenanceStatus.EN_COURS,
            "progress": 60,
            "provider_type": MaintenanceProviderType.EXTERNE,
            "provider_name": "SARL Annaba Froid Industriel",
            "quote": Decimal("120000.00"),
            "final_cost": None,
            "r7": R7BudgetStatus.APPROVED,
            "start": now_utc - timedelta(hours=3),
            "end": now_utc + timedelta(hours=5),
            "is_blocking": True,
            "created_at": now_utc - timedelta(hours=12),
            "due_at": compute_ticket_due_at(MaintenanceUrgency.HAUTE, now_utc - timedelta(hours=12)),
        },
        {
            "number": "MT-2026-0002",
            "room_code": "K-05",
            "reporter": reporter_n1,
            "desc": "Panne d'alimentation sur deux bancs d'oscilloscopes et disjoncteur TP automatisme.",
            "urgency": MaintenanceUrgency.CRITIQUE,
            "status": MaintenanceStatus.PLANIFIE,
            "progress": 15,
            "provider_type": MaintenanceProviderType.INTERNE,
            "provider_name": "Service Électricité Campus Sidi Amar",
            "quote": Decimal("45000.00"),
            "final_cost": None,
            "r7": R7BudgetStatus.APPROVED,
            "start": now_utc + timedelta(hours=2),
            "end": now_utc + timedelta(hours=6),
            "is_blocking": True,
            "created_at": now_utc - timedelta(hours=6),
            "due_at": compute_ticket_due_at(MaintenanceUrgency.CRITIQUE, now_utc - timedelta(hours=6)),
        },
        {
            "number": "MT-2026-0003",
            "room_code": "H-101",
            "reporter": reporter_a2,
            "desc": "Lampe du vidéoprojecteur (data show) grillée — aucune projection possible.",
            "urgency": MaintenanceUrgency.URGENT,
            "status": MaintenanceStatus.DECLARE,
            "progress": 0,
            "provider_type": MaintenanceProviderType.INTERNE,
            "provider_name": None,
            "quote": None,
            "final_cost": None,
            "r7": R7BudgetStatus.PENDING,
            "start": None,
            "end": None,
            "is_blocking": False,
            "created_at": now_utc - timedelta(hours=30),
            "due_at": now_utc - timedelta(hours=6),
        },
        {
            "number": "MT-2026-0004",
            "room_code": "J-04",
            "reporter": reporter_a2,
            "desc": "Prise réseau RJ45 murale rangée B défectueuse (absence de lien Ethernet).",
            "urgency": MaintenanceUrgency.MOYENNE,
            "status": MaintenanceStatus.DECLARE,
            "progress": 0,
            "provider_type": MaintenanceProviderType.INTERNE,
            "provider_name": None,
            "quote": None,
            "final_cost": None,
            "r7": R7BudgetStatus.PENDING,
            "start": None,
            "end": None,
            "is_blocking": False,
            "created_at": now_utc - timedelta(hours=8),
            "due_at": compute_ticket_due_at(MaintenanceUrgency.MOYENNE, now_utc - timedelta(hours=8)),
        },
        {
            "number": "MT-2026-0005",
            "room_code": "AMPHI-H1",
            "reporter": reporter_n1,
            "desc": "Déclenchement intempestif du disjoncteur éclairage rangées supérieures.",
            "urgency": MaintenanceUrgency.HAUTE,
            "status": MaintenanceStatus.PLANIFIE,
            "progress": 20,
            "provider_type": MaintenanceProviderType.INTERNE,
            "provider_name": "Équipe Maintenance Bâtiment UBMA",
            "quote": Decimal("32000.00"),
            "final_cost": None,
            "r7": R7BudgetStatus.APPROVED,
            "start": now_utc + timedelta(days=1),
            "end": now_utc + timedelta(days=1, hours=3),
            "is_blocking": False,
            "created_at": now_utc - timedelta(hours=10),
            "due_at": compute_ticket_due_at(MaintenanceUrgency.HAUTE, now_utc - timedelta(hours=10)),
        },
        {
            "number": "MT-2026-0006",
            "room_code": "J-02",
            "reporter": reporter_a2,
            "desc": "Platine murale HDMI du vidéoprojecteur arrachée — signal vidéo intermittent.",
            "urgency": MaintenanceUrgency.MOYENNE,
            "status": MaintenanceStatus.EN_COURS,
            "progress": 75,
            "provider_type": MaintenanceProviderType.INTERNE,
            "provider_name": "Atelier Audiovisuel Faculté",
            "quote": Decimal("18500.00"),
            "final_cost": None,
            "r7": R7BudgetStatus.APPROVED,
            "start": now_utc - timedelta(hours=2),
            "end": now_utc + timedelta(hours=2),
            "is_blocking": False,
            "created_at": now_utc - timedelta(days=4),
            "due_at": compute_ticket_due_at(MaintenanceUrgency.MOYENNE, now_utc - timedelta(days=4)),
        },
        {
            "number": "MT-2026-0007",
            "room_code": "K-01",
            "reporter": reporter_n1,
            "desc": "Serrure de porte d'entrée bloquée — remplacement du cylindre effectué.",
            "urgency": MaintenanceUrgency.MOYENNE,
            "status": MaintenanceStatus.RESOLU,
            "progress": 95,
            "provider_type": MaintenanceProviderType.INTERNE,
            "provider_name": "Menuiserie & Serrurerie UBMA",
            "quote": Decimal("12000.00"),
            "final_cost": Decimal("11500.00"),
            "r7": R7BudgetStatus.APPROVED,
            "start": now_utc - timedelta(days=2),
            "end": now_utc - timedelta(days=2, hours=-2),
            "is_blocking": False,
            "created_at": now_utc - timedelta(days=3),
            "due_at": compute_ticket_due_at(MaintenanceUrgency.MOYENNE, now_utc - timedelta(days=3)),
        },
        {
            "number": "MT-2026-0008",
            "room_code": "H-202",
            "reporter": reporter_a2,
            "desc": "Fixation murale du tableau blanc desserrée côté droit — resserrage et chevillage.",
            "urgency": MaintenanceUrgency.BASSE,
            "status": MaintenanceStatus.RESOLU,
            "progress": 90,
            "provider_type": MaintenanceProviderType.INTERNE,
            "provider_name": "Atelier Technique Bloc H",
            "quote": Decimal("9000.00"),
            "final_cost": Decimal("8500.00"),
            "r7": R7BudgetStatus.APPROVED,
            "start": now_utc - timedelta(days=3),
            "end": now_utc - timedelta(days=3, hours=-2),
            "is_blocking": False,
            "created_at": now_utc - timedelta(days=4),
            "due_at": compute_ticket_due_at(MaintenanceUrgency.BASSE, now_utc - timedelta(days=4)),
        },
        {
            "number": "MT-2026-0009",
            "room_code": "J-02",
            "reporter": reporter_a2,
            "desc": "Ballast de réglette néon hors service sur deux luminaires en J-02 — remplacé par LED.",
            "urgency": MaintenanceUrgency.BASSE,
            "status": MaintenanceStatus.CLOTURE,
            "progress": 100,
            "provider_type": MaintenanceProviderType.INTERNE,
            "provider_name": "Service Électricité Campus Sidi Amar",
            "quote": Decimal("15000.00"),
            "final_cost": Decimal("14200.00"),
            "r7": R7BudgetStatus.APPROVED,
            "start": now_utc - timedelta(days=10),
            "end": now_utc - timedelta(days=10, hours=-2),
            "is_blocking": False,
            "created_at": now_utc - timedelta(days=11),
            "due_at": compute_ticket_due_at(MaintenanceUrgency.BASSE, now_utc - timedelta(days=11)),
        },
        {
            "number": "MT-2026-0010",
            "room_code": "K-03",
            "reporter": reporter_n1,
            "desc": "Loquet de fenêtre cassé côté cour — remplacement et étanchéité validés.",
            "urgency": MaintenanceUrgency.BASSE,
            "status": MaintenanceStatus.CLOTURE,
            "progress": 100,
            "provider_type": MaintenanceProviderType.INTERNE,
            "provider_name": "Menuiserie & Serrurerie UBMA",
            "quote": Decimal("7500.00"),
            "final_cost": Decimal("7500.00"),
            "r7": R7BudgetStatus.APPROVED,
            "start": now_utc - timedelta(days=6),
            "end": now_utc - timedelta(days=6, hours=-1),
            "is_blocking": False,
            "created_at": now_utc - timedelta(days=7),
            "due_at": compute_ticket_due_at(MaintenanceUrgency.BASSE, now_utc - timedelta(days=7)),
        },
    ]

    for item in tickets_spec:
        room = rooms_by_code[item["room_code"]]
        session.add(
            MaintenanceTicket(
                ticket_number=item["number"],
                room_id=room.id,
                reporter_id=item["reporter"],
                description=item["desc"],
                urgency=item["urgency"],
                photos=[],
                ai_triage_result=None,
                exam_escalation_flag=(item["urgency"] == MaintenanceUrgency.CRITIQUE),
                status=item["status"],
                progress_pct=item["progress"],
                scheduled_start=item["start"],
                scheduled_end=item["end"],
                provider_type=item["provider_type"],
                provider_name=item["provider_name"],
                quote_amount=item["quote"],
                final_cost=item["final_cost"],
                r7_budget_status=item["r7"],
                due_at=item["due_at"],
                escalation_level=0,
                is_blocking=item["is_blocking"],
                is_recurring_alert=False,
                created_at=item["created_at"],
            )
        )

    await session.flush()
    return len(tickets_spec)


async def seed_database() -> None:
    async with async_session_factory() as session:
        await _reset_operational_data(session)
        units_by_code = await _upsert_property_units(session)
        users_by_email = await _upsert_demo_users(session, units_by_code)
        await _upsert_priority_rules(session, users_by_email)
        rooms_by_code = await _seed_rooms(session, units_by_code, users_by_email)
        await _seed_attributions_2025_s2(
            session, rooms_by_code, units_by_code, users_by_email
        )
        await _seed_academic_calendar(session)
        await _seed_inventory_items(session, rooms_by_code, users_by_email)
        await _seed_reservations(session, rooms_by_code, users_by_email)
        await _seed_maintenance_tickets(session, rooms_by_code, users_by_email)
        await session.commit()

        faculties_count = await session.scalar(
            select(func.count(PropertyUnit.id)).where(
                PropertyUnit.type == PropertyUnitType.FACULTE
            )
        )
        depts_count = await session.scalar(
            select(func.count(PropertyUnit.id)).where(
                PropertyUnit.type == PropertyUnitType.DEPARTEMENT
            )
        )
        rooms_count = await session.scalar(select(func.count(Room.id)))
        rectorat_rooms_count = await session.scalar(
            select(func.count(Room.id)).where(
                Room.owner_scope == RoomOwnerScope.RECTORAT
            )
        )
        maint_rooms_count = await session.scalar(
            select(func.count(Room.id)).where(
                Room.status == RoomStatus.MAINTENANCE
            )
        )
        users_count = await session.scalar(select(func.count(User.id)))
        attrs_count = await session.scalar(select(func.count(RoomAttribution.id)))
        cal_count = await session.scalar(select(func.count(AcademicCalendar.id)))
        inv_count = await session.scalar(select(func.count(InventoryItem.id)))
        reservations_count = await session.scalar(
            select(func.count(Reservation.id))
        )
        r2_unopened_count = await session.scalar(
            select(func.count(Reservation.id)).where(
                Reservation.source == ReservationSource.R2,
                Reservation.attendance_opened.is_(False),
            )
        )
        tickets_count = await session.scalar(
            select(func.count(MaintenanceTicket.id))
        )
        print(
            f"faculties={faculties_count}, departments={depts_count}, "
            f"rooms={rooms_count}, rectorat_rooms={rectorat_rooms_count}, "
            f"rooms_in_maintenance={maint_rooms_count}, users={users_count}, "
            f"attributions={attrs_count}, academic_calendar={cal_count}, "
            f"inventory_items={inv_count}, reservations={reservations_count}, "
            f"r2_unopened={r2_unopened_count}, maintenance_tickets={tickets_count}"
        )

    try:
        redis_client = get_redis_client()
        await redis_client.set(CLOCK_OFFSET_KEY, "0")
        await redis_client.incr("r13:rooms:cache_version")
        await redis_client.aclose()
    except Exception:
        return


async def main() -> None:
    try:
        await seed_database()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
