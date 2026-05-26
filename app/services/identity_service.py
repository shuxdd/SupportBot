from typing import Optional

from sqlalchemy.orm import Session

from app.db.models import Customer
from app.services import customer_service


def mask_phone(phone: Optional[str]) -> Optional[str]:
    if not phone or len(phone) < 7:
        return phone
    return f"{phone[:3]}****{phone[-4:]}"


def mask_email(email: Optional[str]) -> Optional[str]:
    if not email or "@" not in email:
        return email
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        return f"{local[0]}***@{domain}"
    return f"{local[0]}***{local[-1]}@{domain}"


def verify_customer_identity(
    db: Session,
    customer_code: str,
    phone: Optional[str] = None,
    email: Optional[str] = None,
) -> dict:
    customer = customer_service.get_customer_by_code(db, customer_code)
    if customer is None:
        return {
            "verified": False,
            "reason": "customer not found",
            "customer_code": customer_code,
        }

    if not phone and not email:
        return {
            "verified": False,
            "reason": "phone or email is required",
            "customer_code": customer_code,
        }

    phone_match = phone is not None and phone == customer.phone
    email_match = email is not None and email == customer.email

    verified = phone_match or email_match
    return {
        "verified": verified,
        "reason": "ok" if verified else "credential mismatch",
        "customer": serialize_customer_identity(customer),
    }


def serialize_customer_identity(customer: Customer) -> dict:
    return {
        "id": customer.id,
        "customer_code": customer.customer_code,
        "full_name": customer.full_name,
        "phone_masked": mask_phone(customer.phone),
        "email_masked": mask_email(customer.email),
        "vip_level": customer.vip_level,
    }
