import uuid
from datetime import date, datetime
from typing import Optional
from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    desc,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base
from app.models.enums import InventoryCondition, inventory_condition_enum


class InventoryItem(Base):
    __tablename__ = "inventory_items"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    inventory_number: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        unique=True,
    )
    designation: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        server_default=text("'mobilier'"),
    )
    condition: Mapped[InventoryCondition] = mapped_column(
        inventory_condition_enum,
        nullable=False,
        server_default=text("'bon'"),
    )
    room_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("rooms.id", ondelete="RESTRICT"),
        nullable=False,
    )
    entry_date: Mapped[date] = mapped_column(Date, nullable=False)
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
    movements: Mapped[list["InventoryMovement"]] = relationship(
        "InventoryMovement",
        back_populates="item",
    )

    __table_args__ = (
        Index("idx_inventory_items_room_id", "room_id"),
        Index("idx_inventory_items_condition", "condition"),
    )


class InventoryMovement(Base):
    __tablename__ = "inventory_movements"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("inventory_items.id", ondelete="RESTRICT"),
        nullable=False,
    )
    from_room_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("rooms.id", ondelete="RESTRICT"),
        nullable=True,
    )
    to_room_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("rooms.id", ondelete="RESTRICT"),
        nullable=False,
    )
    moved_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    moved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    item: Mapped["InventoryItem"] = relationship(
        "InventoryItem",
        back_populates="movements",
    )
    from_room: Mapped[Optional["Room"]] = relationship(
        "Room",
        foreign_keys=[from_room_id],
    )
    to_room: Mapped["Room"] = relationship(
        "Room",
        foreign_keys=[to_room_id],
    )
    moved_by: Mapped["User"] = relationship("User")

    __table_args__ = (
        CheckConstraint(
            "from_room_id IS NULL OR from_room_id <> to_room_id",
            name="chk_inventory_movement_distinct_rooms",
        ),
        Index("idx_inventory_movements_item_moved_at", "item_id", desc("moved_at")),
    )
