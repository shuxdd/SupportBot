from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db.models import Notification
from app.schemas.notification import NotificationCreate


def create_notification(db: Session, payload: NotificationCreate) -> Notification:
    notification = Notification(**payload.model_dump())
    db.add(notification)
    db.commit()
    db.refresh(notification)
    return notification


def get_unread_notifications(
    db: Session,
    customer_id: int,
    limit: int = 20,
) -> list[Notification]:
    stmt = (
        select(Notification)
        .where(Notification.customer_id == customer_id, Notification.is_read == False)
        .order_by(Notification.created_at.desc())
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


def get_all_notifications(
    db: Session,
    customer_id: int,
    limit: int = 50,
) -> list[Notification]:
    stmt = (
        select(Notification)
        .where(Notification.customer_id == customer_id)
        .order_by(Notification.created_at.desc())
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


def mark_read(db: Session, notification_id: int, customer_id: int) -> bool:
    stmt = (
        update(Notification)
        .where(Notification.id == notification_id, Notification.customer_id == customer_id)
        .values(is_read=True)
    )
    result = db.execute(stmt)
    db.commit()
    return result.rowcount > 0


def mark_all_read(db: Session, customer_id: int) -> int:
    stmt = (
        update(Notification)
        .where(Notification.customer_id == customer_id, Notification.is_read == False)
        .values(is_read=True)
    )
    result = db.execute(stmt)
    db.commit()
    return result.rowcount
