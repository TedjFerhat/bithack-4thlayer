import uuid
from datetime import datetime
from typing import Literal, Optional
from fastapi import HTTPException, status
from pydantic import BaseModel
from sqlalchemy import and_, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.security import write_audit_log
from app.models import (
    ArbitrageProposal,
    ArbitrageStatus,
    ArbitrageTriggerType,
    Reservation,
    ReservationStatus,
    ReservationUsageType,
    Room,
    RoomStatus,
    User,
)
from app.services.alternatives import (
    AlternativeSlotOut,
    find_compatible_alternatives,
)
from app.services.notifications import create_user_notifications
from app.services.realtime import (
    bump_rooms_cache_version,
    publish_calendar_event,
)
from app.services.ubma_llm import call_ubma_deepseek_text


class ArbitrageProposalDetailOut(BaseModel):
    id: uuid.UUID
    trigger_type: ArbitrageTriggerType
    trigger_ref_id: uuid.UUID
    status: ArbitrageStatus
    created_at: datetime
    resolved_by: Optional[uuid.UUID] = None
    displaced_reservation_id: uuid.UUID
    displaced_usage_type: ReservationUsageType
    displaced_motif: str
    displaced_headcount: int
    original_room_id: uuid.UUID
    original_room_code: str
    original_start: datetime
    original_end: datetime
    proposed_room_id: uuid.UUID
    proposed_room_code: str
    proposed_room_max_capacity: int
    proposed_start: datetime
    proposed_end: datetime
    same_building: bool
    ai_reasoning: str
    priority_motif: Optional[str] = None
    priority_usage_type: Optional[ReservationUsageType] = None
    priority_headcount: Optional[int] = None
    original_bloc_name: Optional[str] = None
    proposed_bloc_name: Optional[str] = None
    proposed_room_equipment: dict[str, bool] = {}
    displaced_requester_role: Optional[str] = None
    priority_requester_role: Optional[str] = None


class ArbitrageExecuteResponse(BaseModel):
    proposal_id: uuid.UUID
    status: ArbitrageStatus
    displaced_reservation_id: uuid.UUID
    relocated_room_id: uuid.UUID
    relocated_room_code: str
    trigger_reservation_confirmed: bool = False
    trigger_reservation_id: Optional[uuid.UUID] = None


def build_domino_reasoning(
    *,
    trigger_type: ArbitrageTriggerType,
    trigger_label: str,
    displaced: Reservation,
    original_room: Room,
    best_alt: AlternativeSlotOut,
) -> str:
    proximity = (
        "même bâtiment"
        if best_alt.same_building
        else "bâtiment adjacent"
    )
    slot_note = (
        "même créneau horaire"
        if best_alt.same_time_slot
        else "créneau libre le plus proche"
    )
    if trigger_type == ArbitrageTriggerType.MAINTENANCE_BLOCK:
        return (
            f"Blocage maintenance ({trigger_label}) sur {original_room.code}. "
            f"Relocalisation sans conflit vers {best_alt.room_code} ({proximity}, {slot_note}, "
            f"capacité {best_alt.max_capacity} >= {displaced.headcount} places, équipements compatibles)."
        )
    return (
        f"Arbitrage prioritaire ({trigger_label}) sur {original_room.code} déplaçant "
        f"{displaced.usage_type.value} (rang {displaced.priority_rank}). "
        f"Relocalisation optimale vers {best_alt.room_code} ({proximity}, {slot_note}, "
        f"capacité {best_alt.max_capacity} >= {displaced.headcount} places, équipements compatibles)."
    )


