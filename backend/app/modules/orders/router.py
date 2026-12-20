from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import User
from backend.db.session import get_db
from backend.app.modules.auth.dependencies import get_current_user, require_admin
from backend.app.modules.orders.schemas import OrderCheckoutRequest, OrderCreate, OrderResponse, OrderUpdate
from backend.app.modules.orders.service import OrderService

router = APIRouter(prefix="/orders", tags=["Orders"])


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def create_order(
    payload: OrderCreate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    return await OrderService(db).create(payload)


@router.post("/checkout", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def checkout_order(
    payload: OrderCheckoutRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if user.role != "customer" or not user.customer_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Sign in as a customer to place an order")
    return await OrderService(db).checkout(user.customer_id, payload)


@router.get("", response_model=list[OrderResponse])
async def list_orders(
    customer_id: str | None = None,
    offset: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if user.role != "admin":
        customer_id = user.customer_id
        if customer_id is None:
            return []
    return await OrderService(db).list(customer_id, offset, limit)


@router.get("/{order_id}", response_model=OrderResponse)
async def get_order(
    order_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    service = OrderService(db)
    if user.role == "admin":
        return await service.get(order_id)
    # Policy P-01: knowing an order number is not enough; it must be theirs.
    if user.customer_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
    return await service.get_by_customer(user.customer_id, order_id)


@router.patch("/{order_id}", response_model=OrderResponse)
async def update_order(
    order_id: str,
    payload: OrderUpdate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    return await OrderService(db).update(order_id, payload)


@router.delete("/{order_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_order(
    order_id: str,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    await OrderService(db).delete(order_id)
