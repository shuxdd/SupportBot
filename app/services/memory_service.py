from __future__ import annotations

from datetime import datetime
import logging
from typing import Optional

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import (
    ConversationMemory,
    Customer,
    MemoryEvent,
    MemoryPreference,
    Order,
    Ticket,
    UserProfile,
)
from app.services import (
    customer_service,
    memory_vector_service,
    order_service,
    ticket_service,
)

logger = logging.getLogger("uvicorn.error")


SERVICE_KEYWORDS = [
    "退款",
    "退货",
    "换货",
    "物流",
    "发货",
    "配送",
    "订单",
    "售后",
    "投诉",
    "发票",
    "客服",
    "优惠券",
    "促销",
    "取消订单",
    "维修",
]

EVENT_MATCH_KEYWORDS = [
    "最近",
    "最新",
    "退款",
    "退货",
    "物流",
    "发货",
    "投诉",
    "售后",
    "订单",
    "客服",
    "发票",
    "促销",
]

STYLE_KEYWORDS = {
    "简短": "简洁",
    "简单": "简洁",
    "直接": "直接给结论",
    "详细": "详细说明",
    "通俗": "通俗解释",
    "专业": "专业表达",
}


def get_customer(db: Session, customer_id: Optional[int], customer_code: Optional[str]) -> Optional[Customer]:
    if customer_id is not None:
        return customer_service.get_customer_by_id(db, customer_id)
    if customer_code is not None:
        return customer_service.get_customer_by_code(db, customer_code)
    return None


def list_memory_events(db: Session, customer_id: int) -> list[MemoryEvent]:
    stmt = (
        select(MemoryEvent)
        .where(MemoryEvent.customer_id == customer_id)
        .order_by(MemoryEvent.event_time.desc(), MemoryEvent.id.desc())
    )
    return list(db.scalars(stmt).all())


def get_user_profile(db: Session, customer_id: int) -> Optional[UserProfile]:
    stmt = select(UserProfile).where(UserProfile.customer_id == customer_id)
    return db.scalar(stmt)


def get_relevant_memory_events(
    db: Session,
    customer_id: int,
    query: str,
    limit: int = 5,
) -> list[MemoryEvent]:
    results = search_memory_events(db, customer_id, query, top_n=limit)
    return [item["event"] for item in results]


def get_conversation_texts_for_extraction(
    db: Session,
    customer_id: int,
    session_id: Optional[str] = None,
    limit: int = 10,
) -> list[str]:
    stmt = (
        select(ConversationMemory)
        .where(ConversationMemory.customer_id == customer_id)
        .order_by(ConversationMemory.created_at.desc(), ConversationMemory.id.desc())
        .limit(limit)
    )
    if session_id is not None:
        stmt = stmt.where(ConversationMemory.session_id == session_id)
    memories = list(db.scalars(stmt).all())
    memories.reverse()
    return [memory.content for memory in memories if memory.content.strip()]


def refresh_business_memory(
    db: Session,
    customer: Customer,
) -> list[MemoryEvent]:
    events = _rebuild_business_memory_events(db, customer)
    db.commit()
    logger.info(
        "Business memory extracted for customer_id=%s customer_code=%s event_count=%s",
        customer.id,
        customer.customer_code,
        len(events),
    )
    memory_vector_service.replace_memory_events(
        customer_id=customer.id,
        events=events,
        source_types=["order", "ticket"],
    )
    return events


def refresh_conversation_memory(
    db: Session,
    customer: Customer,
    conversation_texts: list[str],
) -> tuple[list[MemoryEvent], UserProfile]:
    events = _rebuild_conversation_memory_events(db, customer, conversation_texts)
    profile = _upsert_user_profile(db, customer, conversation_texts)
    db.commit()
    logger.info(
        "Conversation memory extracted for customer_id=%s customer_code=%s event_count=%s conversation_count=%s",
        customer.id,
        customer.customer_code,
        len(events),
        len(conversation_texts),
    )
    memory_vector_service.replace_memory_events(
        customer_id=customer.id,
        events=events,
        source_types=["conversation"],
    )
    db.refresh(profile)
    return events, profile