async def build_domino_reasoning_with_llm(
    *,
    trigger_type: ArbitrageTriggerType,
    trigger_label: str,
    displaced: Reservation,
    original_room: Room,
    best_alt: AlternativeSlotOut,
) -> str:
    fallback = build_domino_reasoning(
        trigger_type=trigger_type,
        trigger_label=trigger_label,
        displaced=displaced,
        original_room=original_room,
        best_alt=best_alt,
    )
    task_instruction = (
        "Rédige en français administratif sobre (1 à 2 phrases maximum) la justification "
        "d'une décision d'arbitrage Domino UBMAsys en citant la règle de priorité CDC R13, "
        "la préservation de capacité/équipements et la proximité entre Bloc H/J/K/Départements."
    )
    user_payload = (
        f"Déclencheur: {trigger_type.value} ({trigger_label})\n"
        f"Réservation déplacée: {displaced.usage_type.value} (rang {displaced.priority_rank}, {displaced.headcount} places)\n"
        f"Salle d'origine: {original_room.code}\n"
        f"Salle proposée: {best_alt.room_code} (capacité {best_alt.max_capacity}, "
        f"{'même bâtiment' if best_alt.same_building else 'bâtiment adjacent'}, "
        f"{'même créneau' if best_alt.same_time_slot else 'créneau décalé'})"
    )
    llm_text = await call_ubma_deepseek_text(
        task_instruction=task_instruction,
        user_payload=user_payload,
        temperature=0.2,
    )
    return llm_text or fallback


async def create_domino_proposal_for_reservation(
    db: AsyncSession,
    *,
    trigger_type: ArbitrageTriggerType,
    trigger_ref_id: uuid.UUID,
    trigger_label: str,
    displaced: Reservation,
    original_room: Room,
) -> tuple[ArbitrageProposal | None, list[AlternativeSlotOut]]:
    alternatives = await find_compatible_alternatives(
        db,
        target_room=original_room,
        start_time=displaced.start_time,
        end_time=displaced.end_time,
        headcount=displaced.headcount,
        required_equipment=displaced.required_equipment,
    )
    if not alternatives:
        return None, []
    best = alternatives[0]
    reasoning = await build_domino_reasoning_with_llm(
        trigger_type=trigger_type,
        trigger_label=trigger_label,
        displaced=displaced,
        original_room=original_room,
        best_alt=best,
    )
    proposal = ArbitrageProposal(
        trigger_type=trigger_type,
        trigger_ref_id=trigger_ref_id,
        displaced_reservation_id=displaced.id,
        proposed_room_id=best.room_id,
        proposed_start=best.proposed_start,
        proposed_end=best.proposed_end,
        ai_reasoning=reasoning,
        status=ArbitrageStatus.PENDING,
    )
    db.add(proposal)
    await db.flush()
    return proposal, alternatives


