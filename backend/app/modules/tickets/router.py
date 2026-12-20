from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import ApprovalRequest, Draft, Order, TicketEvent, User
from backend.db.session import get_db
from backend.app.modules.auth.dependencies import get_current_user, require_admin
from backend.app.modules.tickets.events import TicketEventResponse, list_events
from backend.app.modules.tickets.schemas import (
    TicketCreate,
    TicketReplyResponse,
    TicketResponse,
    TicketUpdate,
)
from backend.app.modules.tickets.service import TicketService

router = APIRouter(prefix="/tickets", tags=["Tickets"])


class CustomerTicketCreate(BaseModel):
    """Fields a customer may set. Triage fields are reserved for staff/agent."""

    order_id: str | None = Field(default=None, max_length=32)
    channel: str = "web_form"
    subject: str = Field(min_length=1, max_length=255)
    message: str = Field(min_length=1, max_length=5000)


class AdminTicketCreate(TicketCreate):
    pass


def ensure_can_view(user: User, customer_id: str) -> None:
    # 404 instead of 403 so ticket IDs of other customers are not confirmed.
    if user.role != "admin" and user.customer_id != customer_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found")


@router.post("", response_model=TicketResponse, status_code=status.HTTP_201_CREATED)
async def create_ticket(
    payload: AdminTicketCreate | CustomerTicketCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if user.role == "admin":
        if not isinstance(payload, TicketCreate):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "customer_id is required when staff create a ticket",
            )
        ticket_payload = payload
    else:
        if user.customer_id is None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "No customer profile")
        ticket_payload = TicketCreate(
            customer_id=user.customer_id,
            order_id=payload.order_id,
            channel=payload.channel,
            subject=payload.subject,
            message=payload.message,
        )

    if ticket_payload.order_id:
        order = await db.get(Order, ticket_payload.order_id)
        if order is None or order.customer_id != ticket_payload.customer_id:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND,
                "Order not found for this customer",
            )

    return await TicketService(db).create(
        ticket_payload, actor_id=user.email, details={"via": "api"}
    )


@router.get("", response_model=list[TicketResponse])
async def list_tickets(
    customer_id: str | None = None,
    status: str | None = None,
    offset: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if user.role != "admin":
        customer_id = user.customer_id
        if customer_id is None:
            return []
    return await TicketService(db).list(customer_id, status, offset, limit)


@router.get("/{ticket_id}", response_model=TicketResponse)
async def get_ticket(
    ticket_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ticket = await TicketService(db).get(ticket_id)
    ensure_can_view(user, ticket.customer_id)
    return ticket


@router.get("/{ticket_id}/replies", response_model=list[TicketReplyResponse])
async def get_ticket_replies(
    ticket_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ticket = await TicketService(db).get(ticket_id)
    ensure_can_view(user, ticket.customer_id)
    replies = await db.scalars(
        select(Draft)
        .where(Draft.ticket_id == ticket_id, Draft.status == "sent")
        .order_by(Draft.created_at, Draft.id)
    )
    return replies.all()


@router.get("/{ticket_id}/events", response_model=list[TicketEventResponse])
async def get_ticket_events(
    ticket_id: str,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    await TicketService(db).get(ticket_id)
    return await list_events(db, ticket_id)


@router.patch("/{ticket_id}", response_model=TicketResponse)
async def update_ticket(
    ticket_id: str,
    payload: TicketUpdate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    return await TicketService(db).update(
        ticket_id, payload, actor_id=admin.email, details={"via": "api"}
    )


@router.delete("/{ticket_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_ticket(
    ticket_id: str,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    service = TicketService(db)
    await service.get(ticket_id)
    # Child rows reference the ticket; remove them first so the FK holds.
    for model in (ApprovalRequest, Draft, TicketEvent):
        await db.execute(delete(model).where(model.ticket_id == ticket_id))
    await service.delete(ticket_id)
