import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Customer
from app.db.session import get_db
from app.schemas.auth import CustomerInfoResponse, LoginRequest, LoginResponse
from app.services.auth_service import (
    create_access_token,
    get_current_customer,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Auth"])
logger = logging.getLogger("uvicorn.error")


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    stmt = select(Customer).where(Customer.customer_code == payload.customer_code)
    customer = db.scalar(stmt)

    if customer is None:
        raise HTTPException(status_code=401, detail="客户编号不存在")

    if customer.password_hash is None:
        raise HTTPException(status_code=401, detail="该客户未设置密码，请联系管理员")

    if not verify_password(payload.password, customer.password_hash):
        raise HTTPException(status_code=401, detail="密码错误")

    token = create_access_token(customer.id)
    return LoginResponse(
        access_token=token,
        customer_id=customer.id,
        customer_code=customer.customer_code,
        full_name=customer.full_name,
    )


@router.get("/me", response_model=CustomerInfoResponse)
def get_me(
    customer: Customer = Depends(get_current_customer),
):
    if customer is None:
        raise HTTPException(status_code=401, detail="未登录或登录已过期")
    return CustomerInfoResponse(
        id=customer.id,
        customer_code=customer.customer_code,
        full_name=customer.full_name,
        phone=customer.phone,
        email=customer.email,
        vip_level=customer.vip_level,
    )
