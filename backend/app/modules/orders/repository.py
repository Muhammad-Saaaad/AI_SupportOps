from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.db.ids import next_prefixed_id
from backend.db.models import Order, OrderCheckout, Product


ORDER_CREATION_LOCK = 1245786198


class OrderRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get(self, order_id: str) -> Order | None:
        return await self.db.get(Order, order_id)

    async def get_by_customer(self, customer_id: str, order_id: str) -> Order | None:
        statement = select(Order).where(Order.customer_id == customer_id, Order.order_id == order_id)
        result = await self.db.execute(statement)
        return result.scalar_one_or_none()

    async def list(
        self, customer_id: str | None = None, offset: int = 0, limit: int = 100
    ) -> list[Order]:
        statement = select(Order).offset(offset).limit(limit).order_by(Order.order_id)
        if customer_id:
            statement = statement.where(Order.customer_id == customer_id)
        result = await self.db.execute(statement)
        return list(result.scalars().all())

    async def list_by_customer_and_statuses(
        self, customer_id: str, statuses: Sequence[str], limit: int = 10
    ) -> list[Order]:
        if not statuses:
            return []

        statement = (
            select(Order)
            .where(
                Order.customer_id == customer_id,
                Order.order_status.in_(statuses),
            )
            .order_by(Order.placed_at.desc(), Order.order_id)
            .limit(limit)
        )
        result = await self.db.execute(statement)
        return list(result.scalars().all())

    async def lock_creation(self) -> None:
        if self.db.get_bind().dialect.name == "postgresql":
            # Serialize reads of the next CN- number until the order commits.
            await self.db.execute(select(func.pg_advisory_xact_lock(ORDER_CREATION_LOCK)))

    async def next_order_id(self) -> str:
        return await next_prefixed_id(self.db, Order, Order.order_id, "CN-", 5)

    async def get_checkout(self, customer_id: str, request_id: str) -> OrderCheckout | None:
        statement = (
            select(OrderCheckout)
            .options(selectinload(OrderCheckout.order))
            .where(OrderCheckout.customer_id == customer_id, OrderCheckout.request_id == request_id)
        )
        return await self.db.scalar(statement)

    async def reserve_stock(self, product_id: str, quantity: int, unit_price_pkr: int) -> bool:
        result = await self.db.execute(
            update(Product)
            .where(
                Product.product_id == product_id,
                Product.price_pkr == unit_price_pkr,
                Product.stock_units >= quantity,
            )
            .values(stock_units=Product.stock_units - quantity)
            .returning(Product.product_id)
        )
        return result.scalar_one_or_none() is not None

    async def create(self, order: Order) -> Order:
        self.db.add(order)
        await self.db.commit()
        await self.db.refresh(order)
        return order

    async def update(self, order: Order, values: dict) -> Order:
        for field, value in values.items():
            setattr(order, field, value)
        await self.db.commit()
        await self.db.refresh(order)
        return order

    async def delete(self, order: Order) -> None:
        await self.db.delete(order)
        await self.db.commit()
