from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import ApprovalRequest, Ticket
from backend.app.modules.tickets.events import record_event

PENDING_TICKET_STATUS = "waiting_for_approval"


class ApprovalService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def request(
        self,
        ticket_id: str,
        reason: str,
        requested_by: str | None = None,
        mark_ticket_pending: bool = True,
        details: dict | None = None,
    ) -> ApprovalRequest:
        """Open a pending approval request and record `approval_requested`.

        With mark_ticket_pending, the ticket is also set to requires_review and
        status `waiting_for_approval`. Everything is saved in one commit.
        """
        ticket = await self.db.get(
            Ticket, ticket_id, with_for_update=True, populate_existing=True
        )
        if ticket is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found")

        approval = ApprovalRequest(
            ticket_id=ticket_id,
            requested_by=requested_by,
            reason=reason,
        )
        self.db.add(approval)
        if mark_ticket_pending:
            ticket.requires_review = True
            ticket.status = PENDING_TICKET_STATUS
        await self.db.flush()
        await record_event(
            self.db,
            ticket_id,
            requested_by,
            "approval_requested",
            outcome="pending",
            details={"approval_id": approval.id, **(details or {})},
            commit=False,
        )
        await self.db.commit()
        await self.db.refresh(approval)
        return approval

    async def review(
        self,
        approval_id: int,
        decision: str,
        reviewed_by: str | None,
        note: str | None = None,
    ) -> ApprovalRequest:
        """Approve or reject a pending request and record `approval_reviewed`.

        The ticket status becomes the decision ("approved" or "rejected").
        The review, ticket status, and event are saved in one commit.
        """
        if decision not in {"approved", "rejected"}:
            raise ValueError(f"Unsupported approval decision: {decision}")

        approval = await self.db.get(
            ApprovalRequest, approval_id, with_for_update=True, populate_existing=True
        )
        if approval is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Approval request not found")
        if approval.decision != "pending":
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"This request was already {approval.decision}",
            )

        approval.decision = decision
        approval.reviewed_by = reviewed_by
        approval.reviewed_at = datetime.now(timezone.utc)

        ticket = await self.db.get(
            Ticket, approval.ticket_id, with_for_update=True, populate_existing=True
        )
        previous_status = ticket.status if ticket else None
        if ticket is not None:
            ticket.status = decision

        await record_event(
            self.db,
            approval.ticket_id,
            reviewed_by,
            "approval_reviewed",
            outcome=decision,
            details={
                "approval_id": approval.id,
                "note": note,
                "status_from": previous_status,
                "status_to": decision,
                "recommended_action": ticket.recommended_action if ticket else None,
            },
            commit=False,
        )
        await self.db.commit()
        return approval
