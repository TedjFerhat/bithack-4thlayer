import uuid
from datetime import date, datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.security import require_roles, write_audit_log
from app.db import get_db
from app.models import (
    InventoryCondition,
    InventoryItem,
    InventoryMovement,
    Room,
    User,
    UserRole,
)

router = APIRouter(
    prefix="/api/v1/inventory",
    tags=["M1 · Inventaire Physique R7 (SA-03)"],
)


class InventoryItemOut(BaseModel):
    id: uuid.UUID
    inventory_number: str
    designation: str
    category: str
    condition: InventoryCondition
    room_id: uuid.UUID
    room_code: str
    entry_date: date


class InventoryCreateRequest(BaseModel):
    inventory_number: str = Field(min_length=2, max_length=64)
    designation: str = Field(min_length=2, max_length=255)
    category: str = Field(default="mobilier", min_length=2, max_length=64)
    condition: InventoryCondition = InventoryCondition.BON
    room_id: uuid.UUID
    entry_date: date


class InventoryMoveRequest(BaseModel):
    to_room_id: uuid.UUID
    reason: str = Field(min_length=2, max_length=1000)


class InventoryMoveResponse(BaseModel):
    item: InventoryItemOut
    movement_id: uuid.UUID


class InventoryMovementOut(BaseModel):
    id: uuid.UUID
    item_id: uuid.UUID
    from_room_id: Optional[uuid.UUID] = None
    from_room_code: Optional[str] = None
    to_room_id: uuid.UUID
    to_room_code: str
    moved_by_id: uuid.UUID
    reason: str
    moved_at: datetime


