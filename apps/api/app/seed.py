import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.security import hash_password
from app.db import async_session_factory, engine
from app.models import (
    MaintenanceProviderType,
    MaintenanceStatus,
    MaintenanceTicket,
    MaintenanceUrgency,
    PriorityRule,
    PropertyUnit,
    PropertyUnitType,
    R7BudgetStatus,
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

ALGIERS_TZ = timezone(timedelta(hours=1))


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
            "code": "BLOC-A",
            "parent_code": "FAC-TECH",
            "type": PropertyUnitType.BATIMENT,
            "name": "Bloc A — Enseignement",
            "surface_m2": Decimal("14200.00"),
            "construction_year": 1985,
            "condition_state": "bon",
            "estimated_value": Decimal("980000000.00"),
        },
        {
            "code": "BLOC-B",
            "parent_code": "FAC-TECH",
            "type": PropertyUnitType.BATIMENT,
            "name": "Bloc B — Laboratoires & TP",
            "surface_m2": Decimal("16800.00"),
            "construction_year": 1994,
            "condition_state": "moyen",
            "estimated_value": Decimal("1350000000.00"),
        },
        {
            "code": "BLOC-C",
            "parent_code": "FAC-TECH",
            "type": PropertyUnitType.BATIMENT,
            "name": "Bloc C — Amphithéâtres & Conférences",
            "surface_m2": Decimal("19500.00"),
            "construction_year": 2008,
            "condition_state": "bon",
            "estimated_value": Decimal("1620000000.00"),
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
        ("a2@univ-annaba.dz", "A2", UserRole.A2, "BLOC-A"),
        ("a3@univ-annaba.dz", "A3", UserRole.A3, "UBMA"),
        ("n1@univ-annaba.dz", "N1", UserRole.N1, "BLOC-A"),
        ("n2@univ-annaba.dz", "N2", UserRole.N2, "FAC-TECH"),
        ("n3@univ-annaba.dz", "N3", UserRole.N3, "UBMA"),
        ("n4@univ-annaba.dz", "N4", UserRole.N4, "BLOC-B"),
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


def _build_rooms_spec() -> list[dict[str, Any]]:
    rooms: list[dict[str, Any]] = []

    amphi_caps = [
        (220, 250),
        (180, 210),
        (160, 190),
        (150, 180),
        (130, 155),
        (120, 140),
    ]
    for idx, (nom, max_c) in enumerate(amphi_caps, start=1):
        rooms.append(
            {
                "code": f"C-AMPHI-0{idx}",
                "name": f"Amphithéâtre {idx}",
                "building_code": "BLOC-C",
                "floor_level": 0 if idx <= 3 else 1,
                "space_type": RoomSpaceType.AMPHITHEATRE,
                "nominal_capacity": nom,
                "max_capacity": max_c,
                "equipment": {
                    "vp": True,
                    "tbi": idx <= 2,
                    "clim": idx <= 4,
                    "pmr": idx <= 4,
                    "reseau": True,
                },
                "status": RoomStatus.DISPONIBLE,
                "responsible_role": UserRole.N2,
            }
        )

    td_floor1_caps = [40, 45, 50, 55, 36, 45]
    td_floor1_max = [45, 50, 55, 60, 40, 50]
    for idx in range(1, 7):
        rooms.append(
            {
                "code": f"A-TD-10{idx}",
                "name": f"Salle TD A-10{idx}",
                "building_code": "BLOC-A",
                "floor_level": 1,
                "space_type": RoomSpaceType.TD,
                "nominal_capacity": td_floor1_caps[idx - 1],
                "max_capacity": td_floor1_max[idx - 1],
                "equipment": {
                    "vp": True,
                    "tbi": idx in {1, 2},
                    "clim": idx <= 4,
                    "pmr": True,
                    "reseau": True,
                },
                "status": RoomStatus.DISPONIBLE,
                "responsible_role": UserRole.N1,
            }
        )

    td_floor2_caps = [30, 32, 34, 36, 38, 40]
    td_floor2_max = [35, 38, 40, 42, 44, 45]
    for idx in range(1, 7):
        rooms.append(
            {
                "code": f"A-TD-20{idx}",
                "name": f"Salle TD A-20{idx}",
                "building_code": "BLOC-A",
                "floor_level": 2,
                "space_type": RoomSpaceType.TD,
                "nominal_capacity": td_floor2_caps[idx - 1],
                "max_capacity": td_floor2_max[idx - 1],
                "equipment": {
                    "vp": idx % 2 == 1,
                    "tbi": False,
                    "clim": idx <= 3,
                    "pmr": False,
                    "reseau": True,
                },
                "status": (
                    RoomStatus.MAINTENANCE if idx == 6 else RoomStatus.DISPONIBLE
                ),
                "responsible_role": UserRole.N1,
            }
        )

    for floor in (1, 2):
        for idx in range(1, 5):
            rooms.append(
                {
                    "code": f"B-TP-{floor}0{idx}",
                    "name": f"Salle TP B-{floor}0{idx}",
                    "building_code": "BLOC-B",
                    "floor_level": floor,
                    "space_type": RoomSpaceType.TP,
                    "nominal_capacity": 20 + idx * 2,
                    "max_capacity": 24 + idx * 2 + (3 if idx == 4 else 0),
                    "equipment": {
                        "vp": True,
                        "tbi": floor == 1 and idx == 1,
                        "clim": True,
                        "pmr": floor == 1 and idx <= 2,
                        "reseau": True,
                    },
                    "status": (
                        RoomStatus.MAINTENANCE
                        if (floor == 2 and idx == 4)
                        else RoomStatus.DISPONIBLE
                    ),
                    "responsible_role": UserRole.N4,
                }
            )

    for idx in range(1, 7):
        rooms.append(
            {
                "code": f"B-LABO-0{idx}",
                "name": f"Laboratoire Pédagogique {idx}",
                "building_code": "BLOC-B",
                "floor_level": 0 if idx <= 3 else 1,
                "space_type": RoomSpaceType.LABO_PEDAGOGIQUE,
                "nominal_capacity": 15 + (idx - 1) * 2,
                "max_capacity": 15 + (idx - 1) * 3,
                "equipment": {
                    "vp": True,
                    "tbi": idx == 1,
                    "clim": True,
                    "pmr": idx <= 2,
                    "reseau": True,
                },
                "status": RoomStatus.DISPONIBLE,
                "responsible_role": UserRole.N4,
            }
        )

    reunion_specs = [
        ("A-REU-01", "Salle de Réunion A-01", "BLOC-A", 0, 20, 25, False),
        ("A-REU-02", "Salle de Réunion A-02", "BLOC-A", 1, 25, 30, True),
        ("C-REU-01", "Salle Conseil C-01", "BLOC-C", 1, 40, 45, True),
        ("C-REU-02", "Salle Conseil C-02", "BLOC-C", 1, 45, 50, True),
    ]
    for code, name, bldg, floor, nom, max_c, pmr in reunion_specs:
        rooms.append(
            {
                "code": code,
                "name": name,
                "building_code": bldg,
                "floor_level": floor,
                "space_type": RoomSpaceType.REUNION,
                "nominal_capacity": nom,
                "max_capacity": max_c,
                "equipment": {
                    "vp": True,
                    "tbi": bldg == "BLOC-C",
                    "clim": True,
                    "pmr": pmr,
                    "reseau": True,
                },
                "status": RoomStatus.DISPONIBLE,
                "responsible_role": UserRole.N2 if bldg == "BLOC-C" else UserRole.N1,
            }
        )

    for idx, (nom, max_c) in enumerate([(40, 45), (50, 60)], start=1):
        rooms.append(
            {
                "code": f"C-VISIO-0{idx}",
                "name": f"Salle Visioconférence {idx}",
                "building_code": "BLOC-C",
                "floor_level": 2,
                "space_type": RoomSpaceType.VISIOCONFERENCE,
                "nominal_capacity": nom,
                "max_capacity": max_c,
                "equipment": {
                    "vp": True,
                    "tbi": True,
                    "clim": True,
                    "pmr": True,
                    "reseau": True,
                },
                "status": RoomStatus.DISPONIBLE,
                "responsible_role": UserRole.N2,
            }
        )

    for idx, (nom, max_c) in enumerate([(70, 80), (130, 150)], start=1):
        rooms.append(
            {
                "code": f"C-SPORT-0{idx}",
                "name": f"Espace Sportif Couvert {idx}",
                "building_code": "BLOC-C",
                "floor_level": 0,
                "space_type": RoomSpaceType.ESPACE_SPORTIF,
                "nominal_capacity": nom,
                "max_capacity": max_c,
                "equipment": {
                    "vp": False,
                    "tbi": False,
                    "clim": idx == 1,
                    "pmr": True,
                    "reseau": True,
                },
                "status": RoomStatus.DISPONIBLE,
                "responsible_role": UserRole.A3,
            }
        )

    return rooms


async def _upsert_rooms(
    session: AsyncSession,
    units_by_code: dict[str, PropertyUnit],
    users_by_role: dict[UserRole, User],
) -> dict[str, Room]:
    rooms_by_code: dict[str, Room] = {}
    for item in _build_rooms_spec():
        building_id = units_by_code[item["building_code"]].id
        responsible_id = users_by_role[item["responsible_role"]].id
        stmt = (
            pg_insert(Room)
            .values(
                code=item["code"],
                name=item["name"],
                unit_id=building_id,
                building_id=building_id,
                floor_level=item["floor_level"],
                space_type=item["space_type"],
                nominal_capacity=item["nominal_capacity"],
                max_capacity=item["max_capacity"],
                equipment=item["equipment"],
                responsible_user_id=responsible_id,
                status=item["status"],
            )
            .on_conflict_do_update(
                index_elements=[Room.code],
                set_={
                    "name": item["name"],
                    "unit_id": building_id,
                    "building_id": building_id,
                    "floor_level": item["floor_level"],
                    "space_type": item["space_type"],
                    "nominal_capacity": item["nominal_capacity"],
                    "max_capacity": item["max_capacity"],
                    "equipment": item["equipment"],
                    "responsible_user_id": responsible_id,
                    "status": item["status"],
                },
            )
            .returning(Room)
        )
        result = await session.execute(stmt)
        rooms_by_code[item["code"]] = result.scalar_one()

    return rooms_by_code


async def _upsert_priority_rules(
    session: AsyncSession, users_by_role: dict[UserRole, User]
) -> None:
    n3_id = users_by_role[UserRole.N3].id
    rules_spec: list[tuple[ReservationUsageType, int, bool]] = [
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
                updated_by=n3_id,
            )
            .on_conflict_do_update(
                index_elements=[PriorityRule.usage_type],
                set_={
                    "rank": rank,
                    "auto_approve": auto_approve,
                    "updated_by": n3_id,
                },
            )
        )
        await session.execute(stmt)


