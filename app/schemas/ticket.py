from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class TicketBase(BaseModel):
    customer_id: int
    ticket_code: str
    issue_type: str
    priority: str = "medium"
    status: str = "open"
    subject: str
    description: Optional[str] = None
    assigned_agent: Optional[str] = None
    resolution: Optional[str] = None


class TicketCreate(TicketBase):
    pass


class TicketUpdate(BaseModel):
    issue_type: Optional[str] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    subject: Optional[str] = None
    description: Optional[str] = None
    assigned_agent: Optional[str] = None
    resolution: Optional[str] = None


class TicketRead(TicketBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime
