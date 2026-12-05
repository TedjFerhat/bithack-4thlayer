import uuid
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.security import require_roles, write_audit_log
from app.db import get_db
from app.models import (
    AttributionStatus,
    PropertyUnit,
    Room,
    RoomAttribution,
    RoomOwnerScope,
    User,
    UserRole,
    UserSubRole,
)
from app.services.mailer import send_smtp_email
from app.services.notifications import create_user_notifications

router = APIRouter(
    prefix="/api/v1/attributions",
    tags=["M2 · Attribution Semestrielle des Salles (W1)"],
)


class SharedSlotIn(BaseModel):
    day: str = Field(pattern=r"^(sun|mon|tue|wed|thu)$")
    start: str = Field(pattern=r"^\d{2}:\d{2}$")
    end: str = Field(pattern=r"^\d{2}:\d{2}$")
    department_id: uuid.UUID


class AttributionItemOut(BaseModel):
    room_id: uuid.UUID
    room_code: str
    room_name: str
    building_id: uuid.UUID
    building_code: str
    building_name: str
    space_type: str
    nominal_capacity: int
    exam_capacity: int
    owner_scope: str
    semester: str
    attribution_id: Optional[uuid.UUID] = None
    department_id: Optional[uuid.UUID] = None
    department_name: Optional[str] = None
    shared_slots: list[dict] = Field(default_factory=list)
    status: str = "non_attribuee"
    published_at: Optional[datetime] = None


class CopyAttributionRequest(BaseModel):
    source_semester: str = Field(pattern=r"^\d{4}-S[12]$")
    target_semester: str = Field(pattern=r"^\d{4}-S[12]$")


class CopyAttributionResponse(BaseModel):
    copied_count: int
    semester: str


class UpdateAttributionRequest(BaseModel):
    semester: str = Field(pattern=r"^\d{4}-S[12]$")
    department_id: Optional[uuid.UUID] = None
    shared_slots: list[SharedSlotIn] = Field(default_factory=list)


class PublishAttributionRequest(BaseModel):
    semester: str = Field(pattern=r"^\d{4}-S[12]$")


class PublishAttributionResponse(BaseModel):
    published_count: int
    notified_n1_count: int


class BulkAttributionRequest(BaseModel):
    semester: str = Field(pattern=r"^\d{4}-S[12]$")
    room_ids: list[uuid.UUID] = Field(min_length=1)
    department_id: Optional[uuid.UUID] = None


class BulkAttributionResponse(BaseModel):
    updated_count: int
    semester: str
    department_id: Optional[uuid.UUID] = None
    notified_n1_count: int = 0


def _require_attribution_editor(actor: User) -> None:
    if actor.role in (UserRole.N2, UserRole.N3, UserRole.ADMIN):
        return
    if (
        actor.role == UserRole.A3
        and actor.sub_role == UserSubRole.GESTIONNAIRE_SALLES
    ):
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={
            "code": "ATTRIBUTION_EDIT_FORBIDDEN",
            "message": "Rôle A3 (gestionnaire_salles), N2, N3 ou ADMIN requis.",
        },
    )


@router.get("", response_model=list[AttributionItemOut])
async def list_attributions(
    semester: str = Query(default="2026-S1", pattern=r"^\d{4}-S[12]$"),
    building_id: Optional[uuid.UUID] = None,
    department_id: Optional[uuid.UUID] = None,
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
) -> list[AttributionItemOut]:
    units = {
        u.id: u
        for u in (await db.execute(select(PropertyUnit))).scalars().all()
    }
    rooms = list(
        (await db.execute(select(Room).order_by(Room.code.asc())))
        .scalars()
        .all()
    )
    attrs = {
        a.room_id: a
        for a in (
            await db.execute(
                select(RoomAttribution).where(
                    RoomAttribution.semester == semester
                )
            )
        )
        .scalars()
        .all()
    }

    results: list[AttributionItemOut] = []
    for room in rooms:
        if building_id is not None and room.building_id != building_id:
            continue
        attr = attrs.get(room.id)
        attr_dept_id = attr.department_id if attr else None
        if department_id is not None:
            dept_str = str(department_id)
            in_shared = bool(
                attr
                and any(
                    slot.get("department_id") == dept_str
                    for slot in (attr.shared_slots or [])
                )
            )
            if attr_dept_id != department_id and not in_shared:
                continue
        building = units.get(room.building_id)
        dept = units.get(attr_dept_id) if attr_dept_id else None
        results.append(
            AttributionItemOut(
                room_id=room.id,
                room_code=room.code,
                room_name=room.name,
                building_id=room.building_id,
                building_code=building.code if building else "",
                building_name=building.name if building else "",
                space_type=room.space_type.value,
                nominal_capacity=room.nominal_capacity,
                exam_capacity=room.exam_capacity,
                owner_scope=room.owner_scope.value,
                semester=semester,
                attribution_id=attr.id if attr else None,
                department_id=attr_dept_id,
                department_name=dept.name if dept else None,
                shared_slots=attr.shared_slots if attr else [],
                status=attr.status.value if attr else "non_attribuee",
                published_at=attr.published_at if attr else None,
            )
        )
    return results


