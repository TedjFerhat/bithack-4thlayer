import uuid
from decimal import Decimal
from typing import Any, Optional
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base
from app.models.enums import (
    PropertyUnitType,
    RoomOwnerScope,
    RoomSpaceType,
    RoomStatus,
    property_unit_type_enum,
    room_owner_scope_enum,
    room_space_type_enum,
    room_status_enum,
)


class PropertyUnit(Base):
    __tablename__ = "property_units"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    parent_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("property_units.id", ondelete="RESTRICT"),
        nullable=True,
    )
    type: Mapped[PropertyUnitType] = mapped_column(
        property_unit_type_enum,
        nullable=False,
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    surface_m2: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(10, 2), nullable=True
    )
    construction_year: Mapped[Optional[int]] = mapped_column(
        SmallInteger, nullable=True
    )
    condition_state: Mapped[Optional[str]] = mapped_column(
        String(32), nullable=True
    )
    estimated_value: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(15, 2), nullable=True
    )
    plan_file_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    opening_hours: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text(
            '\'{"sun": {"open": "07:30", "close": "18:30"}, '
            '"mon": {"open": "07:30", "close": "18:30"}, '
            '"tue": {"open": "07:30", "close": "18:30"}, '
            '"wed": {"open": "07:30", "close": "18:30"}, '
            '"thu": {"open": "07:30", "close": "18:30"}, '
            '"fri": null, "sat": null, '
            '"ramadan_override": {"open": "08:30", "close": "16:30"}}\'::jsonb'
        ),
    )
    is_map_anchor: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )

    parent: Mapped[Optional["PropertyUnit"]] = relationship(
        "PropertyUnit",
        remote_side=[id],
        back_populates="children",
    )
    children: Mapped[list["PropertyUnit"]] = relationship(
        "PropertyUnit",
        back_populates="parent",
    )
    users: Mapped[list["User"]] = relationship(
        "User",
        foreign_keys="User.unit_id",
        back_populates="unit",
    )
    unit_rooms: Mapped[list["Room"]] = relationship(
        "Room",
        foreign_keys="Room.unit_id",
        back_populates="unit",
    )
    building_rooms: Mapped[list["Room"]] = relationship(
        "Room",
        foreign_keys="Room.building_id",
        back_populates="building",
    )

    __table_args__ = (
        CheckConstraint(
            "parent_id IS DISTINCT FROM id",
            name="chk_property_units_no_self_parent",
        ),
        CheckConstraint(
            "surface_m2 IS NULL OR surface_m2 >= 0",
            name="chk_property_units_surface_non_negative",
        ),
        CheckConstraint(
            "construction_year IS NULL OR (construction_year BETWEEN 1850 AND 2100)",
            name="chk_property_units_year_valid",
        ),
        CheckConstraint(
            "estimated_value IS NULL OR estimated_value >= 0",
            name="chk_property_units_value_non_negative",
        ),
        Index("idx_property_units_parent_id", "parent_id"),
        Index("idx_property_units_type", "type"),
    )


class Room(Base):
    __tablename__ = "rooms"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    unit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("property_units.id", ondelete="RESTRICT"),
        nullable=False,
    )
    building_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("property_units.id", ondelete="RESTRICT"),
        nullable=False,
    )
    floor_level: Mapped[int] = mapped_column(
        SmallInteger,
        nullable=False,
        server_default=text("0"),
    )
    space_type: Mapped[RoomSpaceType] = mapped_column(
        room_space_type_enum,
        nullable=False,
    )
    nominal_capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    max_capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    exam_capacity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("1"),
    )
    owner_scope: Mapped[RoomOwnerScope] = mapped_column(
        room_owner_scope_enum,
        nullable=False,
        server_default=text("'faculte'"),
    )
    equipment: Mapped[dict[str, bool]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text(
            '\'{"vp": false, "tbi": false, "clim": false, "pmr": false, "reseau": false}\'::jsonb'
        ),
    )
    responsible_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[RoomStatus] = mapped_column(
        room_status_enum,
        nullable=False,
        server_default=text("'disponible'"),
    )
    qr_passport_token: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
        unique=True,
        server_default=text("gen_random_uuid()"),
    )

    unit: Mapped["PropertyUnit"] = relationship(
        "PropertyUnit",
        foreign_keys=[unit_id],
        back_populates="unit_rooms",
    )
    building: Mapped["PropertyUnit"] = relationship(
        "PropertyUnit",
        foreign_keys=[building_id],
        back_populates="building_rooms",
    )
    responsible_user: Mapped[Optional["User"]] = relationship(
        "User",
        foreign_keys=[responsible_user_id],
        back_populates="responsible_rooms",
    )
    reservations: Mapped[list["Reservation"]] = relationship(
        "Reservation",
        back_populates="room",
    )
    maintenance_tickets: Mapped[list["MaintenanceTicket"]] = relationship(
        "MaintenanceTicket",
        back_populates="room",
    )

    __table_args__ = (
        CheckConstraint(
            "nominal_capacity > 0 AND max_capacity >= nominal_capacity",
            name="chk_rooms_capacity_valid",
        ),
        CheckConstraint(
            "exam_capacity > 0 AND exam_capacity <= max_capacity",
            name="chk_rooms_exam_capacity_valid",
        ),
        Index("idx_rooms_owner_scope", "owner_scope", "status"),
        CheckConstraint(
            "jsonb_typeof(equipment) = 'object' "
            "AND jsonb_typeof(equipment->'vp') = 'boolean' "
            "AND jsonb_typeof(equipment->'tbi') = 'boolean' "
            "AND jsonb_typeof(equipment->'clim') = 'boolean' "
            "AND jsonb_typeof(equipment->'pmr') = 'boolean' "
            "AND jsonb_typeof(equipment->'reseau') = 'boolean'",
            name="chk_rooms_equipment_flags",
        ),
        Index("idx_rooms_equipment_gin", "equipment", postgresql_using="gin"),
        Index(
            "idx_rooms_catalog_filter",
            "building_id",
            "space_type",
            "max_capacity",
            "status",
        ),
        Index(
            "idx_rooms_available_capacity",
            "space_type",
            "max_capacity",
            postgresql_where=text("status = 'disponible'"),
        ),
        Index("idx_rooms_unit_id", "unit_id"),
        Index("idx_rooms_responsible_user_id", "responsible_user_id"),
    )
