from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class PolicyDocumentCreate(BaseModel):
    title: str
    content: str
    category: str
    tags: Optional[str] = None


class PolicyDocumentRead(BaseModel):
    model_config = {"from_attributes": True}

    id: int
    title: str
    content: str
    category: str
    tags: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class PolicyDocumentSearchRequest(BaseModel):
    query: str
    top_n: int = Field(default=5, ge=1, le=20)


class PolicyDocumentSearchItem(BaseModel):
    document: PolicyDocumentRead
    retrieval_score: float
    retrieval_label: str


class PolicyDocumentSearchResponse(BaseModel):
    query: str
    top_n: int
    results: list[PolicyDocumentSearchItem]