@router.get("", response_model=list[InventoryItemOut])
async def list_inventory_items(
    room_id: Optional[uuid.UUID] = None,
    building_id: Optional[uuid.UUID] = None,
    condition: Optional[InventoryCondition] = None,
    q: Optional[str] = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(
        require_roles(
            UserRole.A2,
            UserRole.A3,
            UserRole.N1,
            UserRole.N2,
            UserRole.N3,
            UserRole.N4,
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> list[InventoryItemOut]:
    stmt = select(InventoryItem, Room).join(Room, InventoryItem.room_id == Room.id)
    conditions = []
    if room_id is not None:
        conditions.append(InventoryItem.room_id == room_id)
    if building_id is not None:
        conditions.append(Room.building_id == building_id)
    if condition is not None:
        conditions.append(InventoryItem.condition == condition)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        conditions.append(
            or_(
                InventoryItem.inventory_number.ilike(pattern),
                InventoryItem.designation.ilike(pattern),
                InventoryItem.category.ilike(pattern),
            )
        )
    if conditions:
        stmt = stmt.where(and_(*conditions))
    stmt = (
        stmt.order_by(InventoryItem.inventory_number.asc())
        .limit(limit)
        .offset(offset)
    )
    rows = (await db.execute(stmt)).all()
    return [
        InventoryItemOut(
            id=item.id,
            inventory_number=item.inventory_number,
            designation=item.designation,
            category=item.category,
            condition=item.condition,
            room_id=item.room_id,
            room_code=room.code,
            entry_date=item.entry_date,
        )
        for item, room in rows
    ]


@router.post(
    "",
    response_model=InventoryItemOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_inventory_item(
    body: InventoryCreateRequest,
    current_user: User = Depends(
        require_roles(UserRole.A3, UserRole.N1, UserRole.N2, UserRole.N3)
    ),
    db: AsyncSession = Depends(get_db),
) -> InventoryItemOut:
    existing = (
        await db.execute(
            select(InventoryItem.id).where(
                InventoryItem.inventory_number == body.inventory_number.strip()
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "INVENTORY_NUMBER_EXISTS",
                "message": "Ce numéro d'inventaire R7 existe déjà.",
            },
        )
    room = (
        await db.execute(select(Room).where(Room.id == body.room_id))
    ).scalar_one_or_none()
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ROOM_NOT_FOUND", "message": "Salle introuvable."},
        )

    item = InventoryItem(
        inventory_number=body.inventory_number.strip(),
        designation=body.designation.strip(),
        category=body.category.strip(),
        condition=body.condition,
        room_id=room.id,
        entry_date=body.entry_date,
    )
    db.add(item)
    await db.flush()

    db.add(
        InventoryMovement(
            item_id=item.id,
            from_room_id=None,
            to_room_id=room.id,
            moved_by_id=current_user.id,
            reason="Affectation initiale R7",
        )
    )
    await write_audit_log(
        db,
        actor_id=current_user.id,
        action="inventory.created",
        entity_type="inventory_item",
        entity_id=item.id,
        payload={
            "inventory_number": item.inventory_number,
            "room_code": room.code,
            "rule_code": "RG-15",
        },
    )
    await db.commit()
    await db.refresh(item)
    return InventoryItemOut(
        id=item.id,
        inventory_number=item.inventory_number,
        designation=item.designation,
        category=item.category,
        condition=item.condition,
        room_id=item.room_id,
        room_code=room.code,
        entry_date=item.entry_date,
    )


@router.post("/{item_id}/move", response_model=InventoryMoveResponse)
async def move_inventory_item(
    item_id: uuid.UUID,
    body: InventoryMoveRequest,
    current_user: User = Depends(
        require_roles(UserRole.A3, UserRole.N1, UserRole.N2, UserRole.N3)
    ),
    db: AsyncSession = Depends(get_db),
) -> InventoryMoveResponse:
    item = (
        await db.execute(
            select(InventoryItem)
            .where(InventoryItem.id == item_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "INVENTORY_ITEM_NOT_FOUND",
                "message": "Équipement R7 introuvable.",
            },
        )
    if item.room_id == body.to_room_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "SAME_ROOM_MOVE",
                "message": "La salle de destination doit être différente de la salle actuelle.",
            },
        )
    to_room = (
        await db.execute(select(Room).where(Room.id == body.to_room_id))
    ).scalar_one_or_none()
    if to_room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "TARGET_ROOM_NOT_FOUND",
                "message": "Salle de destination introuvable.",
            },
        )

    from_room_id = item.room_id
    item.room_id = to_room.id
    movement = InventoryMovement(
        item_id=item.id,
        from_room_id=from_room_id,
        to_room_id=to_room.id,
        moved_by_id=current_user.id,
        reason=body.reason.strip(),
    )
    db.add(movement)
    await db.flush()
    await write_audit_log(
        db,
        actor_id=current_user.id,
        action="inventory.moved",
        entity_type="inventory_item",
        entity_id=item.id,
        payload={
            "inventory_number": item.inventory_number,
            "from_room_id": str(from_room_id),
            "to_room_id": str(to_room.id),
            "to_room_code": to_room.code,
            "reason": movement.reason,
            "rule_code": "RG-15",
        },
    )
    await db.commit()
    await db.refresh(item)
    return InventoryMoveResponse(
        item=InventoryItemOut(
            id=item.id,
            inventory_number=item.inventory_number,
            designation=item.designation,
            category=item.category,
            condition=item.condition,
            room_id=item.room_id,
            room_code=to_room.code,
            entry_date=item.entry_date,
        ),
        movement_id=movement.id,
    )


@router.get("/{item_id}/movements", response_model=list[InventoryMovementOut])
async def list_inventory_movements(
    item_id: uuid.UUID,
    current_user: User = Depends(
        require_roles(
            UserRole.A3, UserRole.N1, UserRole.N2, UserRole.N3, UserRole.N4
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> list[InventoryMovementOut]:
    rooms_by_id = {
        r.id: r.code for r in (await db.execute(select(Room))).scalars().all()
    }
    rows = (
        (
            await db.execute(
                select(InventoryMovement)
                .where(InventoryMovement.item_id == item_id)
                .order_by(InventoryMovement.moved_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [
        InventoryMovementOut(
            id=m.id,
            item_id=m.item_id,
            from_room_id=m.from_room_id,
            from_room_code=rooms_by_id.get(m.from_room_id)
            if m.from_room_id
            else None,
            to_room_id=m.to_room_id,
            to_room_code=rooms_by_id.get(m.to_room_id, ""),
            moved_by_id=m.moved_by_id,
            reason=m.reason,
            moved_at=m.moved_at,
        )
        for m in rows
    ]
