from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class CustomerBase(BaseModel):
    customer_code: str
    full_name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    vip_level: Optional[str] = "普通"


class CustomerCreate(CustomerBase):
    password: Optional[str] = None


class CustomerUpdate(BaseModel):
    full_name: Optional[str] = None
    password: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    vip_level: Optional[str] = None


class CustomerRead(CustomerBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    registered_at: datetime
    created_at: datetime
    updated_at: datetime