def _current_week_monday_algiers() -> datetime:
    now_local = datetime.now(ALGIERS_TZ)
    monday = (now_local - timedelta(days=now_local.weekday())).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return monday


async def _upsert_reservations(
    session: AsyncSession,
    rooms_by_code: dict[str, Room],
    users_by_role: dict[UserRole, User],
) -> None:
    week0_monday = _current_week_monday_algiers()
    slot_hours = [(8, 10), (10, 12), (13, 15), (15, 17)]
    occupied_slots: set[tuple[str, int, int]] = set()
    entries: list[dict[str, Any]] = []

    def add_entry(
        *,
        seq: int,
        room_code: str,
        day_offset: int,
        slot_idx: int,
        usage_type: ReservationUsageType,
        priority_rank: int,
        requester_role: UserRole,
        source: ReservationSource,
        motif: str,
        headcount: int,
        required_equipment: dict[str, bool],
    ) -> None:
        occupied_slots.add((room_code, day_offset, slot_idx))
        start_h, end_h = slot_hours[slot_idx]
        start_time = (week0_monday + timedelta(days=day_offset)).replace(
            hour=start_h
        )
        end_time = (week0_monday + timedelta(days=day_offset)).replace(
            hour=end_h
        )
        entries.append(
            {
                "idempotency_key": f"SEED-RES-{seq:03d}",
                "room_id": rooms_by_code[room_code].id,
                "requester_id": users_by_role[requester_role].id,
                "start_time": start_time,
                "end_time": end_time,
                "motif": motif,
                "usage_type": usage_type,
                "priority_rank": priority_rank,
                "headcount": headcount,
                "required_equipment": required_equipment,
                "status": ReservationStatus.CONFIRMEE,
                "source": source,
                "validated_by": users_by_role[UserRole.N2].id,
            }
        )

    seq = 1
    for day_offset in (1, 2, 3, 8, 9, 10):
        add_entry(
            seq=seq,
            room_code="A-TD-101",
            day_offset=day_offset,
            slot_idx=1,
            usage_type=ReservationUsageType.REUNION,
            priority_rank=4,
            requester_role=UserRole.A2,
            source=ReservationSource.UI,
            motif="Réunion pédagogique commission TD",
            headcount=38,
            required_equipment={"vp": True, "pmr": True},
        )
        seq += 1

    for day_offset in (2, 9):
        add_entry(
            seq=seq,
            room_code="C-REU-01",
            day_offset=day_offset,
            slot_idx=1,
            usage_type=ReservationUsageType.REUNION,
            priority_rank=4,
            requester_role=UserRole.N1,
            source=ReservationSource.UI,
            motif="Réunion coordination département",
            headcount=36,
            required_equipment={"vp": True, "pmr": True},
        )
        seq += 1

    for room_code in ("C-AMPHI-01", "C-AMPHI-02"):
        for day_offset in (0, 1, 2, 7, 8, 9):
            add_entry(
                seq=seq,
                room_code=room_code,
                day_offset=day_offset,
                slot_idx=0,
                usage_type=ReservationUsageType.EXAMEN,
                priority_rank=2,
                requester_role=UserRole.N2,
                source=ReservationSource.R2,
                motif="Examen semestriel Faculté de Technologie",
                headcount=140,
                required_equipment={"vp": True, "pmr": True},
            )
            seq += 1

    peer_free_rooms_at_slot1 = {
        "A-TD-102",
        "A-TD-103",
        "C-REU-02",
        "C-VISIO-01",
    }

    available_rooms = [
        room
        for room in rooms_by_code.values()
        if room.status == RoomStatus.DISPONIBLE
    ]

    remaining_quotas: list[
        tuple[ReservationUsageType, int, UserRole, ReservationSource, str, int]
    ] = (
        [
            (
                ReservationUsageType.COURS_REGULIER,
                1,
                UserRole.A2,
                ReservationSource.R2,
                "Cours magistral / TD programmé EDT",
                85,
            ),
            (
                ReservationUsageType.EXAMEN,
                2,
                UserRole.N2,
                ReservationSource.R2,
                "Épreuve de rattrapage / contrôle continu",
                8,
            ),
            (
                ReservationUsageType.EVENEMENT,
                3,
                UserRole.N3,
                ReservationSource.R6,
                "Séminaire scientifique PUI-UBMA",
                12,
            ),
            (
                ReservationUsageType.REUNION,
                4,
                UserRole.N1,
                ReservationSource.UI,
                "Réunion équipe pédagogique",
                10,
            ),
            (
                ReservationUsageType.USAGE_LIBRE,
                5,
                UserRole.A1,
                ReservationSource.UI,
                "Révision libre club étudiant",
                15,
            ),
        ]
    )

    quota_queue: list[
        tuple[ReservationUsageType, int, UserRole, ReservationSource, str]
    ] = []
    for usage, rank, role, src, motif, count in remaining_quotas:
        for _ in range(count):
            quota_queue.append((usage, rank, role, src, motif))

    day_candidates = [0, 1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12]
    queue_idx = 0

    for day_offset in day_candidates:
        for slot_idx in range(4):
            for room in available_rooms:
                if queue_idx >= len(quota_queue):
                    break
                if slot_idx == 1 and room.code in peer_free_rooms_at_slot1:
                    continue
                if (room.code, day_offset, slot_idx) in occupied_slots:
                    continue

                usage, rank, role, src, motif = quota_queue[queue_idx]
                if (
                    usage == ReservationUsageType.EVENEMENT
                    and room.max_capacity < 45
                ):
                    continue
                if (
                    usage == ReservationUsageType.USAGE_LIBRE
                    and room.space_type == RoomSpaceType.LABO_PEDAGOGIQUE
                ):
                    continue

                add_entry(
                    seq=seq,
                    room_code=room.code,
                    day_offset=day_offset,
                    slot_idx=slot_idx,
                    usage_type=usage,
                    priority_rank=rank,
                    requester_role=role,
                    source=src,
                    motif=motif,
                    headcount=max(10, min(room.nominal_capacity, 40)),
                    required_equipment={"vp": bool(room.equipment.get("vp"))},
                )
                seq += 1
                queue_idx += 1
            if queue_idx >= len(quota_queue):
                break
        if queue_idx >= len(quota_queue):
            break

    for item in entries:
        stmt = (
            pg_insert(Reservation)
            .values(**item)
            .on_conflict_do_update(
                index_elements=[Reservation.idempotency_key],
                index_where=Reservation.idempotency_key.isnot(None),
                set_={
                    "room_id": item["room_id"],
                    "requester_id": item["requester_id"],
                    "start_time": item["start_time"],
                    "end_time": item["end_time"],
                    "motif": item["motif"],
                    "usage_type": item["usage_type"],
                    "priority_rank": item["priority_rank"],
                    "headcount": item["headcount"],
                    "required_equipment": item["required_equipment"],
                    "status": item["status"],
                    "source": item["source"],
                    "validated_by": item["validated_by"],
                },
            )
        )
        await session.execute(stmt)


