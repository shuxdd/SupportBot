from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class ProductBase(BaseModel):
    product_code: str
    name: str
    category: str
    price: float
    original_price: Optional[float] = None
    stock_quantity: int = 0
    description: Optional[str] = None
    specs: Optional[str] = None
    image_url: Optional[str] = None
    is_active: bool = True


class ProductCreate(ProductBase):
    pass


class ProductUpdate(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    price: Optional[float] = None
    original_price: Optional[float] = None
    stock_quantity: Optional[int] = None
    description: Optional[str] = None
    specs: Optional[str] = None
    image_url: Optional[str] = None
    is_active: Optional[bool] = None


class ProductRead(ProductBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: datetime
    updated_at: datetime


class ProductSearchRequest(BaseModel):
    query: Optional[str] = None
    category: Optional[str] = None
    limit: int = Field(default=5, ge=1, le=20)
