from sqlalchemy import inspect, text

from app.db.base import Base
from app.db.models import (
    ConversationMemory,
    Customer,
    MemoryEvent,
    MemoryPreference,
    Order,
    PolicyDocument,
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

        # customers.password_hash
        cust_columns = {col["name"] for col in inspector.get_columns("customers")}
        if "password_hash" not in cust_columns:
            connection.execute(
                text("ALTER TABLE customers ADD COLUMN password_hash VARCHAR(128)")
            )
