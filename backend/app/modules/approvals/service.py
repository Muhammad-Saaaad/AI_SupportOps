import logging
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.agents.support_agent.draft_revision import revise_draft
from backend.app.modules.tickets.events import record_event
from backend.db.models import ApprovalRequest, Draft, Ticket

logger = logging.getLogger(__name__)

AGENT_REQUESTER = "agent"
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
        *,
        draft_content: str | None = None,
        citations: list[str] | None = None,
    ) -> ApprovalRequest:
        """Open an approval, optionally with its draft, and commit the audit event."""
        ticket = await self.db.get(
            Ticket, ticket_id, with_for_update=True, populate_existing=True
        )
        if ticket is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found")

        draft = None
        if draft_content is not None:
            draft = Draft(
                ticket_id=ticket_id, content=draft_content,
                citations=citations or [], status="pending",
            )
            self.db.add(draft)
            await self.db.flush()
            if ticket.first_reply_route is None:
                ticket.first_reply_route = "held"
        if mark_ticket_pending:
            ticket.requires_review = True
            ticket.status = PENDING_TICKET_STATUS
        approval = await self._queue(ticket_id, reason, requested_by, draft, details)
        await self.db.commit()
        await self.db.refresh(approval)
        return approval

    async def _queue(
        self,
        ticket_id: str,
        reason: str | None,
        requested_by: str | None,
        draft: Draft | None,
        details: dict | None = None,
    ) -> ApprovalRequest:
        approval = ApprovalRequest(
            ticket_id=ticket_id,
            draft_id=draft.id if draft is not None else None,
            requested_by=requested_by,
            reason=reason,
        )
        self.db.add(approval)
        await self.db.flush()
        event_details = {"approval_id": approval.id, **(details or {})}
        if draft is not None:
            event_details["draft_id"] = draft.id
        await record_event(
            self.db, ticket_id, requested_by, "approval_requested",
            outcome="pending", details=event_details, commit=False,
        )
        return approval

    async def _pending_approval(self, approval_id: int, *, lock: bool) -> ApprovalRequest:
        approval = await self.db.get(
            ApprovalRequest, approval_id, with_for_update=lock, populate_existing=True
        )
        if approval is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Approval request not found")
        if approval.decision != "pending":
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"This request was already {approval.decision}",
            )
        return approval

    async def _pending_draft(self, approval: ApprovalRequest, *, lock: bool) -> Draft:
        draft = await self.db.get(
            Draft, approval.draft_id, with_for_update=lock, populate_existing=True
        )
        if draft is None or draft.ticket_id != approval.ticket_id or draft.status != "pending":
            raise HTTPException(status.HTTP_409_CONFLICT, "This draft is no longer pending")
        return draft

    async def review(
        self,
        approval_id: int,
        decision: str,
        reviewed_by: str | None,
        note: str | None = None,
    ) -> tuple[ApprovalRequest, ApprovalRequest | None]:
        """Review a request and return it with any new approval for a revision."""
        if decision not in {"approved", "rejected"}:
            raise ValueError(f"Unsupported approval decision: {decision}")

        revision = None
        revision_context = None
        if decision == "rejected":
            approval = await self._pending_approval(approval_id, lock=False)
            note = (note or "").strip()
            if not note:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT, "Enter what should change before rejecting."
                )
            if approval.draft_id is not None:
                draft = await self._pending_draft(approval, lock=False)
                ticket = await self.db.get(Ticket, approval.ticket_id)
                customer_message, policy_refs = ticket.message, ticket.policy_refs
                revision_context = (draft.id, customer_message, policy_refs)
                content = draft.content
                # Release the read transaction before waiting for the model.
                await self.db.rollback()
                try:
                    revision = await revise_draft(content, note, customer_message, policy_refs)
                except Exception:
                    logger.exception("Draft revision failed for approval %s", approval_id)
                    raise HTTPException(
                        status.HTTP_502_BAD_GATEWAY, "Couldn't revise the reply. Please try again."
                    ) from None

        approval = await self._pending_approval(approval_id, lock=True)
        draft = None
        if approval.draft_id is not None:
            draft = await self._pending_draft(approval, lock=True)
        ticket = await self.db.get(
            Ticket, approval.ticket_id, with_for_update=True, populate_existing=True
        )
        if (
            draft is not None and decision == "rejected"
            and (
                revision is None
                or revision_context != (draft.id, ticket.message, ticket.policy_refs)
            )
        ):
            raise HTTPException(status.HTTP_409_CONFLICT, "Ticket context changed. Please try again.")

        approval.decision = decision
        approval.reviewed_by = reviewed_by
        approval.reviewed_at = datetime.now(timezone.utc)
        previous_status = ticket.status
        next_status = decision
        if draft is not None:
            next_status = "responded" if decision == "approved" else PENDING_TICKET_STATUS
            draft.status = "sent" if decision == "approved" else "rejected"
        ticket.status = next_status

        await record_event(
            self.db, approval.ticket_id, reviewed_by, "approval_reviewed",
            outcome=decision,
            details={
                "approval_id": approval.id,
                "note": note,
                "status_from": previous_status,
                "status_to": next_status,
                "recommended_action": ticket.recommended_action,
            },
            commit=False,
        )

        successor = None
        if draft is not None and decision == "approved":
            await record_event(
                self.db, ticket.ticket_id, reviewed_by, "reply_sent", outcome="sent",
                details={"draft_id": draft.id, "approval_id": approval.id}, commit=False,
            )
        elif draft is not None and revision is not None:
            new_draft = Draft(
                ticket_id=ticket.ticket_id, content=revision, status="pending",
                citations=draft.citations,
            )
            self.db.add(new_draft)
            await self.db.flush()
            await record_event(
                self.db, ticket.ticket_id, reviewed_by, "draft_revised", outcome="pending",
                details={"note": note, "old_draft_id": draft.id, "new_draft_id": new_draft.id},
                commit=False,
            )
            successor = await self._queue(
                ticket.ticket_id, approval.reason, AGENT_REQUESTER, new_draft,
                details={"previous_approval_id": approval.id},
            )

        await self.db.commit()
        return approval, successor
