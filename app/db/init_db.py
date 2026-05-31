from sqlalchemy import inspect, text

from app.db.base import Base
from app.db.models import (
    Conversation,
    ConversationMemory,
    Customer,
    MemoryEvent,
    MemoryPreference,
    Notification,
    Order,
    PolicyDocument,
    Product,
    Ticket,
    UserProfile,
)
from app.db.session import engine


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    _ensure_columns()


def _ensure_columns() -> None:
    inspector = inspect(engine)
    with engine.begin() as connection:
        # conversation_memories.multimodal_payload
        conv_columns = {col["name"] for col in inspector.get_columns("conversation_memories")}
        if "multimodal_payload" not in conv_columns:
            connection.execute(
                text("ALTER TABLE conversation_memories ADD COLUMN multimodal_payload TEXT")
            )

        # conversation_memories.tool_outputs
        if "tool_outputs" not in conv_columns:
            connection.execute(
                text("ALTER TABLE conversation_memories ADD COLUMN tool_outputs TEXT")
            )

        # conversation_memories.conversation_id
        if "conversation_id" not in conv_columns:
            connection.execute(
                text("ALTER TABLE conversation_memories ADD COLUMN conversation_id INTEGER REFERENCES conversations(id)")
            )

        # customers.password_hash
        cust_columns = {col["name"] for col in inspector.get_columns("customers")}
        if "password_hash" not in cust_columns:
            connection.execute(
                text("ALTER TABLE customers ADD COLUMN password_hash VARCHAR(128)")
            )