async def _upsert_maintenance_tickets(
    session: AsyncSession,
    rooms_by_code: dict[str, Room],
    users_by_role: dict[UserRole, User],
) -> None:
    now_local = datetime.now(ALGIERS_TZ)
    tickets_spec: list[dict[str, Any]] = [
        {
            "ticket_number": "MNT-UBMA-0001",
            "room_code": "C-AMPHI-01",
            "reporter_role": UserRole.A2,
            "description": "Vidéoprojecteur principal hors service avant examen.",
            "urgency": MaintenanceUrgency.CRITIQUE,
            "status": MaintenanceStatus.DECLARE,
            "progress_pct": 0,
            "provider_type": MaintenanceProviderType.INTERNE,
            "provider_name": None,
            "quote_amount": None,
            "final_cost": None,
            "r7_budget_status": R7BudgetStatus.PENDING,
            "exam_escalation_flag": True,
            "scheduled_start": None,
            "scheduled_end": None,
        },
        {
            "ticket_number": "MNT-UBMA-0002",
            "room_code": "A-TD-103",
            "reporter_role": UserRole.A1,
            "description": "Deux néons scintillants au fond de la salle.",
            "urgency": MaintenanceUrgency.BASSE,
            "status": MaintenanceStatus.DECLARE,
            "progress_pct": 0,
            "provider_type": MaintenanceProviderType.INTERNE,
            "provider_name": None,
            "quote_amount": None,
            "final_cost": None,
            "r7_budget_status": R7BudgetStatus.PENDING,
            "exam_escalation_flag": False,
            "scheduled_start": None,
            "scheduled_end": None,
        },
        {
            "ticket_number": "MNT-UBMA-0003",
            "room_code": "C-AMPHI-03",
            "reporter_role": UserRole.A3,
            "description": "Remplacement compresseur climatisation centrale.",
            "urgency": MaintenanceUrgency.HAUTE,
            "status": MaintenanceStatus.PLANIFIE,
            "progress_pct": 20,
            "provider_type": MaintenanceProviderType.EXTERNE,
            "provider_name": "SARL Annaba Froid Industriel",
            "quote_amount": Decimal("145000.00"),
            "final_cost": None,
            "r7_budget_status": R7BudgetStatus.APPROVED,
            "exam_escalation_flag": False,
            "scheduled_start": now_local + timedelta(days=2),
            "scheduled_end": now_local + timedelta(days=2, hours=4),
        },
        {
            "ticket_number": "MNT-UBMA-0004",
            "room_code": "B-LABO-02",
            "reporter_role": UserRole.N4,
            "description": "Calibration alimentation stabilisée paillasse 3.",
            "urgency": MaintenanceUrgency.MOYENNE,
            "status": MaintenanceStatus.PLANIFIE,
            "progress_pct": 25,
            "provider_type": MaintenanceProviderType.INTERNE,
            "provider_name": "Atelier Technique UBMA",
            "quote_amount": Decimal("38000.00"),
            "final_cost": None,
            "r7_budget_status": R7BudgetStatus.APPROVED,
            "exam_escalation_flag": False,
            "scheduled_start": now_local + timedelta(days=3),
            "scheduled_end": now_local + timedelta(days=3, hours=3),
        },
        {
            "ticket_number": "MNT-UBMA-0005",
            "room_code": "A-TD-206",
            "reporter_role": UserRole.A3,
            "description": "Réfection tableau électrique et prises murales.",
            "urgency": MaintenanceUrgency.HAUTE,
            "status": MaintenanceStatus.EN_COURS,
            "progress_pct": 60,
            "provider_type": MaintenanceProviderType.EXTERNE,
            "provider_name": "EURL Seybouse Énergie",
            "quote_amount": Decimal("210000.00"),
            "final_cost": None,
            "r7_budget_status": R7BudgetStatus.APPROVED,
            "exam_escalation_flag": False,
            "scheduled_start": now_local - timedelta(hours=3),
            "scheduled_end": now_local + timedelta(days=1),
        },
        {
            "ticket_number": "MNT-UBMA-0006",
            "room_code": "B-TP-204",
            "reporter_role": UserRole.A3,
            "description": "Remplacement switch réseau 48 ports et câblage RJ45.",
            "urgency": MaintenanceUrgency.HAUTE,
            "status": MaintenanceStatus.EN_COURS,
            "progress_pct": 55,
            "provider_type": MaintenanceProviderType.INTERNE,
            "provider_name": "Service Réseau CRI",
            "quote_amount": Decimal("65000.00"),
            "final_cost": None,
            "r7_budget_status": R7BudgetStatus.APPROVED,
            "exam_escalation_flag": False,
            "scheduled_start": now_local - timedelta(hours=5),
            "scheduled_end": now_local + timedelta(days=1),
        },
        {
            "ticket_number": "MNT-UBMA-0007",
            "room_code": "A-TD-201",
            "reporter_role": UserRole.A2,
            "description": "Serrure porte principale réparée et graissée.",
            "urgency": MaintenanceUrgency.MOYENNE,
            "status": MaintenanceStatus.RESOLU,
            "progress_pct": 100,
            "provider_type": MaintenanceProviderType.INTERNE,
            "provider_name": "Atelier Menuiserie UBMA",
            "quote_amount": Decimal("28000.00"),
            "final_cost": Decimal("26500.00"),
            "r7_budget_status": R7BudgetStatus.APPROVED,
            "exam_escalation_flag": False,
            "scheduled_start": now_local - timedelta(days=2),
            "scheduled_end": now_local - timedelta(days=2) + timedelta(hours=2),
        },
        {
            "ticket_number": "MNT-UBMA-0008",
            "room_code": "C-VISIO-01",
            "reporter_role": UserRole.N2,
            "description": "Mise à jour firmware caméra PTZ et micro plafond.",
            "urgency": MaintenanceUrgency.HAUTE,
            "status": MaintenanceStatus.RESOLU,
            "progress_pct": 100,
            "provider_type": MaintenanceProviderType.EXTERNE,
            "provider_name": "Maghreb Audiovisuel",
            "quote_amount": Decimal("95000.00"),
            "final_cost": Decimal("92000.00"),
            "r7_budget_status": R7BudgetStatus.APPROVED,
            "exam_escalation_flag": False,
            "scheduled_start": now_local - timedelta(days=3),
            "scheduled_end": now_local - timedelta(days=3) + timedelta(hours=3),
        },
        {
            "ticket_number": "MNT-UBMA-0009",
            "room_code": "B-TP-101",
            "reporter_role": UserRole.N1,
            "description": "Remplacement lampe vidéoprojecteur et nettoyage filtre.",
            "urgency": MaintenanceUrgency.MOYENNE,
            "status": MaintenanceStatus.CLOTURE,
            "progress_pct": 100,
            "provider_type": MaintenanceProviderType.INTERNE,
            "provider_name": "Atelier Technique UBMA",
            "quote_amount": Decimal("19000.00"),
            "final_cost": Decimal("19000.00"),
            "r7_budget_status": R7BudgetStatus.APPROVED,
            "exam_escalation_flag": False,
            "scheduled_start": now_local - timedelta(days=5),
            "scheduled_end": now_local - timedelta(days=5) + timedelta(hours=2),
        },
        {
            "ticket_number": "MNT-UBMA-0010",
            "room_code": "C-SPORT-02",
            "reporter_role": UserRole.A3,
            "description": "Demande d'extension éclairage LED façade extérieure.",
            "urgency": MaintenanceUrgency.BASSE,
            "status": MaintenanceStatus.CLOTURE,
            "progress_pct": 100,
            "provider_type": MaintenanceProviderType.EXTERNE,
            "provider_name": "Entreprise Lumière Est",
            "quote_amount": Decimal("320000.00"),
            "final_cost": None,
            "r7_budget_status": R7BudgetStatus.REJECTED,
            "exam_escalation_flag": False,
            "scheduled_start": None,
            "scheduled_end": None,
        },
    ]

    for item in tickets_spec:
        room_id = rooms_by_code[item["room_code"]].id
        reporter_id = users_by_role[item["reporter_role"]].id
        stmt = (
            pg_insert(MaintenanceTicket)
            .values(
                ticket_number=item["ticket_number"],
                room_id=room_id,
                reporter_id=reporter_id,
                description=item["description"],
                photos=[],
                urgency=item["urgency"],
                status=item["status"],
                progress_pct=item["progress_pct"],
                provider_type=item["provider_type"],
                provider_name=item["provider_name"],
                quote_amount=item["quote_amount"],
                final_cost=item["final_cost"],
                r7_budget_status=item["r7_budget_status"],
                scheduled_start=item["scheduled_start"],
                scheduled_end=item["scheduled_end"],
                exam_escalation_flag=item["exam_escalation_flag"],
            )
            .on_conflict_do_update(
                index_elements=[MaintenanceTicket.ticket_number],
                set_={
                    "room_id": room_id,
                    "reporter_id": reporter_id,
                    "description": item["description"],
                    "urgency": item["urgency"],
                    "status": item["status"],
                    "progress_pct": item["progress_pct"],
                    "provider_type": item["provider_type"],
                    "provider_name": item["provider_name"],
                    "quote_amount": item["quote_amount"],
                    "final_cost": item["final_cost"],
                    "r7_budget_status": item["r7_budget_status"],
                    "scheduled_start": item["scheduled_start"],
                    "scheduled_end": item["scheduled_end"],
                    "exam_escalation_flag": item["exam_escalation_flag"],
                },
            )
        )
        await session.execute(stmt)


async def seed_database() -> None:
    async with async_session_factory() as session:
        units_by_code = await _upsert_property_units(session)
        users_by_role = await _upsert_demo_users(session, units_by_code)
        rooms_by_code = await _upsert_rooms(
            session, units_by_code, users_by_role
        )
        await _upsert_priority_rules(session, users_by_role)
        await _upsert_reservations(session, rooms_by_code, users_by_role)
        await _upsert_maintenance_tickets(
            session, rooms_by_code, users_by_role
        )
        await session.commit()

        user_count = len((await session.execute(select(User))).scalars().all())
        room_count = len((await session.execute(select(Room))).scalars().all())
        res_count = len(
            (await session.execute(select(Reservation))).scalars().all()
        )
        ticket_count = len(
            (await session.execute(select(MaintenanceTicket))).scalars().all()
        )
        print(
            f"Seeded UBMA R13: users={user_count}, rooms={room_count}, reservations={res_count}, tickets={ticket_count}"
        )


async def main() -> None:
    try:
        await seed_database()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
