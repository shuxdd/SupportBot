from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Customer, MemoryPreference
from app.schemas.memory_preference import MemoryPreferenceUpsert


def get_memory_preference_by_customer_id(
    db: Session, customer_id: int
) -> Optional[MemoryPreference]:
    stmt = select(MemoryPreference).where(MemoryPreference.customer_id == customer_id)
    return db.scalar(stmt)


def get_memory_preference_by_customer_code(
    db: Session, customer_code: str
) -> Optional[MemoryPreference]:
    stmt = (
        select(MemoryPreference)
        .join(Customer, Customer.id == MemoryPreference.customer_id)
        .where(Customer.customer_code == customer_code)
    )
    return db.scalar(stmt)


def upsert_memory_preference(
    db: Session, payload: MemoryPreferenceUpsert
) -> MemoryPreference:
    memory_preference = get_memory_preference_by_customer_id(db, payload.customer_id)
    if memory_preference is None:
        memory_preference = MemoryPreference(customer_id=payload.customer_id)

    for field, value in payload.model_dump().items():
        if field == "customer_id":
            continue
        setattr(memory_preference, field, value)

    db.add(memory_preference)
    db.commit()
    db.refresh(memory_preference)
    return memory_preference
