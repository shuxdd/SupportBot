from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class OrderBase(BaseModel):
    customer_id: int
    order_code: str
    order_status: str = "pending"
    total_amount: Optional[float] = None
    product_name: str
    quantity: int = 1
    order_date: Optional[datetime] = None
    shipping_address: Optional[str] = None
    shipping_company: Optional[str] = None
    tracking_number: Optional[str] = None
    remark: Optional[str] = None


class OrderCreate(OrderBase):
    pass


class OrderUpdate(BaseModel):
    order_status: Optional[str] = None
    total_amount: Optional[float] = None
    product_name: Optional[str] = None
    quantity: Optional[int] = None
    shipping_address: Optional[str] = None
    shipping_company: Optional[str] = None
    tracking_number: Optional[str] = None
    remark: Optional[str] = None


class OrderRead(OrderBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_date: datetime
    created_at: datetime
    updated_at: datetime
