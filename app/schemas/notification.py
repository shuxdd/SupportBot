from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class NotificationCreate(BaseModel):
    customer_id: int
    notification_type: str
    title: str
    content: str
    related_order_code: Optional[str] = None


class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_id: int
    notification_type: str
    title: str
    content: str
    related_order_code: Optional[str] = None
    is_read: bool
    created_at: datetime
