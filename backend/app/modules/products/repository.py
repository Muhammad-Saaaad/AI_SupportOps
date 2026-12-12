from sqlalchemy import func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import Product


class ProductRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get(self, product_id: str) -> Product | None:
        return await self.db.get(Product, product_id)

    async def find_mentioned_in_text(self, text: str) -> Product | None:
        result = await self.db.execute(
            select(Product)
            .where(func.lower(literal(text)).contains(func.lower(Product.name)))
            .order_by(func.length(Product.name).desc(), Product.product_id)
            .limit(2)
        )
        products = list(result.scalars().all())
        if not products:
            return None
        if len(products) > 1 and len(products[0].name) == len(products[1].name):
            raise ValueError(
                "The message mentions multiple products with equally specific names"
            )
        return products[0]

    async def list(self, offset: int = 0, limit: int = 100) -> list[Product]:
        result = await self.db.execute(
            select(Product).offset(offset).limit(limit).order_by(Product.product_id)
        )
        return list(result.scalars().all())

    async def create(self, product: Product) -> Product:
        self.db.add(product)
        await self.db.commit()
        await self.db.refresh(product)
        return product

    async def update(self, product: Product, values: dict) -> Product:
        for field, value in values.items():
            setattr(product, field, value)
        await self.db.commit()
        await self.db.refresh(product)
        return product

    async def delete(self, product: Product) -> None:
        await self.db.delete(product)
        await self.db.commit()