def search_memory_events(
    db: Session,
    customer_id: int,
    query: str,
    top_n: int = 5,
) -> list[dict]:
    events = list_memory_events(db, customer_id)
    if not events:
        logger.info("No memory events available for hybrid search customer_id=%s", customer_id)
        return []

    event_map = {event.id: event for event in events}
    ranked: dict[int, dict] = {}
    query_keywords = [keyword for keyword in EVENT_MATCH_KEYWORDS if keyword in query]

    for event in events:
        keyword_hits = _count_keyword_hits(query_keywords, event)
        if keyword_hits <= 0:
            continue
        keyword_score = 0.6 + min(keyword_hits, 5) * 0.08
        ranked[event.id] = {
            "event": event,
            "retrieval_score": keyword_score,
            "retrieval_sources": ["keyword"],
            "keyword_score": keyword_score,
            "vector_score": 0.0,
        }

    vector_rows = memory_vector_service.search_memory_events(
        customer_id=customer_id,
        query=query,
        top_n=top_n * 2,
    )
    for row in vector_rows:
        event = event_map.get(row["event_id"])
        if event is None:
            continue
        vector_score = row["vector_score"] * 0.7
        existing = ranked.get(event.id)
        if existing is None:
            ranked[event.id] = {
                "event": event,
                "retrieval_score": vector_score,
                "retrieval_sources": ["vector"],
                "keyword_score": 0.0,
                "vector_score": vector_score,
            }
            continue
        existing["retrieval_score"] += vector_score
        existing["vector_score"] += vector_score
        if "vector" not in existing["retrieval_sources"]:
            existing["retrieval_sources"].append("vector")

    results = sorted(
        ranked.values(),
        key=lambda item: (
            item["retrieval_score"],
            item["event"].event_time,
            item["event"].id,
        ),
        reverse=True,
    )
    if results:
        logger.info(
            "Hybrid memory search customer_id=%s query=%r top_n=%s keyword_hits=%s vector_hits=%s merged_hits=%s",
            customer_id,
            query,
            top_n,
            sum(1 for item in ranked.values() if "keyword" in item["retrieval_sources"]),
            len(vector_rows),
            len(results[:top_n]),
        )
        return results[:top_n]

    logger.info(
        "Hybrid memory search fallback to recent events for customer_id=%s query=%r top_n=%s",
        customer_id,
        query,
        top_n,
    )
    return [
        {
            "event": event,
            "retrieval_score": 0.0,
            "retrieval_sources": ["recent"],
            "keyword_score": 0.0,
            "vector_score": 0.0,
        }
        for event in events[:top_n]
    ]


def _rebuild_business_memory_events(
    db: Session,
    customer: Customer,
) -> list[MemoryEvent]:
    db.execute(
        delete(MemoryEvent).where(
            MemoryEvent.customer_id == customer.id,
            MemoryEvent.source_type.in_(["order", "ticket"]),
        )
    )

    events: list[MemoryEvent] = []
    orders = order_service.list_orders(db, customer_id=customer.id)
    tickets = ticket_service.list_tickets(db, customer_id=customer.id)

    for order in orders:
        events.append(
            MemoryEvent(
                customer_id=customer.id,
                event_type="order",
                event_time=order.order_date,
                title=f"订单：{order.product_name}（{order.order_status}）",
                summary=f"金额：{order.total_amount}，数量：{order.quantity}",
                source_type="order",
                source_id=str(order.id),
            )
        )

    for ticket in tickets:
        events.append(
            MemoryEvent(
                customer_id=customer.id,
                event_type="ticket",
                event_time=ticket.created_at,
                title=f"工单：{ticket.subject}（{ticket.issue_type}）",
                summary=ticket.description or ticket.resolution,
                source_type="ticket",
                source_id=str(ticket.id),
            )
        )

    for event in events:
        db.add(event)
    db.flush()
    return [
        event
        for event in list_memory_events(db, customer.id)
        if event.source_type in {"order", "ticket"}
    ]


