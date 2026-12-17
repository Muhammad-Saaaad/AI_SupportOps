from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.db.models import ApprovalRequest, Ticket, User
from backend.db.session import get_db
from backend.app.modules.approvals.schemas import (
    ApprovalCreate,
    ApprovalResponse,
    ApprovalReview,
)
from backend.app.modules.auth.dependencies import require_admin
from backend.app.modules.tickets.events import record_event

router = APIRouter(
    prefix="/approvals",
    tags=["Approvals"],
    dependencies=[Depends(require_admin)],
)

PENDING_TICKET_STATUS = "waiting_for_approval"


async def load_approval(db: AsyncSession, approval_id: int) -> ApprovalRequest:
    result = await db.execute(
        select(ApprovalRequest)
        .options(selectinload(ApprovalRequest.ticket))
        .where(ApprovalRequest.id == approval_id)
    )
    approval = result.scalar_one_or_none()
    if approval is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Approval request not found")
    return approval


@router.get("", response_model=list[ApprovalResponse])
async def list_approvals(
    decision: str | None = None,
    ticket_id: str | None = None,
    offset: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
):
    statement = (
        select(ApprovalRequest)
        .options(selectinload(ApprovalRequest.ticket))
        .order_by(ApprovalRequest.created_at.desc(), ApprovalRequest.id.desc())
        .offset(offset)
        .limit(limit)
    )
    if decision:
        statement = statement.where(ApprovalRequest.decision == decision)
    if ticket_id:
        statement = statement.where(ApprovalRequest.ticket_id == ticket_id)
    result = await db.execute(statement)
    return list(result.scalars().all())


@router.get("/{approval_id}", response_model=ApprovalResponse)
async def get_approval(approval_id: int, db: AsyncSession = Depends(get_db)):
    return await load_approval(db, approval_id)


@router.post("", response_model=ApprovalResponse, status_code=status.HTTP_201_CREATED)
async def request_approval(
    payload: ApprovalCreate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    ticket = await db.get(Ticket, payload.ticket_id)
    if ticket is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found")

    approval = ApprovalRequest(
        ticket_id=ticket.ticket_id,
        requested_by=admin.email,
        reason=payload.reason,
    )
    db.add(approval)
    ticket.requires_review = True
    ticket.status = PENDING_TICKET_STATUS
    await db.flush()
    await record_event(
        db,
        ticket.ticket_id,
        admin.email,
        "approval_requested",
        outcome="pending",
        details={"approval_id": approval.id},
        commit=False,
    )
    await db.commit()
    return await load_approval(db, approval.id)


@router.post("/{approval_id}/review", response_model=ApprovalResponse)
async def review_approval(
    approval_id: int,
    payload: ApprovalReview,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    approval = await load_approval(db, approval_id)
    if approval.decision != "pending":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"This request was already {approval.decision}",
        )

    approval.decision = payload.decision
    approval.reviewed_by = admin.email
    approval.reviewed_at = datetime.now(timezone.utc)

    ticket = approval.ticket
    new_status = payload.ticket_status or payload.decision
    if ticket is not None:
        ticket.status = new_status

    await record_event(
        db,
        approval.ticket_id,
        admin.email,
        "approval_reviewed",
        outcome=payload.decision,
        details={
            "approval_id": approval.id,
            "note": payload.note,
            "ticket_status": new_status,
            "recommended_action": ticket.recommended_action if ticket else None,
        },
        commit=False,
    )
    await db.commit()
    # Re-load so the embedded ticket reflects server-side timestamps.
    db.expire_all()
    return await load_approval(db, approval_id)
