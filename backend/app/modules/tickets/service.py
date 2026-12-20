from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import Ticket
from backend.db.ids import next_prefixed_id
from backend.app.modules.tickets.events import record_event
from backend.app.modules.tickets.repository import TicketRepository
from backend.app.modules.tickets.schemas import TicketCreate, TicketUpdate


class TicketService:
    def __init__(self, db: AsyncSession):
        self.repository = TicketRepository(db)

    async def get(self, ticket_id: str) -> Ticket:
        ticket = await self.repository.get(ticket_id)
        if ticket is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found")
        return ticket

    async def list(
        self,
        customer_id: str | None,
        ticket_status: str | None,
        offset: int,
        limit: int,
    ) -> list[Ticket]:
        return await self.repository.list(customer_id, ticket_status, offset, limit)

    async def create(
        self,
        payload: TicketCreate,
        actor_id: str | None = None,
        details: dict | None = None,
    ) -> Ticket:
        """Create a ticket and its `ticket_created` audit event in one commit.

        actor_id is who created it (a user's email, or "support_agent").
        details is merged into the event's details.
        """
        ticket_id = await next_prefixed_id(
            self.repository.db, Ticket, Ticket.ticket_id, "T-", 6
        )
        ticket = Ticket(ticket_id=ticket_id, **payload.model_dump())
        await record_event(
            self.repository.db,
            ticket_id,
            actor_id,
            "ticket_created",
            outcome=ticket.status,
            details={"channel": ticket.channel, **(details or {})},
            commit=False,
        )
        return await self.repository.create(ticket)

    async def record_instant_first_reply(self, ticket_id: str, customer_id: str) -> None:
        db = self.repository.db
        await db.execute(
            update(Ticket)
            .where(
                Ticket.ticket_id == ticket_id,
                Ticket.customer_id == customer_id,
                Ticket.first_reply_route.is_(None),
            )
            .values(first_reply_route="instant")
        )
        await db.commit()

    async def update(
        self,
        ticket_id: str,
        payload: TicketUpdate,
        actor_id: str | None = None,
        event_type: str = "ticket_updated",
        details: dict | None = None,
    ) -> Ticket:
        """Update a ticket and record an audit event in the same commit.

        The event lists the changed fields, and the old and new status when
        the status changes.
        """
        ticket = await self.get(ticket_id)
        changes = payload.model_dump(exclude_unset=True)
        event_details = {"fields": sorted(changes), **(details or {})}
        if "status" in changes and changes["status"] != ticket.status:
            event_details["status_from"] = ticket.status
            event_details["status_to"] = changes["status"]
        await record_event(
            self.repository.db,
            ticket_id,
            actor_id,
            event_type,
            outcome=changes.get("status", ticket.status),
            details=event_details,
            commit=False,
        )
        return await self.repository.update(ticket, changes)

    async def delete(self, ticket_id: str) -> None:
        ticket = await self.get(ticket_id)
        await self.repository.delete(ticket)

    async def get_relevant_tickets(
        self,
        customer_id: str,
        order_id: str | None = None,
        limit: int = 5,
    ) -> list[dict]:

        if not order_id:
            return []

        stmt = (
            select(Ticket)
            .where(
                Ticket.customer_id == customer_id,
                Ticket.order_id == order_id
            )
            .order_by(Ticket.created_at.desc())
            .limit(limit)
        )

        result = await self.repository.db.execute(stmt)
        tickets = result.scalars().all()

        return [
            {
                "ticket_id": ticket.ticket_id,
                "order_id": ticket.order_id,
                "subject": ticket.subject,
                "message": ticket.message,
                "category": ticket.category,
                "status": ticket.status,
                "created_at": (
                    ticket.created_at.isoformat()
                    if ticket.created_at else None
                )
            }
            for ticket in tickets
        ]
