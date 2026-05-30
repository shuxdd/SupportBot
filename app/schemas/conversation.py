from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class ConversationCreate(BaseModel):
    title: str = "新会话"


class ConversationRead(BaseModel):
    id: int
    customer_id: int
    title: str
    created_at: datetime
    updated_at: datetime
    message_count: int = 0

    model_config = {"from_attributes": True}


class ConversationListResponse(BaseModel):
    conversations: list[ConversationRead]


class ConversationMessageRead(BaseModel):
    role: str
    content: str
    image_url: Optional[str] = None
    created_at: Optional[datetime] = None


class ConversationDetailResponse(BaseModel):
    conversation: ConversationRead
    messages: list[ConversationMessageRead]


class ConversationUpdateTitle(BaseModel):
    title: str
