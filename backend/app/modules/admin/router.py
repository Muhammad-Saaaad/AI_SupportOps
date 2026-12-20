from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import ApprovalRequest, Customer, Order, Product, Ticket, User
from backend.db.session import get_db
from backend.app.modules.admin.schemas import AdminCreateUser, AdminUpdateUser
from backend.app.modules.auth.dependencies import require_admin
from backend.app.modules.auth.schemas import UserResponse
from backend.app.modules.auth.security import hash_password

router = APIRouter(
    prefix="/admin",
    tags=["Admin"],
    dependencies=[Depends(require_admin)],
)


@router.get("/users", response_model=list[UserResponse])
async def list_users(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).order_by(User.id))
    return list(result.scalars().all())


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(payload: AdminCreateUser, db: AsyncSession = Depends(get_db)):
    email = str(payload.email).lower()
    existing = await db.execute(select(User).where(User.email == email))
    if existing.scalar_one_or_none():
        raise HTTPException(status.HTTP_409_CONFLICT, "Email is already registered")

    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        customer_id=payload.customer_id,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


@router.patch("/users/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: int,
    payload: AdminUpdateUser,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if user.id == admin.id and (
        payload.is_active is False or payload.role not in (None, "admin")
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "You cannot deactivate or demote yourself"
        )
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    await db.commit()
    await db.refresh(user)
    return user


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if user.id == admin.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot delete yourself")
    await db.delete(user)
    await db.commit()


@router.get("/stats")
async def get_stats(db: AsyncSession = Depends(get_db)):
    """Counts for the staff dashboard."""

    async def grouped(column) -> dict[str, int]:
        result = await db.execute(select(column, func.count()).group_by(column))
        return {str(key or "unset"): count for key, count in result.all()}

    async def total(model) -> int:
        return (await db.execute(select(func.count()).select_from(model))).scalar_one()

    pending = await db.execute(
        select(func.count())
        .select_from(ApprovalRequest)
        .where(ApprovalRequest.decision == "pending")
    )
    reply_counts = await grouped(Ticket.first_reply_route)
    return {
        "totals": {
            "tickets": await total(Ticket),
            "customers": await total(Customer),
            "orders": await total(Order),
            "products": await total(Product),
            "users": await total(User),
        },
        "pending_approvals": pending.scalar_one(),
        "tickets_by_first_reply": {
            "instant": reply_counts.get("instant", 0),
            "held": reply_counts.get("held", 0),
        },
        "tickets_by_status": await grouped(Ticket.status),
        "tickets_by_priority": await grouped(Ticket.priority),
        "tickets_by_category": await grouped(Ticket.category),
        "approvals_by_decision": await grouped(ApprovalRequest.decision),
    }
