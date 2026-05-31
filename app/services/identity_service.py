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


def serialize_customer_identity(customer: Customer) -> dict:
    return {
        "id": customer.id,
        "customer_code": customer.customer_code,
        "full_name": customer.full_name,
        "phone_masked": mask_phone(customer.phone),
        "email_masked": mask_email(customer.email),
        "vip_level": customer.vip_level,
    }
