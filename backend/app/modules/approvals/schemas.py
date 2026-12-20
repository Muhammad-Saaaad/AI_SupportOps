from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.app.modules.tickets.schemas import TicketResponse


class ApprovalDraftResponse(BaseModel):
    id: int
    content: str
    status: str
    model_config = ConfigDict(from_attributes=True)


class ApprovalResponse(BaseModel):
    id: int
    ticket_id: str
    draft_id: int | None
    requested_by: str | None
    reviewed_by: str | None
    decision: str
    reason: str | None
    created_at: datetime
    reviewed_at: datetime | None
    ticket: TicketResponse | None = None
    draft: ApprovalDraftResponse | None = None
    model_config = ConfigDict(from_attributes=True)


class ApprovalReviewResponse(ApprovalResponse):
    next_approval_id: int | None = None


class ApprovalCreate(BaseModel):
    """Staff can queue a ticket for approval by hand (the agent does it automatically)."""

    ticket_id: str = Field(min_length=1, max_length=64)
    reason: str = Field(min_length=1, max_length=5000)


class ApprovalReview(BaseModel):
    decision: Literal["approved", "rejected"]
    note: str | None = Field(default=None, max_length=5000)
