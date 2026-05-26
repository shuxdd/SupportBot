from typing import Optional

from pydantic import BaseModel


class LoginRequest(BaseModel):
    customer_code: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    customer_id: int
    customer_code: str
    full_name: str


class CustomerInfoResponse(BaseModel):
    id: int
    customer_code: str
    full_name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    vip_level: Optional[str] = None
