import uuid
from datetime import date, datetime
from typing import Any, Optional
from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base
from app.models.enums import (
    AcademicEventType,
    AttributionStatus,
    academic_event_type_enum,
    attribution_status_enum,
)


class RoomAttribution(Base):
    __tablename__ = "room_attributions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    room_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("rooms.id", ondelete="CASCADE"),
        nullable=False,
    )
    semester: Mapped[str] = mapped_column(String(16), nullable=False)
    department_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("property_units.id", ondelete="SET NULL"),
        nullable=True,
    )
    shared_slots: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    status: Mapped[AttributionStatus] = mapped_column(
        attribution_status_enum,
        nullable=False,
        server_default=text("'brouillon'"),
    )
    attributed_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    published_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    room: Mapped["Room"] = relationship("Room")
    department: Mapped[Optional["PropertyUnit"]] = relationship("PropertyUnit")
    attributed_by: Mapped["User"] = relationship("User")

    __table_args__ = (
        CheckConstraint(
            "semester ~ '^[0-9]{4}-S[12]$'",
            name="chk_room_attributions_semester_format",
        ),
        UniqueConstraint(
            "room_id",
            "semester",
            name="uq_room_attributions_room_semester",
        ),
        Index(
            "idx_room_attributions_semester_dept",
            "semester",
            "department_id",
            "status",
        ),
    )


class AcademicCalendar(Base):
    __tablename__ = "academic_calendar"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    event_type: Mapped[AcademicEventType] = mapped_column(
        academic_event_type_enum,
        nullable=False,
    )
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        CheckConstraint(
            "end_date >= start_date",
            name="chk_academic_calendar_dates",
        ),
        Index(
            "idx_academic_calendar_range",
            "start_date",
            "end_date",
            "event_type",
        ),
    )