@router.post("/copy", response_model=CopyAttributionResponse)
async def copy_previous_semester_attributions(
    body: CopyAttributionRequest,
    current_user: User = Depends(
        require_roles(UserRole.A3, UserRole.N2, UserRole.N3)
    ),
    db: AsyncSession = Depends(get_db),
) -> CopyAttributionResponse:
    _require_attribution_editor(current_user)
    source_rows = list(
        (
            await db.execute(
                select(RoomAttribution).where(
                    RoomAttribution.semester == body.source_semester
                )
            )
        )
        .scalars()
        .all()
    )
    existing_target_room_ids = set(
        (
            await db.execute(
                select(RoomAttribution.room_id).where(
                    RoomAttribution.semester == body.target_semester
                )
            )
        )
        .scalars()
        .all()
    )
    copied = 0
    for src in source_rows:
        if src.room_id in existing_target_room_ids:
            continue
        db.add(
            RoomAttribution(
                room_id=src.room_id,
                semester=body.target_semester,
                department_id=src.department_id,
                shared_slots=src.shared_slots,
                status=AttributionStatus.BROUILLON,
                attributed_by_id=current_user.id,
                published_at=None,
            )
        )
        copied += 1

    await write_audit_log(
        db,
        actor_id=current_user.id,
        action="attribution.copied",
        entity_type="room_attribution",
        entity_id=current_user.id,
        payload={
            "source_semester": body.source_semester,
            "target_semester": body.target_semester,
            "copied_count": copied,
        },
    )
    await db.commit()
    return CopyAttributionResponse(
        copied_count=copied, semester=body.target_semester
    )


@router.post("/bulk", response_model=BulkAttributionResponse)
async def bulk_update_attributions(
    body: BulkAttributionRequest,
    current_user: User = Depends(
        require_roles(UserRole.A3, UserRole.N2, UserRole.N3)
    ),
    db: AsyncSession = Depends(get_db),
) -> BulkAttributionResponse:
    _require_attribution_editor(current_user)
    rooms_by_id = {
        r.id: r
        for r in (
            await db.execute(select(Room).where(Room.id.in_(body.room_ids)))
        )
        .scalars()
        .all()
    }
    existing_attrs = {
        a.room_id: a
        for a in (
            await db.execute(
                select(RoomAttribution).where(
                    and_(
                        RoomAttribution.semester == body.semester,
                        RoomAttribution.room_id.in_(body.room_ids),
                    )
                )
            )
        )
        .scalars()
        .all()
    }

    affected_dept_ids: set[uuid.UUID] = set()
    if body.department_id is not None:
        affected_dept_ids.add(body.department_id)
    updated_count = 0
    touched_published = False

    for rid in body.room_ids:
        room = rooms_by_id.get(rid)
        if room is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "ROOM_NOT_FOUND", "message": "Salle introuvable."},
            )
        if room.owner_scope == RoomOwnerScope.RECTORAT and current_user.role not in (
            UserRole.N3,
            UserRole.ADMIN,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "RECTORAT_SCOPE_REQUIRED",
                    "rule_code": "RG-01",
                    "message": "RG-01 : L'attribution des salles du Rectorat est réservée à N3 / ADMIN.",
                },
            )
        attr = existing_attrs.get(rid)
        if attr is not None and attr.status == AttributionStatus.PUBLIEE:
            if current_user.role == UserRole.A3:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail={
                        "code": "PUBLISHED_ATTRIBUTION_LOCKED",
                        "message": "Seuls N2, N3 ou ADMIN peuvent modifier une attribution déjà publiée.",
                    },
                )
            touched_published = True
        if attr is not None and attr.department_id is not None:
            affected_dept_ids.add(attr.department_id)

        if attr is None:
            attr = RoomAttribution(
                room_id=room.id,
                semester=body.semester,
                department_id=body.department_id,
                shared_slots=[],
                status=AttributionStatus.BROUILLON,
                attributed_by_id=current_user.id,
            )
            db.add(attr)
        else:
            attr.department_id = body.department_id
            if body.department_id is None:
                attr.shared_slots = []
            attr.attributed_by_id = current_user.id
        updated_count += 1

    notified_n1 = 0
    if touched_published and affected_dept_ids:
        n1_users = list(
            (
                await db.execute(
                    select(User).where(
                        and_(
                            User.is_active.is_(True),
                            User.role == UserRole.N1,
                            User.department_id.in_(list(affected_dept_ids)),
                        )
                    )
                )
            )
            .scalars()
            .all()
        )
        n1_ids = [u.id for u in n1_users]
        if n1_ids:
            notified_n1 = len(n1_ids)
            await create_user_notifications(
                db,
                user_ids=n1_ids,
                title=f"Modification d'attribution publiée — {body.semester}",
                body=f"{updated_count} salle(s) mise(s) à jour en lot sur le semestre {body.semester} (AT-04).",
                metadata={
                    "entity_type": "room_attribution",
                    "semester": body.semester,
                    "updated_count": updated_count,
                },
            )

    await write_audit_log(
        db,
        actor_id=current_user.id,
        action="attribution.bulk_updated",
        entity_type="room_attribution",
        entity_id=current_user.id,
        payload={
            "semester": body.semester,
            "updated_count": updated_count,
            "department_id": str(body.department_id) if body.department_id else None,
            "rule_code": "AT-04",
        },
    )
    await db.commit()
    return BulkAttributionResponse(
        updated_count=updated_count,
        semester=body.semester,
        department_id=body.department_id,
        notified_n1_count=notified_n1,
    )


