from datetime import datetime
from typing import Optional
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Customer, Order, Ticket
from app.schemas.ticket import TicketCreate
from app.services import (
    customer_service,
    identity_service,
    knowledge_base_service,
    order_service,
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


def check_refund_policy(db: Session) -> dict:
    results = knowledge_base_service.search_documents(db, "退货退款政策", top_n=1)
    if results:
        doc = results[0]["document"]
        return {"found": True, "policy": doc.content, "source": doc.title}
    return {
        "found": True,
        "policy": (
            "【退货退款政策】\n"
            "1. 商品签收后 7 天内支持无理由退货（不影响二次销售）。\n"
            "2. 质量问题可在签收后 15 天内申请免费退换货。\n"
            "3. 已发货未签收的订单申请退款，需承担退件运费。\n"
            "4. 虚拟商品、定制商品不支持无理由退货。\n"
            "5. 退款将在商家确认后 1-3 个工作日内原路返回。\n"
            "6. 如遇促销活动商品，退货政策以活动页面说明为准。"
        ),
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
            "snippet": doc.content[:200] + ("..." if len(doc.content) > 200 else ""),
            "score": item["retrieval_score"],
        })
    return {"found": bool(items), "count": len(items), "results": items}


def get_policy_detail(
    db: Session,
    document_id: int,
) -> dict:
    doc = knowledge_base_service.get_document(db, document_id)
    if doc is None:
        return {"found": False, "reason": "document not found"}
    return {
        "found": True,
        "document": {
            "id": doc.id,
            "title": doc.title,
            "content": doc.content,
            "category": doc.category,
            "tags": doc.tags,
        },
    }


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
