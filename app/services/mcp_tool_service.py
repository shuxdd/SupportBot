from datetime import datetime
from typing import Optional
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Customer, Order, Product, Ticket
from app.schemas.notification import NotificationCreate
from app.schemas.order import OrderCreate
from app.schemas.ticket import TicketCreate
from app.services import (
    customer_service,
    identity_service,
    knowledge_base_service,
    notification_service,
    order_service,
    product_service,
    ticket_service,
)


def serialize_customer(customer: Customer) -> dict:
    return {
        "id": customer.id,
        "customer_code": customer.customer_code,
        "full_name": customer.full_name,
        "phone": customer.phone,
        "email": customer.email,
        "address": customer.address,
        "vip_level": customer.vip_level,
        "registered_at": customer.registered_at.isoformat(),
        "created_at": customer.created_at.isoformat(),
        "updated_at": customer.updated_at.isoformat(),
    }


def serialize_order(order: Order) -> dict:
    return {
        "id": order.id,
        "customer_id": order.customer_id,
        "order_code": order.order_code,
        "order_status": order.order_status,
        "total_amount": order.total_amount,
        "product_name": order.product_name,
        "quantity": order.quantity,
        "order_date": order.order_date.isoformat(),
        "shipping_address": order.shipping_address,
        "shipping_company": order.shipping_company,
        "tracking_number": order.tracking_number,
        "remark": order.remark,
        "created_at": order.created_at.isoformat(),
        "updated_at": order.updated_at.isoformat(),
    }


def serialize_ticket(ticket: Ticket) -> dict:
    return {
        "id": ticket.id,
        "customer_id": ticket.customer_id,
        "ticket_code": ticket.ticket_code,
        "issue_type": ticket.issue_type,
        "priority": ticket.priority,
        "status": ticket.status,
        "subject": ticket.subject,
        "description": ticket.description,
        "assigned_agent": ticket.assigned_agent,
        "resolution": ticket.resolution,
        "created_at": ticket.created_at.isoformat(),
        "updated_at": ticket.updated_at.isoformat(),
    }


def serialize_product(product: Product) -> dict:
    return {
        "id": product.id,
        "product_code": product.product_code,
        "name": product.name,
        "category": product.category,
        "price": product.price,
        "original_price": product.original_price,
        "stock_quantity": product.stock_quantity,
        "description": product.description,
        "specs": product.specs,
        "image_url": product.image_url,
        "is_active": product.is_active,
        "created_at": product.created_at.isoformat(),
        "updated_at": product.updated_at.isoformat(),
    }


STATUS_LABELS = {
    "pending": "待付款",
    "paid": "已付款",
    "shipped": "已发货",
    "delivered": "已签收",
    "refunding": "退款中",
    "cancelled": "已取消",
}


def _notify_order_status(
    db: Session,
    order: Order,
    old_status: str,
    new_status: str,
) -> None:
    old_label = STATUS_LABELS.get(old_status, old_status)
    new_label = STATUS_LABELS.get(new_status, new_status)
    notification_service.create_notification(db, NotificationCreate(
        customer_id=order.customer_id,
        notification_type="order_status",
        title=f"订单状态变更：{order.order_code}",
        content=f"您的订单 {order.order_code}（{order.product_name}）状态已从「{old_label}」变更为「{new_label}」。",
        related_order_code=order.order_code,
    ))


def search_products(
    db: Session,
    query: Optional[str] = None,
    category: Optional[str] = None,
    limit: int = 5,
) -> dict:
    products = product_service.search_products(db, query=query, category=category, limit=limit)
    return {
        "found": bool(products),
        "count": len(products),
        "products": [serialize_product(p) for p in products],
    }


def get_product_details(
    db: Session,
    product_code: str,
) -> dict:
    product = product_service.get_product_by_code(db, product_code)
    if product is None:
        return {"found": False, "reason": "product not found", "product_code": product_code}
    return {"found": True, "product": serialize_product(product)}


def get_customer_profile(
    db: Session,
    customer_id: Optional[int] = None,
    customer_code: Optional[str] = None,
) -> dict:
    customer = None
    if customer_id is not None:
        customer = customer_service.get_customer_by_id(db, customer_id)
    elif customer_code is not None:
        customer = customer_service.get_customer_by_code(db, customer_code)

    if customer is None:
        return {"found": False, "reason": "customer not found"}

    return {"found": True, "customer": serialize_customer(customer)}