async def execute_arbitrage_proposal(
    db: AsyncSession,
    *,
    actor: User,
    proposal_id: uuid.UUID,
    action: Literal["approve", "reject"],
    reason: str | None = None,
) -> ArbitrageExecuteResponse:
    proposal = (
        await db.execute(
            select(ArbitrageProposal)
            .where(ArbitrageProposal.id == proposal_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if proposal is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "PROPOSAL_NOT_FOUND",
                "message": "Proposition d'arbitrage introuvable.",
            },
        )
    if proposal.status != ArbitrageStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "PROPOSAL_ALREADY_RESOLVED",
                "message": "Cette proposition d'arbitrage a déjà été traitée.",
            },
        )

    displaced = (
        await db.execute(
            select(Reservation)
            .where(Reservation.id == proposal.displaced_reservation_id)
            .with_for_update()
        )
    ).scalar_one()

    proposed_room = (
        await db.execute(
            select(Room).where(Room.id == proposal.proposed_room_id)
        )
    ).scalar_one()

    if action == "reject":
        proposal.status = ArbitrageStatus.REJECTED
        proposal.resolved_by = actor.id
        await write_audit_log(
            db,
            actor_id=actor.id,
            action="arbitrage.proposal_rejected",
            entity_type="arbitrage_proposal",
            entity_id=proposal.id,
            payload={"reason": reason},
        )
        await db.commit()
        return ArbitrageExecuteResponse(
            proposal_id=proposal.id,
            status=ArbitrageStatus.REJECTED,
            displaced_reservation_id=displaced.id,
            relocated_room_id=proposed_room.id,
            relocated_room_code=proposed_room.code,
            trigger_reservation_confirmed=False,
        )

    if proposed_room.status != RoomStatus.DISPONIBLE:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "PROPOSED_ROOM_UNAVAILABLE",
                "message": "La salle de relocalisation proposée est en maintenance.",
            },
        )

    displaced.room_id = proposal.proposed_room_id
    displaced.start_time = proposal.proposed_start
    displaced.end_time = proposal.proposed_end
    displaced.status = ReservationStatus.CONFIRMEE

    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "RELOCATION_CONFLICT",
                "message": "Le créneau proposé n'est plus libre.",
            },
        ) from exc

    trigger_confirmed = False
    trigger_res_id: uuid.UUID | None = None
    notified_users: list[uuid.UUID] = [displaced.requester_id]

    if proposal.trigger_type == ArbitrageTriggerType.PRIORITY_OVERRIDE:
        trigger_res = (
            await db.execute(
                select(Reservation)
                .where(Reservation.id == proposal.trigger_ref_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if (
            trigger_res is not None
            and trigger_res.status == ReservationStatus.EN_ARBITRAGE
        ):
            notified_users.append(trigger_res.requester_id)
            remaining_overlap = (
                await db.execute(
                    select(Reservation.id).where(
                        and_(
                            Reservation.room_id == trigger_res.room_id,
                            Reservation.status == ReservationStatus.CONFIRMEE,
                            func.tstzrange(
                                Reservation.start_time,
                                Reservation.end_time,
                                "[)",
                            ).op("&&")(
                                func.tstzrange(
                                    trigger_res.start_time,
                                    trigger_res.end_time,
                                    "[)",
                                )
                            ),
                        )
                    )
                )
            ).scalar_one_or_none()
            if remaining_overlap is None:
                trigger_res.status = ReservationStatus.CONFIRMEE
                trigger_res.validated_by = actor.id
                await db.flush()
                trigger_confirmed = True
                trigger_res_id = trigger_res.id

    proposal.status = ArbitrageStatus.APPROVED
    proposal.resolved_by = actor.id

    await write_audit_log(
        db,
        actor_id=actor.id,
        action="arbitrage.domino_executed",
        entity_type="arbitrage_proposal",
        entity_id=proposal.id,
        payload={
            "trigger_type": proposal.trigger_type.value,
            "displaced_reservation_id": str(displaced.id),
            "relocated_room_code": proposed_room.code,
            "trigger_confirmed": trigger_confirmed,
        },
    )
    await create_user_notifications(
        db,
        user_ids=notified_users,
        title=f"Relocalisation Domino exécutée — {proposed_room.code}",
        body=(
            f"Votre réservation a été relocalisée vers {proposed_room.code} "
            f"({proposal.proposed_start.isoformat()})."
        ),
        metadata={
            "entity_type": "arbitrage_proposal",
            "entity_id": str(proposal.id),
            "relocated_room_code": proposed_room.code,
        },
    )
    await db.commit()
    await bump_rooms_cache_version()
    await publish_calendar_event(
        event_type="arbitrage.domino_executed",
        entity_id=proposal.id,
        room_id=proposed_room.id,
        payload={
            "displaced_reservation_id": str(displaced.id),
            "relocated_room_code": proposed_room.code,
            "trigger_confirmed": trigger_confirmed,
        },
    )
    return ArbitrageExecuteResponse(
        proposal_id=proposal.id,
        status=ArbitrageStatus.APPROVED,
        displaced_reservation_id=displaced.id,
        relocated_room_id=proposed_room.id,
        relocated_room_code=proposed_room.code,
        trigger_reservation_confirmed=trigger_confirmed,
        trigger_reservation_id=trigger_res_id,
    )
