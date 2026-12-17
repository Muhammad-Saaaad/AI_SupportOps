from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.models import User
from backend.db.session import get_db
from backend.app.modules.auth.dependencies import get_current_user, require_admin
from backend.app.modules.customers.schemas import (
    CustomerCreate,
    CustomerResponse,
    CustomerUpdate,
)
from backend.app.modules.customers.service import CustomerService

router = APIRouter(prefix="/customers", tags=["Customers"])


@router.post("", response_model=CustomerResponse, status_code=status.HTTP_201_CREATED)
async def create_customer(
    payload: CustomerCreate,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    return await CustomerService(db).create(payload)


@router.get("", response_model=list[CustomerResponse])
async def list_customers(
    offset: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    return await CustomerService(db).list(offset, limit)


@router.get("/{customer_id}", response_model=CustomerResponse)
async def get_customer(
    customer_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if user.role != "admin" and user.customer_id != customer_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Customer not found")
    return await CustomerService(db).get(customer_id)


@router.patch("/{customer_id}", response_model=CustomerResponse)
async def update_customer(
    customer_id: str,
    payload: CustomerUpdate,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    return await CustomerService(db).update(customer_id, payload)


@router.delete("/{customer_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_customer(
    customer_id: str,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    await CustomerService(db).delete(customer_id)
