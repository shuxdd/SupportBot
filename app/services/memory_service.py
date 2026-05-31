from __future__ import annotations

from datetime import datetime
import json
import logging
import re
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

EVENT_EXPIRY_DAYS = 90
PROFILE_STALE_DAYS = 30


def cleanup_expired_events(
    db: Session,
    customer_id: int,
    max_age_days: int = EVENT_EXPIRY_DAYS,
) -> int:
    """删除超过 max_age_days 的记忆事件（业务事件和对话事件都清理）。返回删除条数。"""
    cutoff = datetime.utcnow() - __import__("datetime").timedelta(days=max_age_days)
    stmt = delete(MemoryEvent).where(
        MemoryEvent.customer_id == customer_id,
        MemoryEvent.event_time < cutoff,
    )
    result = db.execute(stmt)
    deleted = result.rowcount
    if deleted:
        db.flush()
        logger.info(
            "Cleaned up %s expired memory events for customer_id=%s (older than %s days)",
            deleted, customer_id, max_age_days,
        )
    return deleted


def get_profile_staleness(profile: Optional[UserProfile]) -> Optional[str]:
    """检查画像是否过期，返回提示文本或 None。"""
    if profile is None or profile.refreshed_at is None:
        return None
    days_old = (datetime.utcnow() - profile.refreshed_at).total_seconds() / 86400
    if days_old > PROFILE_STALE_DAYS:
        return f"该画像已 {int(days_old)} 天未更新，信息可能不准确"
    return None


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


SUMMARIZE_PROMPT = """请将以下客服对话压缩为简洁的摘要，保留关键信息（订单号、问题、结论）。

对话内容：
{conversation_text}

要求：
- 输出纯文本摘要，不要输出 JSON
- 控制在 100 字以内
- 保留重要的事实信息（订单号、金额、状态、承诺）
- 丢失细节时优先保留结论"""


def summarize_old_messages(conversation_texts: list[str]) -> Optional[str]:
    """将旧对话压缩为摘要。失败时返回 None。"""
    if not conversation_texts:
        return None
    try:
        from app.llm.qwen_client import QwenClient

        client = QwenClient()
        conversation_text = "\n".join(
            f"[{i+1}] {text}" for i, text in enumerate(conversation_texts) if text.strip()
        )
        if not conversation_text.strip():
            return None

        prompt = SUMMARIZE_PROMPT.format(conversation_text=conversation_text)
        result = client.complete(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
        )
        content = (result.get("content") or "").strip()
        return content if content else None
    except Exception as exc:
        logger.error("Message summarization failed: %s", exc, exc_info=True)
        return None


EXTRACTION_PROMPT = """你是客户记忆分析系统。分析以下客服对话，提取关键信息。

对话内容：
{conversation_text}

请以 JSON 格式输出（不要输出其他内容）：
{{
  "events": [
    {{
      "title": "事件标题（简短，10字以内）",
      "summary": "事件摘要（50字以内）",
      "event_type": "order|ticket|inquiry|complaint|preference"
    }}
  ],
  "user_profile": {{
    "topics": "用户关注的主题，用顿号分隔",
    "communication_style": "用户的沟通风格描述（如：简洁直接、详细专业等）",
    "summary": "一句话用户画像摘要（30字以内）"
  }}
}}

要求：
- events：提取所有有价值的信息点（订单、物流、售后、投诉、偏好等），不要遗漏
- 无明显事件时 events 为空数组
- user_profile 始终填写
- 只输出 JSON，不要输出任何其他文字"""


