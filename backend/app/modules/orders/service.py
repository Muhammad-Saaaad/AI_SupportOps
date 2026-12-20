from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import Order, OrderCheckout, Product
from backend.app.modules.orders.repository import OrderRepository
from backend.app.modules.orders.schemas import OrderCheckoutRequest, OrderCreate, OrderUpdate


class OrderService:
    def __init__(self, db: AsyncSession):
        self.repository = OrderRepository(db)

    async def get(self, order_id: str) -> Order:
        order = await self.repository.get(order_id)
        if order is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
        return order

    async def get_by_customer(self, customer_id: str, order_id: str) -> Order:
        order = await self.repository.get_by_customer(customer_id, order_id)
        if order is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
        return order

    async def list(
        self, customer_id: str | None, offset: int, limit: int
    ) -> list[Order]:
        return await self.repository.list(customer_id, offset, limit)

    async def list_by_customer_and_statuses(
        self, customer_id: str, statuses: Sequence[str], limit: int = 10
    ) -> list[Order]:
        return await self.repository.list_by_customer_and_statuses(
            customer_id, statuses, limit
        )

    async def create(self, payload: OrderCreate) -> Order:
        await self.repository.lock_creation()
        order_id = await self.repository.next_order_id()
        return await self.repository.create(
            Order(order_id=order_id, **payload.model_dump())
        )

    async def checkout(self, customer_id: str, payload: OrderCheckoutRequest) -> Order:
        request_id = str(payload.request_id)
        await self.repository.lock_creation()
        previous = await self.repository.get_checkout(customer_id, request_id)
        if previous is not None:
            if (previous.product_id, previous.quantity, previous.unit_price_pkr) != (
                payload.product_id, payload.quantity, payload.unit_price_pkr
            ):
                raise HTTPException(status.HTTP_409_CONFLICT, "This checkout request was already used")
            return previous.order

        total = payload.unit_price_pkr * payload.quantity
        if total > 2**31 - 1:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Order total is too large")

        reserved = await self.repository.reserve_stock(
            payload.product_id, payload.quantity, payload.unit_price_pkr
        )
        if not reserved:
            product = await self.repository.db.get(Product, payload.product_id)
            if product is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
            if product.price_pkr != payload.unit_price_pkr:
                raise HTTPException(status.HTTP_409_CONFLICT, "The price changed. Review the new total and try again.")
            raise HTTPException(status.HTTP_409_CONFLICT, "The requested quantity is no longer in stock.")

        order = Order(
            order_id=await self.repository.next_order_id(),
            customer_id=customer_id,
            product_id=payload.product_id,
            quantity=payload.quantity,
            total_pkr=total,
            order_status="placed",
            payment_status="pending",
            payment_method="cash_on_delivery",
            placed_at=datetime.now(timezone.utc),
        )
        self.repository.db.add(OrderCheckout(
            customer_id=customer_id,
            request_id=request_id,
            product_id=payload.product_id,
            quantity=payload.quantity,
            unit_price_pkr=payload.unit_price_pkr,
            order=order,
        ))
        # The order, checkout receipt, and stock reservation commit together.
        return await self.repository.create(order)

    async def update(self, order_id: str, payload: OrderUpdate) -> Order:
        order = await self.get(order_id)
        return await self.repository.update(
            order, payload.model_dump(exclude_unset=True)
        )

    async def delete(self, order_id: str) -> None:
        order = await self.get(order_id)
        await self.repository.delete(order)
