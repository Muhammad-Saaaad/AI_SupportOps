"""Append-only audit trail helpers for tickets (PRD FR-09)."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import TicketEvent


class TicketEventResponse(BaseModel):
    id: int
    ticket_id: str
    actor_id: str | None
    event_type: str
    outcome: str | None
    details: dict
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


async def record_event(
    db: AsyncSession,
    ticket_id: str,
    actor_id: str | None,
    event_type: str,
    outcome: str | None = None,
    details: dict | None = None,
    commit: bool = True,
) -> TicketEvent:
    event = TicketEvent(
        ticket_id=ticket_id,
        actor_id=actor_id,
        event_type=event_type,
        outcome=outcome,
        details=details or {},
    )
    db.add(event)
    if commit:
        await db.commit()
    return event


async def list_events(db: AsyncSession, ticket_id: str) -> list[TicketEvent]:
    result = await db.execute(
        select(TicketEvent)
        .where(TicketEvent.ticket_id == ticket_id)
        .order_by(TicketEvent.created_at, TicketEvent.id)
    )
    return list(result.scalars().all())