def _llm_extract_memory(conversation_texts: list[str]) -> Optional[dict]:
    """调用 LLM 从对话文本中提取事件和用户画像。失败时返回 None。"""
    if not conversation_texts:
        return None
    try:
        from app.llm.qwen_client import QwenClient

        client = QwenClient()
        conversation_text = "\n".join(
            f"[{i+1}] {text}" for i, text in enumerate(conversation_texts) if text.strip()
        )
        if not conversation_text.strip():
            return None

        prompt = EXTRACTION_PROMPT.format(conversation_text=conversation_text)
        result = client.complete(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
        )
        content = result.get("content", "")
        if not content:
            return None

        # 尝试直接解析
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            pass

        # 尝试从 markdown 代码块中提取 JSON
        json_match = re.search(r"```(?:json)?\s*\n?(.*?)\n?\s*```", content, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(1))
            except json.JSONDecodeError:
                pass

        # 尝试找到第一个 { 和最后一个 } 之间的内容
        first_brace = content.find("{")
        last_brace = content.rfind("}")
        if first_brace != -1 and last_brace > first_brace:
            try:
                return json.loads(content[first_brace : last_brace + 1])
            except json.JSONDecodeError:
                pass

        logger.warning("Failed to parse LLM extraction result: %s", content[:200])
        return None
    except Exception as exc:
        logger.error("LLM extraction failed: %s", exc, exc_info=True)
        return None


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
    cleanup_expired_events(db, customer.id)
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
    # 一次性调用 LLM 提取事件和画像
    extracted = _llm_extract_memory(conversation_texts)
    if extracted:
        logger.info("LLM extraction succeeded for customer_id=%s", customer.id)
    else:
        logger.info("LLM extraction failed or unavailable, falling back to keyword matching for customer_id=%s", customer.id)

    cleanup_expired_events(db, customer.id)
    events = _rebuild_conversation_memory_events(db, customer, conversation_texts, extracted)
    profile = _upsert_user_profile(db, customer, conversation_texts, extracted.get("user_profile") if extracted else None)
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

    # 时间衰减：30 天半衰期，旧事件分数逐渐降低
    now = datetime.utcnow()
    half_life_days = 30
    for item in ranked.values():
        days_old = max((now - item["event"].event_time).total_seconds() / 86400, 0)
        decay = 1.0 / (1.0 + days_old / half_life_days)
        item["retrieval_score"] *= decay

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
    extracted: Optional[dict] = None,
) -> list[MemoryEvent]:
    db.execute(
        delete(MemoryEvent).where(
            MemoryEvent.customer_id == customer.id,
            MemoryEvent.source_type == "conversation",
        )
    )

    events: list[MemoryEvent] = []

    if extracted and extracted.get("events"):
        # LLM 提炼结果
        for i, event_data in enumerate(extracted["events"]):
            if not event_data.get("title"):
                continue
            events.append(
                MemoryEvent(
                    customer_id=customer.id,
                    event_type=event_data.get("event_type", "conversation_hint"),
                    event_time=datetime.utcnow(),
                    title=event_data["title"][:255],
                    summary=(event_data.get("summary") or "")[:500],
                    source_type="conversation",
                    source_id=f"conversation-{i}",
                )
            )
    else:
        # fallback: 关键词匹配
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
    llm_profile: Optional[dict] = None,
) -> UserProfile:
    profile = get_user_profile(db, customer.id)
    if profile is None:
        profile = UserProfile(customer_id=customer.id)

    preference = _get_memory_preference(db, customer.id)

    if llm_profile:
        # LLM 提炼结果
        topics = llm_profile.get("topics", "")
        if preference and preference.focus_topics:
            existing_topics = _split_items(preference.focus_topics)
            new_topics = _split_items(topics)
            merged = existing_topics + [t for t in new_topics if t not in existing_topics]
            topics = "、".join(merged[:6])
        communication_style = llm_profile.get("communication_style", "稳健、清晰")
        profile_summary = llm_profile.get("summary", "")
        if not profile_summary:
            profile_summary = _build_profile_summary(customer, topics, "")
    else:
        # fallback: 关键词匹配
        conversation_blob = "\n".join(conversation_texts)
        topics = _extract_topics(customer, preference, conversation_blob)
        communication_style = _extract_communication_style(preference, conversation_blob)
        profile_summary = _build_profile_summary(customer, topics, "")

    stable_preferences = _build_stable_preferences(preference, communication_style)
    if not llm_profile or not profile_summary:
        profile_summary = _build_profile_summary(customer, topics, stable_preferences)

    profile.profile_summary = profile_summary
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
