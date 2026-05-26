from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Customer, Ticket
from app.schemas.ticket import TicketCreate, TicketUpdate


def create_ticket(db: Session, payload: TicketCreate) -> Ticket:
    ticket = Ticket(**payload.model_dump(exclude_none=True))
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return ticket


def get_ticket_by_id(db: Session, ticket_id: int) -> Optional[Ticket]:
    return db.get(Ticket, ticket_id)


def list_tickets(
    db: Session,
    customer_id: Optional[int] = None,
    limit: Optional[int] = None,
    status_filter: Optional[str] = None,
) -> list[Ticket]:
    stmt = select(Ticket).order_by(Ticket.created_at.desc())
    if customer_id is not None:
        stmt = stmt.where(Ticket.customer_id == customer_id)
    if status_filter is not None:
        stmt = stmt.where(Ticket.status == status_filter)
    if limit is not None and limit > 0:
        stmt = stmt.limit(limit)
    return list(db.scalars(stmt).all())


def update_ticket(
    db: Session, ticket: Ticket, payload: TicketUpdate
) -> Ticket:
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(ticket, field, value)
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return ticket


def customer_exists(db: Session, customer_id: int) -> bool:
    return db.get(Customer, customer_id) is not None