def get_customer_orders(
    db: Session,
    customer_id: Optional[int] = None,
    customer_code: Optional[str] = None,
    status_filter: Optional[str] = None,
    limit: Optional[int] = None,
) -> dict:
    customer = _resolve_customer(db, customer_id=customer_id, customer_code=customer_code)
    if customer is None:
        return {"found": False, "reason": "customer not found", "orders": []}

    orders = order_service.list_orders(
        db,
        customer_id=customer.id,
        limit=limit,
        status_filter=status_filter,
    )
    return {
        "found": True,
        "customer": identity_service.serialize_customer_identity(customer),
        "count": len(orders),
        "orders": [serialize_order(item) for item in orders],
    }


def get_customer_tickets(
    db: Session,
    customer_id: Optional[int] = None,
    customer_code: Optional[str] = None,
    status_filter: Optional[str] = None,
    limit: Optional[int] = None,
) -> dict:
    customer = _resolve_customer(db, customer_id=customer_id, customer_code=customer_code)
    if customer is None:
        return {"found": False, "reason": "customer not found", "tickets": []}

    tickets = ticket_service.list_tickets(
        db,
        customer_id=customer.id,
        limit=limit,
        status_filter=status_filter,
    )
    return {
        "found": True,
        "customer": identity_service.serialize_customer_identity(customer),
        "count": len(tickets),
        "tickets": [serialize_ticket(item) for item in tickets],
    }


def track_shipment(
    db: Session,
    order_code: str,
) -> dict:
    stmt = select(Order).where(Order.order_code == order_code)
    order = db.scalar(stmt)
    if order is None:
        return {"found": False, "reason": "order not found", "order_code": order_code}

    if not order.shipping_company or not order.tracking_number:
        return {
            "found": True,
            "order_code": order.order_code,
            "order_status": order.order_status,
            "shipping_company": None,
            "tracking_number": None,
            "message": "该订单尚未发货或无物流信息",
        }

    return {
        "found": True,
        "order_code": order.order_code,
        "order_status": order.order_status,
        "shipping_company": order.shipping_company,
        "tracking_number": order.tracking_number,
        "shipping_address": order.shipping_address,
        "product_name": order.product_name,
    }


def search_knowledge_base(
    db: Session,
    query: str,
    limit: int = 5,
) -> dict:
    results = knowledge_base_service.search_documents(db, query, top_n=limit)
    items = []
    for item in results:
        doc = item["document"]
        items.append({
            "document_id": doc.id,
            "title": doc.title,
            "category": doc.category,
            "content": doc.content,
            "score": item["retrieval_score"],
        })
    return {"found": bool(items), "count": len(items), "results": items}


def transfer_to_human(
    db: Session,
    customer_code: str,
    issue_summary: str,
    reason: str,
    priority: str = "medium",
    context: Optional[str] = None,
) -> dict:
    customer = customer_service.get_customer_by_code(db, customer_code)
    if customer is None:
        return {"handoff": False, "reason": "customer not found"}

    ticket = ticket_service.create_ticket(db, TicketCreate(
        customer_id=customer.id,
        ticket_code=f"HF{datetime.utcnow().strftime('%Y%m%d')}{uuid4().hex[:6].upper()}",
        issue_type="handoff_request",
        priority=priority,
        status="open",
        subject=f"人工客服转接：{issue_summary[:100]}",
        description=f"转接原因：{reason}\n问题摘要：{issue_summary}\n上下文：{context or '无'}",
    ))
    return {
        "handoff": True,
        "ticket_id": ticket.id,
        "ticket_code": ticket.ticket_code,
        "priority": ticket.priority,
        "message": "已为您转接人工客服，请稍候。",
    }


def create_order(
    db: Session,
    product_name: str,
    customer_id: Optional[int] = None,
    customer_code: Optional[str] = None,
    quantity: int = 1,
    total_amount: Optional[float] = None,
    shipping_address: Optional[str] = None,
    remark: Optional[str] = None,
) -> dict:
    customer = _resolve_customer(db, customer_id=customer_id, customer_code=customer_code)
    if customer is None:
        return {"success": False, "reason": "customer not found"}

    order_code = f"ORD{datetime.utcnow().strftime('%Y%m%d%H%M%S')}{uuid4().hex[:4].upper()}"
    order = order_service.create_order(db, OrderCreate(
        customer_id=customer.id,
        order_code=order_code,
        product_name=product_name,
        quantity=quantity,
        total_amount=total_amount,
        shipping_address=shipping_address or customer.address,
        remark=remark,
    ))
    return {
        "success": True,
        "order": serialize_order(order),
    }


