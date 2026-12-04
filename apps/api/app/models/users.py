import uuid
from datetime import datetime
from typing import Optional
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base
from app.models.enums import (
    ReservationUsageType,
    UserRole,
    UserSubRole,
    reservation_usage_type_enum,
    user_role_enum,
    user_sub_role_enum,
)


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(user_role_enum, nullable=False)
    sub_role: Mapped[Optional[UserSubRole]] = mapped_column(
        user_sub_role_enum,
        nullable=True,
    )
    unit_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("property_units.id", ondelete="SET NULL"),
        nullable=True,
    )
    department_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("property_units.id", ondelete="SET NULL"),
        nullable=True,
    )
    faculty_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("property_units.id", ondelete="SET NULL"),
        nullable=True,
    )
    totp_secret: Mapped[Optional[str]] = mapped_column(
        String(64),
        nullable=True,
    )
    totp_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("true"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    unit: Mapped[Optional["PropertyUnit"]] = relationship(
        "PropertyUnit",
        foreign_keys=[unit_id],
        back_populates="users",
    )
    responsible_rooms: Mapped[list["Room"]] = relationship(
        "Room",
        foreign_keys="Room.responsible_user_id",
        back_populates="responsible_user",
    )
    requested_reservations: Mapped[list["Reservation"]] = relationship(
        "Reservation",
        foreign_keys="Reservation.requester_id",
        back_populates="requester",
    )
    validated_reservations: Mapped[list["Reservation"]] = relationship(
        "Reservation",
        foreign_keys="Reservation.validated_by",
        back_populates="validator",
    )
    reported_tickets: Mapped[list["MaintenanceTicket"]] = relationship(
        "MaintenanceTicket",
        back_populates="reporter",
    )
    notifications: Mapped[list["Notification"]] = relationship(
        "Notification",
        back_populates="user",
    )

    __table_args__ = (
        Index("idx_users_unit_id", "unit_id"),
        Index("idx_users_department_id", "department_id"),
        Index("idx_users_faculty_id", "faculty_id"),
        Index("idx_users_role_sub_role", "role", "sub_role"),
    )


class PriorityRule(Base):
    __tablename__ = "priority_rules"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    usage_type: Mapped[ReservationUsageType] = mapped_column(
        reservation_usage_type_enum,
        nullable=False,
        unique=True,
    )
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    auto_approve: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    updater: Mapped[Optional["User"]] = relationship("User")

    __table_args__ = (
        CheckConstraint(
            "rank BETWEEN 1 AND 5",
            name="chk_priority_rules_rank_range",
        ),
    )
