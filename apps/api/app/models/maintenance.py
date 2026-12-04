import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base
from app.models.enums import (
    MaintenanceProviderType,
    MaintenanceStatus,
    MaintenanceUrgency,
    R7BudgetStatus,
    maintenance_provider_type_enum,
    maintenance_status_enum,
    maintenance_urgency_enum,
    r7_budget_status_enum,
)


class MaintenanceTicket(Base):
    __tablename__ = "maintenance_tickets"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    ticket_number: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        unique=True,
    )
    room_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("rooms.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reporter_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    photos: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    urgency: Mapped[MaintenanceUrgency] = mapped_column(
        maintenance_urgency_enum,
        nullable=False,
        server_default=text("'moyenne'"),
    )
    status: Mapped[MaintenanceStatus] = mapped_column(
        maintenance_status_enum,
        nullable=False,
        server_default=text("'declare'"),
    )
    progress_pct: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )
    provider_type: Mapped[MaintenanceProviderType] = mapped_column(
        maintenance_provider_type_enum,
        nullable=False,
        server_default=text("'interne'"),
    )
    provider_name: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
    )
    quote_amount: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(12, 2),
        nullable=True,
    )
    final_cost: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(12, 2),
        nullable=True,
    )
    r7_budget_status: Mapped[R7BudgetStatus] = mapped_column(
        r7_budget_status_enum,
        nullable=False,
        server_default=text("'pending'"),
    )
    scheduled_start: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    scheduled_end: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    ai_triage_result: Mapped[Optional[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=True,
    )
    exam_escalation_flag: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    inventory_item_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("inventory_items.id", ondelete="SET NULL"),
        nullable=True,
    )
    due_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    escalation_level: Mapped[int] = mapped_column(
        SmallInteger,
        nullable=False,
        server_default=text("0"),
    )
    is_blocking: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    is_recurring_alert: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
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

    room: Mapped["Room"] = relationship(
        "Room",
        back_populates="maintenance_tickets",
    )
    reporter: Mapped["User"] = relationship(
        "User",
        back_populates="reported_tickets",
    )

    __table_args__ = (
        CheckConstraint(
            "jsonb_typeof(photos) = 'array'",
            name="chk_maintenance_photos_array",
        ),
        CheckConstraint(
            "progress_pct BETWEEN 0 AND 100",
            name="chk_maintenance_progress_range",
        ),
        CheckConstraint(
            "quote_amount IS NULL OR quote_amount >= 0",
            name="chk_maintenance_quote_non_negative",
        ),
        CheckConstraint(
            "final_cost IS NULL OR final_cost >= 0",
            name="chk_maintenance_final_cost_non_negative",
        ),
        CheckConstraint(
            "scheduled_start IS NULL OR scheduled_end IS NULL OR scheduled_end > scheduled_start",
            name="chk_maintenance_schedule_window",
        ),
        CheckConstraint(
            "escalation_level BETWEEN 0 AND 2",
            name="chk_maintenance_escalation_level",
        ),
        Index(
            "idx_maintenance_tickets_room_status",
            "room_id",
            "status",
            "urgency",
        ),
        Index("idx_maintenance_tickets_reporter_id", "reporter_id"),
        Index(
            "idx_maintenance_overdue_scan",
            "status",
            "due_at",
            "escalation_level",
            postgresql_where=text("status NOT IN ('resolu', 'cloture')"),
        ),
        Index("idx_maintenance_room_created_30d", "room_id", "created_at"),
    )


class PreventiveContract(Base):
    __tablename__ = "preventive_contracts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    provider_name: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    frequency_days: Mapped[int] = mapped_column(Integer, nullable=False)
    covered_room_ids: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    last_check_date: Mapped[Optional[date]] = mapped_column(
        Date,
        nullable=True,
    )
    next_due_date: Mapped[date] = mapped_column(Date, nullable=False)

    __table_args__ = (
        CheckConstraint(
            "frequency_days > 0",
            name="chk_preventive_frequency_positive",
        ),
        CheckConstraint(
            "jsonb_typeof(covered_room_ids) = 'array'",
            name="chk_preventive_covered_rooms_array",
        ),
        Index("idx_preventive_contracts_next_due", "next_due_date"),
    )
