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
    column,
    desc,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID, ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base
from app.models.enums import (
    ArbitrageStatus,
    ArbitrageTriggerType,
    ReservationSource,
    ReservationStatus,
    ReservationUsageStatus,
    ReservationUsageType,
    arbitrage_status_enum,
    arbitrage_trigger_type_enum,
    reservation_source_enum,
    reservation_status_enum,
    reservation_usage_status_enum,
    reservation_usage_type_enum,
)


class Reservation(Base):
    __tablename__ = "reservations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    room_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("rooms.id", ondelete="RESTRICT"),
        nullable=False,
    )
    requester_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    start_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    end_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    motif: Mapped[str] = mapped_column(Text, nullable=False)
    usage_type: Mapped[ReservationUsageType] = mapped_column(
        reservation_usage_type_enum,
        nullable=False,
    )
    priority_rank: Mapped[int] = mapped_column(Integer, nullable=False)
    headcount: Mapped[int] = mapped_column(Integer, nullable=False)
    required_equipment: Mapped[dict[str, bool]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    status: Mapped[ReservationStatus] = mapped_column(
        reservation_status_enum,
        nullable=False,
        server_default=text("'demandee'"),
    )
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    series_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
    )
    source: Mapped[ReservationSource] = mapped_column(
        reservation_source_enum,
        nullable=False,
        server_default=text("'UI'"),
    )
    attendance_opened: Mapped[Optional[bool]] = mapped_column(
        Boolean,
        nullable=True,
    )
    usage_status: Mapped[ReservationUsageStatus] = mapped_column(
        reservation_usage_status_enum,
        nullable=False,
        server_default=text("'inconnu'"),
    )
    activity_mode: Mapped[Optional[str]] = mapped_column(
        String(24),
        nullable=True,
    )
    override_calendar: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    reminder_48h_sent: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    idempotency_key: Mapped[Optional[str]] = mapped_column(
        String(128),
        nullable=True,
    )
    qr_access_token: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
        unique=True,
        server_default=text("gen_random_uuid()"),
    )
    validated_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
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

    room: Mapped["Room"] = relationship(
        "Room",
        back_populates="reservations",
    )
    requester: Mapped["User"] = relationship(
        "User",
        foreign_keys=[requester_id],
        back_populates="requested_reservations",
    )
    validator: Mapped[Optional["User"]] = relationship(
        "User",
        foreign_keys=[validated_by],
        back_populates="validated_reservations",
    )
    arbitrage_proposals: Mapped[list["ArbitrageProposal"]] = relationship(
        "ArbitrageProposal",
        back_populates="displaced_reservation",
    )

    __table_args__ = (
        CheckConstraint(
            "end_time > start_time",
            name="chk_reservations_time_window",
        ),
        CheckConstraint(
            "priority_rank BETWEEN 1 AND 5",
            name="chk_reservations_priority_rank",
        ),
        CheckConstraint(
            "headcount > 0",
            name="chk_reservations_headcount_positive",
        ),
        CheckConstraint(
            "jsonb_typeof(required_equipment) = 'object'",
            name="chk_reservations_required_equipment_object",
        ),
        ExcludeConstraint(
            ("room_id", "="),
            (
                func.tstzrange(
                    column("start_time"),
                    column("end_time"),
                    "[)",
                ),
                "&&",
            ),
            name="excl_reservations_confirmed_overlap",
            using="gist",
            where=text("status = 'confirmee'"),
        ),
        Index(
            "uq_reservations_idempotency_key",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        Index("idx_reservations_room_time", "room_id", "start_time", "end_time"),
        Index(
            "idx_reservations_calendar_window",
            "start_time",
            "end_time",
            "status",
        ),
        Index(
            "idx_reservations_exam_4h_lookup",
            "room_id",
            "start_time",
            postgresql_where=text(
                "status = 'confirmee' AND usage_type = 'examen'"
            ),
        ),
        Index(
            "idx_reservations_requester_created",
            "requester_id",
            desc("created_at"),
        ),
        Index(
            "idx_reservations_series_id",
            "series_id",
            postgresql_where=text("series_id IS NOT NULL"),
        ),
        Index(
            "idx_reservations_pending_queue",
            "priority_rank",
            "created_at",
            postgresql_where=text("status IN ('demandee', 'en_arbitrage')"),
        ),
        Index(
            "idx_reservations_usage_reporting",
            "status",
            "usage_status",
            "attendance_opened",
            "start_time",
        ),
    )


class ArbitrageProposal(Base):
    __tablename__ = "arbitrage_proposals"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    trigger_type: Mapped[ArbitrageTriggerType] = mapped_column(
        arbitrage_trigger_type_enum,
        nullable=False,
    )
    trigger_ref_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
    )
    displaced_reservation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("reservations.id", ondelete="CASCADE"),
        nullable=False,
    )
    proposed_room_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("rooms.id", ondelete="RESTRICT"),
        nullable=False,
    )
    proposed_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    proposed_end: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    ai_reasoning: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[ArbitrageStatus] = mapped_column(
        arbitrage_status_enum,
        nullable=False,
        server_default=text("'pending'"),
    )
    resolved_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    displaced_reservation: Mapped["Reservation"] = relationship(
        "Reservation",
        back_populates="arbitrage_proposals",
    )
    proposed_room: Mapped["Room"] = relationship("Room")
    resolver: Mapped[Optional["User"]] = relationship("User")

    __table_args__ = (
        CheckConstraint(
            "proposed_end > proposed_start",
            name="chk_arbitrage_proposed_window",
        ),
        Index(
            "idx_arbitrage_proposals_pending",
            desc("created_at"),
            postgresql_where=text("status = 'pending'"),
        ),
        Index(
            "idx_arbitrage_proposals_displaced_id",
            "displaced_reservation_id",
        ),
        Index(
            "idx_arbitrage_proposals_trigger_ref",
            "trigger_type",
            "trigger_ref_id",
        ),
    )
