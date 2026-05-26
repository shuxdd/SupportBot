from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Customer
from app.schemas.customer import CustomerCreate, CustomerUpdate
from app.services.auth_service import hash_password


def create_customer(db: Session, payload: CustomerCreate) -> Customer:
    data = payload.model_dump()
    password = data.pop("password", None)
    customer = Customer(**data)
    if password:
        customer.password_hash = hash_password(password)
    db.add(customer)
    db.commit()
    db.refresh(customer)
    return customer


def list_customers(db: Session) -> list[Customer]:
    return list(db.scalars(select(Customer).order_by(Customer.id.desc())).all())


def get_customer_by_id(db: Session, customer_id: int) -> Optional[Customer]:
    return db.get(Customer, customer_id)


def get_customer_by_code(db: Session, customer_code: str) -> Optional[Customer]:
    stmt = select(Customer).where(Customer.customer_code == customer_code)
    return db.scalar(stmt)


def get_customer_by_phone(db: Session, phone: str) -> Optional[Customer]:
    stmt = select(Customer).where(Customer.phone == phone)
    return db.scalar(stmt)


def get_customer_by_email(db: Session, email: str) -> Optional[Customer]:
    stmt = select(Customer).where(Customer.email == email)
    return db.scalar(stmt)


def update_customer(
    db: Session, customer: Customer, payload: CustomerUpdate
) -> Customer:
    data = payload.model_dump(exclude_unset=True)
    password = data.pop("password", None)
    for field, value in data.items():
        setattr(customer, field, value)
    if password:
        customer.password_hash = hash_password(password)
    db.add(customer)
    db.commit()
    db.refresh(customer)
    return customer