@router.put("/{room_id}", response_model=AttributionItemOut)
async def upsert_room_attribution(
    room_id: uuid.UUID,
    body: UpdateAttributionRequest,
    current_user: User = Depends(
        require_roles(UserRole.A3, UserRole.N2, UserRole.N3)
    ),
    db: AsyncSession = Depends(get_db),
) -> AttributionItemOut:
    _require_attribution_editor(current_user)
    room = (
        await db.execute(select(Room).where(Room.id == room_id))
    ).scalar_one_or_none()
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ROOM_NOT_FOUND", "message": "Salle introuvable."},
        )
    if room.owner_scope == RoomOwnerScope.RECTORAT and current_user.role not in (
        UserRole.N3,
        UserRole.ADMIN,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "RECTORAT_SCOPE_REQUIRED",
                "rule_code": "RG-01",
                "message": "RG-01 : L'attribution des salles du Rectorat est réservée à N3 / ADMIN.",
            },
        )

    serialized_slots: list[dict] = []
    seen_per_day: dict[str, list[tuple[str, str]]] = {}
    for slot in body.shared_slots:
        if slot.end <= slot.start:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "code": "INVALID_SHARED_SLOT",
                    "message": "L'heure de fin doit être postérieure à l'heure de début.",
                },
            )
        if slot.start < "07:30" or slot.end > "18:30":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "code": "OUTSIDE_BUILDING_OPENING_HOURS",
                    "rule_code": "RG-05",
                    "message": "RG-05 : Les créneaux partagés doivent respecter 07:30–18:30 (Dim–Jeu).",
                },
            )
        for existing_start, existing_end in seen_per_day.get(slot.day, []):
            if slot.start < existing_end and slot.end > existing_start:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "code": "OVERLAPPING_SHARED_SLOTS",
                        "message": f"Chevauchement de créneaux partagés le {slot.day}.",
                    },
                )
        seen_per_day.setdefault(slot.day, []).append((slot.start, slot.end))
        serialized_slots.append(
            {
                "day": slot.day,
                "start": slot.start,
                "end": slot.end,
                "department_id": str(slot.department_id),
            }
        )

    attr = (
        await db.execute(
            select(RoomAttribution).where(
                and_(
                    RoomAttribution.room_id == room.id,
                    RoomAttribution.semester == body.semester,
                )
            )
        )
    ).scalar_one_or_none()
    if attr is None:
        attr = RoomAttribution(
            room_id=room.id,
            semester=body.semester,
            department_id=body.department_id,
            shared_slots=serialized_slots,
            status=AttributionStatus.BROUILLON,
            attributed_by_id=current_user.id,
        )
        db.add(attr)
    else:
        was_published = attr.status == AttributionStatus.PUBLIEE
        if was_published and current_user.role == UserRole.A3:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "PUBLISHED_ATTRIBUTION_LOCKED",
                    "message": "Seuls N2, N3 ou ADMIN peuvent modifier une attribution déjà publiée.",
                },
            )
        old_dept_id = attr.department_id
        attr.department_id = body.department_id
        attr.shared_slots = serialized_slots
        attr.attributed_by_id = current_user.id
        if was_published:
            affected = [d for d in (old_dept_id, body.department_id) if d is not None]
            if affected:
                n1_users = list(
                    (
                        await db.execute(
                            select(User).where(
                                and_(
                                    User.is_active.is_(True),
                                    User.role == UserRole.N1,
                                    User.department_id.in_(affected),
                                )
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                if n1_users:
                    await create_user_notifications(
                        db,
                        user_ids=[u.id for u in n1_users],
                        title=f"Attribution modifiée — {room.code} ({body.semester})",
                        body=(
                            f"La salle {room.code} a été réaffectée"
                            if body.department_id
                            else f"La salle {room.code} a été libérée vers Faculté (Non attribuée)"
                        ),
                        metadata={
                            "entity_type": "room_attribution",
                            "semester": body.semester,
                            "room_id": str(room.id),
                        },
                    )

    await db.flush()
    await write_audit_log(
        db,
        actor_id=current_user.id,
        action="attribution.updated",
        entity_type="room_attribution",
        entity_id=attr.id,
        payload={
            "room_code": room.code,
            "semester": body.semester,
            "department_id": str(body.department_id) if body.department_id else None,
        },
    )
    await db.commit()
    await db.refresh(attr)

    building = (
        await db.execute(
            select(PropertyUnit).where(PropertyUnit.id == room.building_id)
        )
    ).scalar_one_or_none()
    dept = (
        (
            await db.execute(
                select(PropertyUnit).where(PropertyUnit.id == attr.department_id)
            )
        ).scalar_one_or_none()
        if attr.department_id
        else None
    )
    return AttributionItemOut(
        room_id=room.id,
        room_code=room.code,
        room_name=room.name,
        building_id=room.building_id,
        building_code=building.code if building else "",
        building_name=building.name if building else "",
        space_type=room.space_type.value,
        nominal_capacity=room.nominal_capacity,
        exam_capacity=room.exam_capacity,
        owner_scope=room.owner_scope.value,
        semester=attr.semester,
        attribution_id=attr.id,
        department_id=attr.department_id,
        department_name=dept.name if dept else None,
        shared_slots=attr.shared_slots,
        status=attr.status.value,
        published_at=attr.published_at,
    )


@router.post("/publish", response_model=PublishAttributionResponse)
async def publish_semester_attributions(
    body: PublishAttributionRequest,
    current_user: User = Depends(require_roles(UserRole.N2, UserRole.N3)),
    db: AsyncSession = Depends(get_db),
) -> PublishAttributionResponse:
    now = datetime.now(timezone.utc)
    drafts = list(
        (
            await db.execute(
                select(RoomAttribution).where(
                    and_(
                        RoomAttribution.semester == body.semester,
                        RoomAttribution.status == AttributionStatus.BROUILLON,
                    )
                )
            )
        )
        .scalars()
        .all()
    )
    for item in drafts:
        item.status = AttributionStatus.PUBLIEE
        item.published_at = now

    n1_users = list(
        (
            await db.execute(
                select(User).where(
                    and_(User.is_active.is_(True), User.role == UserRole.N1)
                )
            )
        )
        .scalars()
        .all()
    )
    n1_ids = [u.id for u in n1_users]
    n1_emails = [u.email for u in n1_users]
    if n1_ids:
        await create_user_notifications(
            db,
            user_ids=n1_ids,
            title=f"Attribution semestrielle publiée — {body.semester}",
            body=(
                f"Les attributions des salles pour {body.semester} sont publiées "
                f"({len(drafts)} salles mises à jour)."
            ),
            metadata={
                "entity_type": "room_attribution",
                "semester": body.semester,
                "published_count": len(drafts),
            },
        )
    await write_audit_log(
        db,
        actor_id=current_user.id,
        action="attribution.published",
        entity_type="room_attribution",
        entity_id=current_user.id,
        payload={"semester": body.semester, "published_count": len(drafts)},
    )
    await db.commit()
    await send_smtp_email(
        n1_emails,
        f"[UBMAsys][N-01] Attributions {body.semester} publiées",
        f"La répartition des salles pour le semestre {body.semester} est officiellement publiée.",
    )
    return PublishAttributionResponse(
        published_count=len(drafts),
        notified_n1_count=len(n1_ids),
    )