def update_order(
    db: Session,
    order_code: str,
    order_status: Optional[str] = None,
    total_amount: Optional[float] = None,
    product_name: Optional[str] = None,
    quantity: Optional[int] = None,
    shipping_address: Optional[str] = None,
    shipping_company: Optional[str] = None,
    tracking_number: Optional[str] = None,
    remark: Optional[str] = None,
) -> dict:
    from sqlalchemy import select as sa_select
    stmt = sa_select(Order).where(Order.order_code == order_code)
    order = db.scalar(stmt)
    if order is None:
        return {"success": False, "reason": "order not found", "order_code": order_code}

    fields = {}
    if order_status is not None:
        fields["order_status"] = order_status
    if total_amount is not None:
        fields["total_amount"] = total_amount
    if product_name is not None:
        fields["product_name"] = product_name
    if quantity is not None:
        fields["quantity"] = quantity
    if shipping_address is not None:
        fields["shipping_address"] = shipping_address
    if shipping_company is not None:
        fields["shipping_company"] = shipping_company
    if tracking_number is not None:
        fields["tracking_number"] = tracking_number
    if remark is not None:
        fields["remark"] = remark

    if not fields:
        return {"success": False, "reason": "no fields to update"}

    old_status = order.order_status
    from app.schemas.order import OrderUpdate
    updated = order_service.update_order(db, order, OrderUpdate(**fields))

    if "order_status" in fields and fields["order_status"] != old_status:
        _notify_order_status(db, updated, old_status, fields["order_status"])

    return {"success": True, "order": serialize_order(updated)}


def cancel_order(
    db: Session,
    order_code: str,
    reason: Optional[str] = None,
) -> dict:
    from sqlalchemy import select as sa_select
    stmt = sa_select(Order).where(Order.order_code == order_code)
    order = db.scalar(stmt)
    if order is None:
        return {"success": False, "reason": "order not found", "order_code": order_code}

    cancellable_statuses = {"pending", "paid"}
    if order.order_status not in cancellable_statuses:
        return {
            "success": False,
            "reason": f"订单状态为 {order.order_status}，无法取消",
            "order_code": order_code,
            "current_status": order.order_status,
        }

    from app.schemas.order import OrderUpdate
    remark_parts = []
    if order.remark:
        remark_parts.append(order.remark)
    if reason:
        remark_parts.append(f"取消原因：{reason}")
    old_status = order.order_status
    updated = order_service.update_order(db, order, OrderUpdate(
        order_status="cancelled",
        remark="；".join(remark_parts) if remark_parts else None,
    ))
    _notify_order_status(db, updated, old_status, "cancelled")
    return {"success": True, "order": serialize_order(updated)}


def confirm_payment(
    db: Session,
    order_code: str,
    payment_method: Optional[str] = None,
) -> dict:
    from sqlalchemy import select as sa_select
    stmt = sa_select(Order).where(Order.order_code == order_code)
    order = db.scalar(stmt)
    if order is None:
        return {"success": False, "reason": "order not found", "order_code": order_code}

    if order.order_status != "pending":
        return {
            "success": False,
            "reason": f"订单状态为 {order.order_status}，非待付款状态无法确认付款",
            "order_code": order_code,
            "current_status": order.order_status,
        }

    remark_parts = []
    if order.remark:
        remark_parts.append(order.remark)
    if payment_method:
        remark_parts.append(f"付款方式：{payment_method}")
    from app.schemas.order import OrderUpdate
    updated = order_service.update_order(db, order, OrderUpdate(
        order_status="paid",
        remark="；".join(remark_parts) if remark_parts else None,
    ))
    _notify_order_status(db, updated, "pending", "paid")
    return {"success": True, "order": serialize_order(updated)}


def verify_customer(
    db: Session,
    customer_code: str,
    phone: Optional[str] = None,
    email: Optional[str] = None,
) -> dict:
    return identity_service.verify_customer_identity(
        db,
        customer_code=customer_code,
        phone=phone,
        email=email,
    )


def _resolve_customer(
    db: Session,
    customer_id: Optional[int] = None,
    customer_code: Optional[str] = None,
) -> Optional[Customer]:
    if customer_id is not None:
        return customer_service.get_customer_by_id(db, customer_id)
    if customer_code is not None:
        return customer_service.get_customer_by_code(db, customer_code)
    return None
