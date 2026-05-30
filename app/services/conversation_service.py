from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Conversation, ConversationMemory
from app.schemas.conversation import ConversationCreate, ConversationUpdateTitle


def create_conversation(
    db: Session, customer_id: int, payload: ConversationCreate
) -> Conversation:
    conversation = Conversation(
        customer_id=customer_id,
        title=payload.title,
    )
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


def list_conversations(
    db: Session, customer_id: int
) -> list[dict]:
    stmt = (
        select(
            Conversation,
            func.count(ConversationMemory.id).label("message_count"),
        )
        .outerjoin(
            ConversationMemory,
            ConversationMemory.conversation_id == Conversation.id,
        )
        .where(Conversation.customer_id == customer_id)
        .group_by(Conversation.id)
        .order_by(Conversation.updated_at.desc())
    )
    rows = db.execute(stmt).all()
    return [
        {
            "id": conv.id,
            "customer_id": conv.customer_id,
            "title": conv.title,
            "created_at": conv.created_at,
            "updated_at": conv.updated_at,
            "message_count": count,
        }
        for conv, count in rows
    ]


def get_conversation(
    db: Session, conversation_id: int, customer_id: int
) -> Optional[Conversation]:
    stmt = select(Conversation).where(
        Conversation.id == conversation_id,
        Conversation.customer_id == customer_id,
    )
    return db.scalar(stmt)


def get_conversation_messages(
    db: Session, conversation_id: int
) -> list[ConversationMemory]:
    stmt = (
        select(ConversationMemory)
        .where(ConversationMemory.conversation_id == conversation_id)
        .order_by(ConversationMemory.created_at.asc(), ConversationMemory.id.asc())
    )
    return list(db.scalars(stmt).all())


def update_conversation_title(
    db: Session, conversation: Conversation, payload: ConversationUpdateTitle
) -> Conversation:
    conversation.title = payload.title
    db.commit()
    db.refresh(conversation)
    return conversation


def delete_conversation(db: Session, conversation: Conversation) -> None:
    db.delete(conversation)
    db.commit()


def touch_conversation(db: Session, conversation_id: int) -> None:
    stmt = select(Conversation).where(Conversation.id == conversation_id)
    conversation = db.scalar(stmt)
    if conversation:
        conversation.updated_at = func.now()
        db.commit()


def update_title_if_first_message(
    db: Session, conversation_id: int, message: str
) -> None:
    """Update conversation title with first 20 chars of the first user message."""
    stmt = select(Conversation).where(Conversation.id == conversation_id)
    conversation = db.scalar(stmt)
    if conversation and conversation.title == "新会话":
        title = message[:20] + ("..." if len(message) > 20 else "")
        conversation.title = title
        db.commit()
