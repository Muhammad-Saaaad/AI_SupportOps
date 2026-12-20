from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.db.models import ApprovalRequest, User
from backend.db.session import get_db
from backend.app.modules.approvals.schemas import (
    ApprovalCreate,
    ApprovalResponse,
    ApprovalReview,
    ApprovalReviewResponse,
)
from backend.app.modules.approvals.service import ApprovalService
from backend.app.modules.auth.dependencies import require_admin

router = APIRouter(
    prefix="/approvals",
    tags=["Approvals"],
    dependencies=[Depends(require_admin)],
)

async def load_approval(db: AsyncSession, approval_id: int) -> ApprovalRequest:
    result = await db.execute(
        select(ApprovalRequest)
        .options(selectinload(ApprovalRequest.ticket), selectinload(ApprovalRequest.draft))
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
        .options(selectinload(ApprovalRequest.ticket), selectinload(ApprovalRequest.draft))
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
    approval = await ApprovalService(db).request(
        payload.ticket_id,
        payload.reason,
        requested_by=admin.email,
        details={"via": "api"},
    )
    return await load_approval(db, approval.id)


@router.post("/{approval_id}/review", response_model=ApprovalReviewResponse)
async def review_approval(
    approval_id: int,
    payload: ApprovalReview,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    _, successor = await ApprovalService(db).review(
        approval_id,
        payload.decision,
        reviewed_by=admin.email,
        note=payload.note,
    )
    next_approval_id = successor.id if successor is not None else None
    db.expire_all()
    approval = ApprovalResponse.model_validate(await load_approval(db, approval_id))
    return ApprovalReviewResponse(
        **approval.model_dump(), next_approval_id=next_approval_id
    )