def _rebuild_conversation_memory_events(
    db: Session,
    customer: Customer,
    conversation_texts: list[str],
) -> list[MemoryEvent]:
    db.execute(
        delete(MemoryEvent).where(
            MemoryEvent.customer_id == customer.id,
            MemoryEvent.source_type == "conversation",
        )
    )

    events: list[MemoryEvent] = []
    for index, text in enumerate(conversation_texts, start=1):
        if not text.strip():
            continue
        matched_keywords = [keyword for keyword in SERVICE_KEYWORDS if keyword in text]
        if not matched_keywords:
            continue
        events.append(
            MemoryEvent(
                customer_id=customer.id,
                event_type="conversation_service_hint",
                event_time=datetime.utcnow(),
                title=f"对话提及：{'、'.join(matched_keywords[:3])}",
                summary=text[:300],
                source_type="conversation",
                source_id=f"conversation-{index}",
            )
        )

    for event in events:
        db.add(event)
    db.flush()
    return [event for event in list_memory_events(db, customer.id) if event.source_type == "conversation"]


def _upsert_user_profile(
    db: Session,
    customer: Customer,
    conversation_texts: list[str],
) -> UserProfile:
    profile = get_user_profile(db, customer.id)
    if profile is None:
        profile = UserProfile(customer_id=customer.id)

    preference = _get_memory_preference(db, customer.id)
    conversation_blob = "\n".join(conversation_texts)
    topics = _extract_topics(customer, preference, conversation_blob)
    communication_style = _extract_communication_style(preference, conversation_blob)
    stable_preferences = _build_stable_preferences(preference, communication_style)
    profile.profile_summary = _build_profile_summary(customer, topics, stable_preferences)
    profile.communication_style = communication_style
    profile.preferred_topics = topics
    profile.stable_preferences = stable_preferences
    profile.source_summary = _build_source_summary(preference, conversation_texts)
    profile.refreshed_at = datetime.utcnow()

    db.add(profile)
    db.flush()
    return profile


def _get_memory_preference(db: Session, customer_id: int) -> Optional[MemoryPreference]:
    stmt = select(MemoryPreference).where(MemoryPreference.customer_id == customer_id)
    return db.scalar(stmt)


def _extract_topics(
    customer: Customer,
    preference: Optional[MemoryPreference],
    conversation_blob: str,
) -> str:
    topics: list[str] = []
    if preference and preference.focus_topics:
        topics.extend(_split_items(preference.focus_topics))
    for keyword in SERVICE_KEYWORDS:
        if keyword in conversation_blob and keyword not in topics:
            topics.append(keyword)
    return "、".join(topics[:6]) or "常规客服咨询"


def _extract_communication_style(
    preference: Optional[MemoryPreference],
    conversation_blob: str,
) -> str:
    if preference and preference.response_style:
        return preference.response_style
    styles = [value for keyword, value in STYLE_KEYWORDS.items() if keyword in conversation_blob]
    return "、".join(dict.fromkeys(styles)) if styles else "稳健、清晰"


def _build_stable_preferences(
    preference: Optional[MemoryPreference],
    communication_style: str,
) -> str:
    parts: list[str] = []
    if preference and preference.preferred_name:
        parts.append(f"偏好称呼：{preference.preferred_name}")
    if preference and preference.response_length:
        parts.append(f"回答长度：{preference.response_length}")
    if preference and preference.preferred_language:
        parts.append(f"语言：{preference.preferred_language}")
    parts.append(f"表达风格：{communication_style}")
    if preference and preference.additional_preferences:
        parts.append(f"补充偏好：{preference.additional_preferences}")
    return "；".join(parts)


def _build_profile_summary(
    customer: Customer,
    topics: str,
    stable_preferences: str,
) -> str:
    return (
        f"{customer.full_name}（{customer.customer_code}）长期关注{topics}相关内容。"
        f"稳定偏好：{stable_preferences}。"
    )


def _build_source_summary(
    preference: Optional[MemoryPreference],
    conversation_texts: list[str],
) -> str:
    source_parts = ["业务数据：订单与客服工单"]
    if preference is not None:
        source_parts.append("用户配置：长期偏好设置")
    if conversation_texts:
        source_parts.append(f"短期对话：{len(conversation_texts)}段")
    return "；".join(source_parts)


def _split_items(text: str) -> list[str]:
    normalized = text.replace("，", ",").replace("、", ",").replace("；", ",")
    return [item.strip() for item in normalized.split(",") if item.strip()]


def _count_keyword_hits(query_keywords: list[str], event: MemoryEvent) -> int:
    if not query_keywords:
        return 0
    haystack = f"{event.title} {event.summary or ''}"
    return sum(1 for keyword in query_keywords if keyword in haystack)
