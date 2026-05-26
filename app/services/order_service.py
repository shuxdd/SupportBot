from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Customer, Order
from app.schemas.order import OrderCreate, OrderUpdate


def create_order(db: Session, payload: OrderCreate) -> Order:
    order = Order(**payload.model_dump(exclude_none=True))
    db.add(order)
    db.commit()
    db.refresh(order)
    return order


def get_order_by_id(db: Session, order_id: int) -> Optional[Order]:
    return db.get(Order, order_id)


def list_orders(
    db: Session,
    customer_id: Optional[int] = None,
    limit: Optional[int] = None,
    status_filter: Optional[str] = None,
) -> list[Order]:
    stmt = select(Order).order_by(Order.order_date.desc())
    if customer_id is not None:
        stmt = stmt.where(Order.customer_id == customer_id)
    if status_filter is not None:
        stmt = stmt.where(Order.order_status == status_filter)
    if limit is not None and limit > 0:
        stmt = stmt.limit(limit)
    return list(db.scalars(stmt).all())


def update_order(
    db: Session, order: Order, payload: OrderUpdate
) -> Order:
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(order, field, value)
    db.add(order)
    db.commit()
    db.refresh(order)
    return order


def customer_exists(db: Session, customer_id: int) -> bool:
    return db.get(Customer, customer_id) is not None
