import asyncio
import base64
import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, WebSocket, WebSocketDisconnect, status
from openai import BadRequestError
from sqlalchemy.orm import Session

from app.db.session import DATA_DIR
from app.db.session import get_db, SessionLocal
from app.db.models import Customer
from app.llm.agent_orchestrator import AgentOrchestrator
from app.llm.qwen_client import QwenClient
from app.llm.qwen_mcp_agent import QwenMCPAgent
from app.llm.qwen_speech_client import QwenSpeechClient
from app.schemas.agent import AgentQueryRequest, AgentQueryResponse
from app.schemas.auth import CustomerInfoResponse
from app.schemas.policy_document import (
    PolicyDocumentCreate,
    PolicyDocumentRead,
    PolicyDocumentSearchRequest,
    PolicyDocumentSearchResponse,
    PolicyDocumentSearchItem,
)
from app.schemas.conversation import (
    ConversationCreate,
    ConversationRead,
    ConversationListResponse,
    ConversationDetailResponse,
    ConversationMessageRead,
    ConversationUpdateTitle,
)
from app.schemas.memory import (
    BusinessMemoryExtractRequest,
    BusinessMemoryExtractResponse,
    ConversationMemoryCreate,
    ConversationMemoryRead,
    ConversationMemoryExtractRequest,
    ConversationMemoryExtractResponse,
    MemoryEventRead,
    MemoryEventSearchRequest,
    MemoryEventSearchResponse,
    MemoryEventSearchItem,
    UserProfileRead,
)
from app.schemas.memory_preference import MemoryPreferenceRead, MemoryPreferenceUpsert
from app.schemas.customer import CustomerCreate, CustomerRead, CustomerUpdate
from app.schemas.notification import NotificationRead
from app.schemas.order import OrderCreate, OrderRead, OrderUpdate
from app.schemas.ticket import TicketCreate, TicketRead, TicketUpdate
from app.services import (
    knowledge_base_service,
    memory_preference_service,
    memory_service,
    notification_service,
    order_service,
    customer_service,
    ticket_service,
    conversation_memory_service,
    conversation_service,
)
from app.services.auth_service import get_current_customer

router = APIRouter()
logger = logging.getLogger("uvicorn.error")
GENERATED_AUDIO_DIR = DATA_DIR / "generated_audio"
GENERATED_AUDIO_DIR.mkdir(exist_ok=True)
SHORT_TERM_ROUND_TRIGGER = 5
MESSAGES_PER_ROUND = 2
SHORT_TERM_TRIGGER_MESSAGE_COUNT = SHORT_TERM_ROUND_TRIGGER * MESSAGES_PER_ROUND


def _save_speech_audio(audio_base64: str, mime_type: str) -> tuple[str, str]:
    suffix = ".mp3" if mime_type == "audio/mp3" else ".bin"
    filename = f"speech_{uuid4().hex}{suffix}"
    output_path = GENERATED_AUDIO_DIR / filename
    output_path.write_bytes(base64.b64decode(audio_base64))
    return str(output_path), f"/media/generated_audio/{filename}"


def _extract_customer_code_from_query(query: str) -> Optional[str]:
    match = re.search(r"C\d{4,}", query, flags=re.IGNORECASE)
    if match is None:
        return None
    return match.group(0).upper()


def _extract_phone_from_query(query: str) -> Optional[str]:
    match = re.search(r"1\d{10}", query)
    if match is None:
        return None
    return match.group(0)


def _extract_email_from_query(query: str) -> Optional[str]:
    match = re.search(r"\S+@\S+\.\S+", query)
    if match is None:
        return None
    return match.group(0)


def _build_user_multimodal_payload(payload: AgentQueryRequest) -> Optional[str]:
    if not payload.images:
        return None
    image_items = []
    for image in payload.images:
        image_items.append(
            {
                "mime_type": image.mime_type,
                "image_url": image.image_url,
                "has_base64": bool(image.image_base64),
            }
        )
    return json.dumps({"images": image_items}, ensure_ascii=False)


def _build_assistant_multimodal_payload(result: dict) -> Optional[str]:
    if not result.get("speech_download_url") and not result.get("speech_file_path"):
        return None
    return json.dumps(
        {
            "speech": {
                "speech_mime_type": result.get("speech_mime_type"),
                "speech_model": result.get("speech_model"),
                "speech_voice": result.get("speech_voice"),
                "speech_file_path": result.get("speech_file_path"),
                "speech_download_url": result.get("speech_download_url"),
            }
        },
        ensure_ascii=False,
    )


def _build_retrieval_label(retrieval_sources: list[str]) -> str:
    sources = set(retrieval_sources)
    if {"keyword", "vector"}.issubset(sources):
        return "hybrid"
    if "keyword" in sources:
        return "keyword"
    if "vector" in sources:
        return "vector"
    return "recent"


def _resolve_customer_from_agent_result(
    db: Session,
    query: str,
    result: dict,
):
    for tool_output in result.get("tool_outputs", []):
        tool_name = tool_output.get("tool_name")
        tool_result = tool_output.get("result", {})

        if tool_name == "verify_customer_identity" and tool_result.get("verified"):
            customer_data = tool_result.get("customer", {})
            customer_id = customer_data.get("id")
            if customer_id is not None:
                customer = customer_service.get_customer_by_id(db, customer_id)
                if customer is not None:
                    return customer
            customer_code = customer_data.get("customer_code")
            if customer_code:
                customer = customer_service.get_customer_by_code(db, customer_code)
                if customer is not None:
                    return customer

        customer_data = tool_result.get("customer")
        if isinstance(customer_data, dict):
            customer_id = customer_data.get("id")
            if customer_id is not None:
                customer = customer_service.get_customer_by_id(db, customer_id)
                if customer is not None:
                    return customer
            customer_code = customer_data.get("customer_code")
            if customer_code:
                customer = customer_service.get_customer_by_code(db, customer_code)
                if customer is not None:
                    return customer

    customer_code = _extract_customer_code_from_query(query)
    if customer_code is not None:
        customer = customer_service.get_customer_by_code(db, customer_code)
        if customer is not None:
            return customer

    phone = _extract_phone_from_query(query)
    if phone is not None:
        return customer_service.get_customer_by_phone(db, phone)

    email = _extract_email_from_query(query)
    if email is not None:
        return customer_service.get_customer_by_email(db, email)
    return None


SHORT_TERM_RECENT_COUNT = 6
SHORT_TERM_FETCH_LIMIT = 20


def _build_memory_context(db: Session, customer, query: str) -> dict:
    with ThreadPoolExecutor(max_workers=3) as pool:
        f_short = pool.submit(
            conversation_memory_service.list_recent_conversation_memories,
            db, customer_id=customer.id, limit=SHORT_TERM_FETCH_LIMIT,
        )
        f_profile = pool.submit(
            memory_service.get_user_profile, db, customer.id,
        )
        f_events = pool.submit(
            memory_service.get_relevant_memory_events,
            db, customer_id=customer.id, query=query, limit=5,
        )
        all_memories = f_short.result()
        user_profile = f_profile.result()
        relevant_events = f_events.result()

    # 滑动摘要：超过 SHORT_TERM_RECENT_COUNT 条时，旧的压缩为摘要
    memory_summary = None
    recent_memories = all_memories
    if len(all_memories) > SHORT_TERM_RECENT_COUNT:
        old_memories = all_memories[: -SHORT_TERM_RECENT_COUNT]
        recent_memories = all_memories[-SHORT_TERM_RECENT_COUNT:]
        old_texts = [m.content for m in old_memories if m.content.strip()]
        if old_texts:
            memory_summary = memory_service.summarize_old_messages(old_texts)

    # 提取最近一轮助手消息的工具输出
    recent_tool_outputs = None
    for mem in reversed(recent_memories):
        if mem.role == "assistant" and mem.tool_outputs:
            try:
                recent_tool_outputs = json.loads(mem.tool_outputs)
            except (json.JSONDecodeError, TypeError):
                pass
            break

    return {
        "customer_identity": {
            "customer_code": customer.customer_code,
            "full_name": customer.full_name,
        },
        "memory_summary": memory_summary,
        "short_term_memories": [
            {
                "role": memory.role,
                "content": memory.content,
                "multimodal_payload": memory.multimodal_payload,
            }
            for memory in recent_memories
        ],
        "user_profile": (
            {
                "profile_summary": user_profile.profile_summary,
                "stable_preferences": user_profile.stable_preferences,
                "preferred_topics": user_profile.preferred_topics,
                "staleness_note": memory_service.get_profile_staleness(user_profile),
            }
            if user_profile is not None
            else None
        ),
        "recent_tool_outputs": recent_tool_outputs,
        "relevant_events": [
            {
                "event_time": event.event_time.isoformat(),
                "title": event.title,
                "summary": event.summary,
            }
            for event in relevant_events
        ],
    }


@router.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@router.get(
    "/conversations/history",
    tags=["Conversations"],
    summary="加载当前用户的对话历史",
    description="从 JWT 解析用户身份，返回最近的对话记录（时间正序）。",
)
def get_conversation_history(
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
    current_customer: Optional[Customer] = Depends(get_current_customer),
):
    if current_customer is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未登录",
        )

    memories = conversation_memory_service.list_recent_conversation_memories(
        db, customer_id=current_customer.id, limit=limit,
    )

    messages = []
    for m in memories:
        image_url = None
        if m.multimodal_payload:
            try:
                payload = json.loads(m.multimodal_payload)
                images = payload.get("images", [])
                if images and images[0].get("image_url"):
                    image_url = images[0]["image_url"]
            except (json.JSONDecodeError, IndexError, KeyError):
                pass

        messages.append({
            "session_id": m.session_id,
            "role": m.role,
            "content": m.content,
            "image_url": image_url,
            "created_at": m.created_at.isoformat() if m.created_at else None,
        })

    return {
        "customer": {
            "customer_code": current_customer.customer_code,
            "full_name": current_customer.full_name,
        },
        "messages": messages,
    }


@router.get(
    "/conversations",
    tags=["Conversations"],
    summary="获取当前用户的会话列表",
)
def list_conversations(
    db: Session = Depends(get_db),
    current_customer: Optional[Customer] = Depends(get_current_customer),
):
    if current_customer is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未登录",
        )
    conversations = conversation_service.list_conversations(db, current_customer.id)
    return {"conversations": conversations}


@router.post(
    "/conversations",
    tags=["Conversations"],
    summary="创建新会话",
)
def create_conversation(
    payload: ConversationCreate,
    db: Session = Depends(get_db),
    current_customer: Optional[Customer] = Depends(get_current_customer),
):
    if current_customer is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未登录",
        )
    conversation = conversation_service.create_conversation(
        db, current_customer.id, payload
    )
    return {
        "id": conversation.id,
        "title": conversation.title,
        "created_at": conversation.created_at.isoformat(),
        "updated_at": conversation.updated_at.isoformat(),
    }


@router.get(
    "/conversations/{conversation_id}/messages",
    tags=["Conversations"],
    summary="获取会话的消息列表",
)
def get_conversation_messages(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_customer: Optional[Customer] = Depends(get_current_customer),
):
    if current_customer is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未登录",
        )
    conversation = conversation_service.get_conversation(
        db, conversation_id, current_customer.id
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail="会话不存在")

    memories = conversation_service.get_conversation_messages(db, conversation_id)
    messages = []
    for m in memories:
        image_url = None
        if m.multimodal_payload:
            try:
                payload = json.loads(m.multimodal_payload)
                images = payload.get("images", [])
                if images and images[0].get("image_url"):
                    image_url = images[0]["image_url"]
            except (json.JSONDecodeError, IndexError, KeyError):
                pass
        messages.append({
            "role": m.role,
            "content": m.content,
            "image_url": image_url,
            "created_at": m.created_at.isoformat() if m.created_at else None,
        })
    return {
        "conversation": {
            "id": conversation.id,
            "title": conversation.title,
            "created_at": conversation.created_at.isoformat(),
            "updated_at": conversation.updated_at.isoformat(),
        },
        "messages": messages,
    }


@router.patch(
    "/conversations/{conversation_id}",
    tags=["Conversations"],
    summary="更新会话标题",
)
def update_conversation_title(
    conversation_id: int,
    payload: ConversationUpdateTitle,
    db: Session = Depends(get_db),
    current_customer: Optional[Customer] = Depends(get_current_customer),
):
    if current_customer is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未登录",
        )
    conversation = conversation_service.get_conversation(
        db, conversation_id, current_customer.id
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    conversation_service.update_conversation_title(db, conversation, payload)
    return {"status": "ok"}


@router.delete(
    "/conversations/{conversation_id}",
    tags=["Conversations"],
    summary="删除会话",
)
def delete_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_customer: Optional[Customer] = Depends(get_current_customer),
):
    if current_customer is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未登录",
        )
    conversation = conversation_service.get_conversation(
        db, conversation_id, current_customer.id
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    conversation_service.delete_conversation(db, conversation)
    return None


@router.post(
    "/agent/query",
    response_model=AgentQueryResponse,
    tags=["Agent"],
    summary="调用 Qwen + 工具查询客户信息",
    description=(
        "主问答接口。把用户的问题发送给 Agent，由 Agent 结合历史短期记忆、长期用户画像、"
        "长期关键事件、内部工具和可选图片一起生成答案。"
        "如果开启语音播报，还会额外生成音频文件路径和下载链接。"
    ),
)
def agent_query(
    request: Request,
    payload: AgentQueryRequest,
    db: Session = Depends(get_db),
    current_customer: Optional[Customer] = Depends(get_current_customer),
) -> AgentQueryResponse:
    try:
        llm_client = QwenClient()
        speech_client = QwenSpeechClient() if payload.enable_speech else None
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        )

    orchestrator = AgentOrchestrator(db=db, llm_client=llm_client)
    try:
        pre_resolved_customer = current_customer or _resolve_customer_from_agent_result(
            db,
            payload.query,
            {"tool_outputs": []},
        )
        memory_context = None
        if pre_resolved_customer is not None:
            memory_context = _build_memory_context(db, pre_resolved_customer, payload.query)
        result = orchestrator.run(
            user_query=payload.query,
            images=[image.model_dump() for image in payload.images],
            memory_context=memory_context,
            debug_planner=payload.debug_planner,
        )
    except BadRequestError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )

    if payload.enable_speech and speech_client is not None:
        try:
            speech_result = speech_client.synthesize(
                result["answer"],
                voice=payload.speech_voice,
                audio_format=payload.speech_format,
            )
        except (BadRequestError, ValueError) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            )
        speech_file_path, speech_download_url = _save_speech_audio(
            speech_result["audio_base64"],
            speech_result["mime_type"],
        )
        result.update(
            {
                "speech_mime_type": speech_result["mime_type"],
                "speech_model": speech_result["model"],
                "speech_voice": speech_result["voice"],
                "speech_file_path": speech_file_path,
                "speech_download_url": str(request.base_url).rstrip("/") + speech_download_url,
            }
        )

    customer = _resolve_customer_from_agent_result(db, payload.query, result) or pre_resolved_customer
    if customer is not None:
        memory_session_id = f"agent-{uuid4().hex}"
        conversation_memory_service.create_conversation_memory(
            db,
            ConversationMemoryCreate(
                customer_id=customer.id,
                session_id=memory_session_id,
                role="user",
                content=payload.query,
                multimodal_payload=_build_user_multimodal_payload(payload),
            ),
        )
        conversation_memory_service.create_conversation_memory(
            db,
            ConversationMemoryCreate(
                customer_id=customer.id,
                session_id=memory_session_id,
                role="assistant",
                content=result["answer"],
                multimodal_payload=_build_assistant_multimodal_payload(result),
                tool_outputs=json.dumps(result.get("tool_outputs", []), ensure_ascii=False)
                if result.get("tool_outputs")
                else None,
            ),
        )
        short_term_count = conversation_memory_service.count_conversation_memories(
            db,
            customer_id=customer.id,
        )
        if (
            short_term_count >= SHORT_TERM_TRIGGER_MESSAGE_COUNT
            and short_term_count % SHORT_TERM_TRIGGER_MESSAGE_COUNT == 0
        ):
            conversation_texts = memory_service.get_conversation_texts_for_extraction(
                db=db,
                customer_id=customer.id,
                limit=SHORT_TERM_TRIGGER_MESSAGE_COUNT,
            )
            memory_events, user_profile = memory_service.refresh_conversation_memory(
                db=db,
                customer=customer,
                conversation_texts=conversation_texts,
            )
            logger.info(
                "Auto extracted long-term conversation memory for customer_id=%s short_term_count=%s event_count=%s profile_updated=%s",
                customer.id,
                short_term_count,
                len(memory_events),
                user_profile is not None,
            )
    return AgentQueryResponse(**result)


@router.websocket("/agent/query/ws")
async def agent_query_ws(websocket: WebSocket):
    await websocket.accept()
    db = SessionLocal()
    executor = ThreadPoolExecutor(max_workers=4)
    loop = asyncio.get_event_loop()

    try:
        data = await websocket.receive_json()
        query = data.get("query", "")
        images = data.get("images", [])
        debug_planner = data.get("debug_planner", False)
        token = data.get("token", "") or ""
        conversation_id = data.get("conversation_id")
        original_message = data.get("original_message") or query

        pre_resolved = None
        if token:
            from app.services.auth_service import decode_access_token
            customer_id = decode_access_token(token)
            if customer_id is not None:
                pre_resolved = customer_service.get_customer_by_id(db, customer_id)

        if pre_resolved is None:
            pre_resolved = _resolve_customer_from_agent_result(
                db, query, {"tool_outputs": []},
            )
        memory_context = None
        if pre_resolved is not None:
            memory_context = _build_memory_context(db, pre_resolved, query)

        progress_queue: asyncio.Queue = asyncio.Queue()

        def progress_callback(event: dict) -> None:
            asyncio.run_coroutine_threadsafe(progress_queue.put(event), loop)

        def stream_callback(token: str) -> None:
            asyncio.run_coroutine_threadsafe(
                progress_queue.put({"type": "answer_token", "token": token}), loop
            )

        llm_client = QwenClient()
        orchestrator = AgentOrchestrator(db=db, llm_client=llm_client)

        future = loop.run_in_executor(
            executor,
            lambda: orchestrator.run(
                user_query=query,
                images=images,
                memory_context=memory_context,
                debug_planner=debug_planner,
                progress_callback=progress_callback,
                stream_callback=stream_callback,
            ),
        )

        while True:
            done = future.done()
            if not done:
                try:
                    event = await asyncio.wait_for(progress_queue.get(), timeout=0.5)
                    await websocket.send_json(event)
                except asyncio.TimeoutError:
                    continue
            else:
                while not progress_queue.empty():
                    try:
                        event = progress_queue.get_nowait()
                        await websocket.send_json(event)
                    except asyncio.QueueEmpty:
                        break
                result = future.result()
                break

        await websocket.send_json({
            "type": "complete",
            "answer": result.get("answer", ""),
            "tool_outputs": result.get("tool_outputs", []),
            "intent": result.get("intent", "general"),
            "handoff": result.get("handoff"),
        })

        customer = _resolve_customer_from_agent_result(db, query, result) or pre_resolved
        if customer is not None:
            memory_session_id = f"agent-{uuid4().hex}"
            conversation_memory_service.create_conversation_memory(
                db,
                ConversationMemoryCreate(
                    customer_id=customer.id,
                    session_id=memory_session_id,
                    role="user",
                    content=original_message,
                    conversation_id=conversation_id,
                ),
            )
            conversation_memory_service.create_conversation_memory(
                db,
                ConversationMemoryCreate(
                    customer_id=customer.id,
                    session_id=memory_session_id,
                    role="assistant",
                    content=result["answer"],
                    conversation_id=conversation_id,
                    tool_outputs=json.dumps(result.get("tool_outputs", []), ensure_ascii=False)
                    if result.get("tool_outputs")
                    else None,
                ),
            )
            if conversation_id:
                conversation_service.touch_conversation(db, conversation_id)
            if conversation_id:
                conversation_service.update_title_if_first_message(db, conversation_id, original_message)

            # 长期记忆提炼（与 REST 端点一致）
            short_term_count = conversation_memory_service.count_conversation_memories(
                db, customer_id=customer.id,
            )
            if (
                short_term_count >= SHORT_TERM_TRIGGER_MESSAGE_COUNT
                and short_term_count % SHORT_TERM_TRIGGER_MESSAGE_COUNT == 0
            ):
                conversation_texts = memory_service.get_conversation_texts_for_extraction(
                    db=db, customer_id=customer.id, limit=SHORT_TERM_TRIGGER_MESSAGE_COUNT,
                )
                memory_events, user_profile = memory_service.refresh_conversation_memory(
                    db=db, customer=customer, conversation_texts=conversation_texts,
                )
                logger.info(
                    "Auto extracted long-term memory (WS) for customer_id=%s count=%s events=%s",
                    customer.id, short_term_count, len(memory_events),
                )
                try:
                    updated_conv = conversation_service.get_conversation(db, conversation_id, customer.id)
                    if updated_conv:
                        await websocket.send_json({
                            "type": "conversation_title",
                            "title": updated_conv.title,
                        })
                except Exception:
                    pass

    except WebSocketDisconnect:
        logger.info("WebSocket disconnected")
    except Exception as exc:
        logger.error("WebSocket error: %s", exc, exc_info=True)
        try:
            await websocket.send_json({"type": "error", "detail": str(exc)})
        except Exception:
            pass
    finally:
        executor.shutdown(wait=False)
        db.close()


@router.post(
    "/knowledge/search",
    response_model=PolicyDocumentSearchResponse,
    tags=["Knowledge"],
    summary="搜索知识库政策文档",
    description="在知识库中搜索退货退款政策、配送政策、保修说明等。",
)
def search_knowledge(
    payload: PolicyDocumentSearchRequest,
    db: Session = Depends(get_db),
) -> PolicyDocumentSearchResponse:
    results = knowledge_base_service.search_documents(db, payload.query, top_n=payload.top_n)
    return PolicyDocumentSearchResponse(
        query=payload.query,
        top_n=payload.top_n,
        results=[
            PolicyDocumentSearchItem(
                document=PolicyDocumentRead.model_validate(item["document"]),
                retrieval_score=item["retrieval_score"],
                retrieval_label=_build_retrieval_label(item["retrieval_sources"]),
            )
            for item in results
        ],
    )


@router.get(
    "/knowledge/policies",
    response_model=list[PolicyDocumentRead],
    tags=["Knowledge"],
    summary="列出知识库文档",
    description="列出所有知识库文档，可按分类过滤。",
)
def list_policies(
    category: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> list[PolicyDocumentRead]:
    return [
        PolicyDocumentRead.model_validate(doc)
        for doc in knowledge_base_service.list_documents(db, category=category)
    ]


@router.get(
    "/knowledge/policies/{document_id}",
    response_model=PolicyDocumentRead,
    tags=["Knowledge"],
    summary="获取文档详情",
)
def get_policy(
    document_id: int,
    db: Session = Depends(get_db),
) -> PolicyDocumentRead:
    doc = knowledge_base_service.get_document(db, document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="document not found")
    return PolicyDocumentRead.model_validate(doc)


@router.post(
    "/knowledge/rebuild",
    tags=["Knowledge"],
    summary="重建知识库向量索引",
    description="强制重建 FAISS 向量索引，在新增/修改文档后需要调用。",
)
def rebuild_knowledge_index(db: Session = Depends(get_db)):
    count = knowledge_base_service.rebuild_index(db)
    return {"status": "ok", "document_count": count}


@router.get(
    "/memory/preferences",
    response_model=MemoryPreferenceRead,
    tags=["Memory"],
    summary="查询长期记忆偏好配置",
    description=(
        "读取某个客户已经保存的长期偏好配置，例如偏好称呼、回答风格、回答长度、"
        "常关注主题等。这些内容会影响后续 Agent 的个性化回答。"
    ),
)
def get_memory_preference(
    customer_id: Optional[int] = Query(default=None),
    customer_code: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> MemoryPreferenceRead:
    if customer_id is None and customer_code is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="customer_id or customer_code is required",
        )

    memory_preference = None
    if customer_id is not None:
        memory_preference = memory_preference_service.get_memory_preference_by_customer_id(
            db, customer_id
        )
    elif customer_code is not None:
        memory_preference = memory_preference_service.get_memory_preference_by_customer_code(
            db, customer_code
        )

    if memory_preference is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="memory preference not found",
        )
    return memory_preference


@router.put(
    "/memory/preferences",
    response_model=MemoryPreferenceRead,
    tags=["Memory"],
    summary="创建或更新长期记忆偏好配置",
    description=(
        "创建或更新某个客户的长期偏好。这个接口适合保存用户主动设置的内容，"
        "例如希望回答更简短、希望使用通俗语言、关注退款进度等。"
    ),
)
def upsert_memory_preference(
    payload: MemoryPreferenceUpsert,
    db: Session = Depends(get_db),
) -> MemoryPreferenceRead:
    customer = customer_service.get_customer_by_id(db, payload.customer_id)
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="customer not found",
        )
    return memory_preference_service.upsert_memory_preference(db, payload)


@router.post(
    "/memory/conversations",
    response_model=ConversationMemoryRead,
    tags=["Memory"],
    summary="写入短期记忆对话",
    description=(
        "手动写入一条短期记忆。通常系统会在 /api/agent/query 完成后自动写入，"
        "这个接口更适合测试、补数据或联调。"
    ),
)
def create_conversation_memory(
    payload: ConversationMemoryCreate,
    db: Session = Depends(get_db),
) -> ConversationMemoryRead:
    customer = customer_service.get_customer_by_id(db, payload.customer_id)
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="customer not found",
        )
    return conversation_memory_service.create_conversation_memory(db, payload)


@router.get(
    "/memory/conversations",
    response_model=list[ConversationMemoryRead],
    tags=["Memory"],
    summary="查询短期记忆对话",
    description=(
        "查询某个客户已经保存的短期记忆内容。可以按 session_id 过滤，也可以限制返回条数，"
        "适合查看最近几轮对话是否已经正确写入。"
    ),
)
def list_conversation_memories(
    customer_id: int,
    session_id: Optional[str] = Query(default=None),
    limit: Optional[int] = Query(default=10),
    db: Session = Depends(get_db),
) -> list[ConversationMemoryRead]:
    customer = customer_service.get_customer_by_id(db, customer_id)
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="customer not found",
        )
    return conversation_memory_service.list_conversation_memories(
        db,
        customer_id=customer_id,
        session_id=session_id,
        limit=limit,
    )


@router.post(
    "/memory/extract/business",
    response_model=BusinessMemoryExtractResponse,
    tags=["Memory"],
    summary="从业务数据提炼长期记忆关键事件",
    description=(
        "从订单和工单中提炼长期关键事件。提炼后的结果会写入 memory_events，"
        "并在向量检索可用时同步写入向量索引。适合在业务数据新增或更新后触发。"
    ),
)
def extract_business_memory(
    payload: BusinessMemoryExtractRequest,
    db: Session = Depends(get_db),
) -> BusinessMemoryExtractResponse:
    customer = memory_service.get_customer(db, payload.customer_id, payload.customer_code)
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="customer not found",
        )

    memory_events = memory_service.refresh_business_memory(
        db=db,
        customer=customer,
    )
    return BusinessMemoryExtractResponse(
        customer_id=customer.id,
        event_count=len(memory_events),
        memory_events=memory_events,
    )


@router.post(
    "/memory/extract/conversation",
    response_model=ConversationMemoryExtractResponse,
    tags=["Memory"],
    summary="从短期对话提炼长期记忆画像与对话事件",
    description=(
        "从某个客户最近 N 条短期对话中提炼长期用户画像和对话类关键事件。"
        "这个接口不需要手工传对话文本，而是直接从 conversation_memories 里读取。"
    ),
)
def extract_conversation_memory(
    payload: ConversationMemoryExtractRequest,
    db: Session = Depends(get_db),
) -> ConversationMemoryExtractResponse:
    customer = customer_service.get_customer_by_id(db, payload.customer_id)
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="customer not found",
        )

    conversation_texts = memory_service.get_conversation_texts_for_extraction(
        db=db,
        customer_id=customer.id,
        limit=payload.recent_limit,
    )

    memory_events, user_profile = memory_service.refresh_conversation_memory(
        db=db,
        customer=customer,
        conversation_texts=conversation_texts,
    )
    return ConversationMemoryExtractResponse(
        customer_id=customer.id,
        event_count=len(memory_events),
        profile_updated=True,
        memory_events=memory_events,
        user_profile=user_profile,
    )


@router.get(
    "/memory/events",
    response_model=list[MemoryEventRead],
    tags=["Memory"],
    summary="查询长期记忆中的关键事件",
    description=(
        "查询某个客户当前已经沉淀的长期关键事件，包括业务数据提炼出的事件和"
        "短期对话提炼出的事件。"
    ),
)
def list_memory_events(
    customer_id: int,
    db: Session = Depends(get_db),
) -> list[MemoryEventRead]:
    customer = customer_service.get_customer_by_id(db, customer_id)
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="customer not found",
        )
    return memory_service.list_memory_events(db, customer_id)


@router.post(
    "/memory/search/events",
    response_model=MemoryEventSearchResponse,
    tags=["Memory"],
    summary="混合检索长期记忆关键事件",
    description=(
        "根据用户问题在长期关键事件里做混合检索。系统会同时做关键词匹配和向量检索，"
        "返回最相关的 topN 条事件，并标明每条结果是关键词命中、向量命中还是混合命中。"
    ),
)
def search_memory_events(
    payload: MemoryEventSearchRequest,
    db: Session = Depends(get_db),
) -> MemoryEventSearchResponse:
    customer = memory_service.get_customer(db, payload.customer_id, payload.customer_code)
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="customer not found",
        )

    results = memory_service.search_memory_events(
        db=db,
        customer_id=customer.id,
        query=payload.query,
        top_n=payload.top_n,
    )
    return MemoryEventSearchResponse(
        customer_id=customer.id,
        query=payload.query,
        top_n=payload.top_n,
        results=[
            MemoryEventSearchItem(
                **MemoryEventRead.model_validate(item["event"]).model_dump(),
                retrieval_score=item["retrieval_score"],
                retrieval_sources=item["retrieval_sources"],
                retrieval_label=_build_retrieval_label(item["retrieval_sources"]),
                matched_by_keyword="keyword" in item["retrieval_sources"],
                matched_by_vector="vector" in item["retrieval_sources"],
                keyword_score=item.get("keyword_score", 0.0),
                vector_score=item.get("vector_score", 0.0),
            )
            for item in results
        ],
    )


@router.post(
    "/memory/cleanup",
    tags=["Memory"],
    summary="清理过期的长期记忆事件",
    description="删除超过指定天数的记忆事件。默认清理 90 天前的事件。",
)
def cleanup_memory_events(
    customer_id: int,
    max_age_days: int = 90,
    db: Session = Depends(get_db),
) -> dict:
    customer = customer_service.get_customer_by_id(db, customer_id)
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="customer not found",
        )
    deleted = memory_service.cleanup_expired_events(db, customer_id, max_age_days)
    db.commit()
    return {"customer_id": customer_id, "deleted": deleted, "max_age_days": max_age_days}


@router.get(
    "/memory/profile",
    response_model=UserProfileRead,
    tags=["Memory"],
    summary="查询长期记忆中的用户画像",
    description=(
        "读取某个客户已经沉淀的长期用户画像，包括画像摘要、沟通风格、偏好主题、"
        "稳定偏好和画像来源。"
    ),
)
def get_user_profile(
    customer_id: int,
    db: Session = Depends(get_db),
) -> UserProfileRead:
    customer = customer_service.get_customer_by_id(db, customer_id)
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="customer not found",
        )
    user_profile = memory_service.get_user_profile(db, customer_id)
    if user_profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="user profile not found",
        )
    return user_profile


@router.post(
    "/customers",
    response_model=CustomerRead,
    status_code=status.HTTP_201_CREATED,
    tags=["Customers"],
    summary="创建客户",
    description=(
        "创建一条新的客户信息。适合录入新客户时使用，内容包括客户编号、姓名、"
        "联系方式、邮箱、会员等级等资料。"
    ),
)
def create_customer(payload: CustomerCreate, db: Session = Depends(get_db)) -> CustomerRead:
    existing = customer_service.get_customer_by_code(db, payload.customer_code)
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="customer_code already exists",
        )
    return customer_service.create_customer(db, payload)


@router.get(
    "/customers",
    response_model=list[CustomerRead],
    tags=["Customers"],
    summary="查询客户列表",
    description="查询系统里的客户列表，适合做后台管理、调试和测试数据检查。",
)
def list_customers(db: Session = Depends(get_db)) -> list[CustomerRead]:
    return customer_service.list_customers(db)


@router.get(
    "/customers/{customer_id}",
    response_model=CustomerRead,
    tags=["Customers"],
    summary="按 ID 查询客户",
    description="按数据库中的 customer_id 查询一位客户的资料。",
)
def get_customer(customer_id: int, db: Session = Depends(get_db)) -> CustomerRead:
    customer = customer_service.get_customer_by_id(db, customer_id)
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="customer not found")
    return customer


@router.put(
    "/customers/{customer_id}",
    response_model=CustomerRead,
    tags=["Customers"],
    summary="更新客户信息",
    description="更新某位客户的基础信息，例如手机号、邮箱、地址、会员等级等。",
)
def update_customer(
    customer_id: int,
    payload: CustomerUpdate,
    db: Session = Depends(get_db),
) -> CustomerRead:
    customer = customer_service.get_customer_by_id(db, customer_id)
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="customer not found")
    return customer_service.update_customer(db, customer, payload)


@router.post(
    "/orders",
    response_model=OrderRead,
    status_code=status.HTTP_201_CREATED,
    tags=["Orders"],
    summary="创建订单",
    description=(
        "创建一条订单记录。订单用于保存商品购买信息，包括商品名称、数量、金额、"
        "物流信息和订单状态。"
    ),
)
def create_order(
    payload: OrderCreate, db: Session = Depends(get_db)
) -> OrderRead:
    if not order_service.customer_exists(db, payload.customer_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="customer not found")
    return order_service.create_order(db, payload)


@router.get(
    "/orders",
    response_model=list[OrderRead],
    tags=["Orders"],
    summary="查询订单列表",
    description="查询订单列表。可以按 customer_id 过滤，只看某个客户的订单。",
)
def list_orders(
    customer_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
) -> list[OrderRead]:
    return order_service.list_orders(db, customer_id=customer_id)


@router.get(
    "/orders/{order_id}",
    response_model=OrderRead,
    tags=["Orders"],
    summary="按 ID 查询订单",
    description="按订单主键 order_id 查询单条订单详情。",
)
def get_order(order_id: int, db: Session = Depends(get_db)) -> OrderRead:
    order = order_service.get_order_by_id(db, order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="order not found")
    return order


@router.put(
    "/orders/{order_id}",
    response_model=OrderRead,
    tags=["Orders"],
    summary="更新订单",
    description="更新某条订单记录，例如修改订单状态、物流信息或备注。",
)
def update_order(
    order_id: int,
    payload: OrderUpdate,
    db: Session = Depends(get_db),
) -> OrderRead:
    order = order_service.get_order_by_id(db, order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="order not found")
    return order_service.update_order(db, order, payload)


@router.post(
    "/tickets",
    response_model=TicketRead,
    status_code=status.HTTP_201_CREATED,
    tags=["Tickets"],
    summary="创建工单",
    description=(
        "创建一条客服工单记录。工单用于保存售后问题和处理进度，包括问题类型、"
        "优先级、状态、描述和解决方案等。"
    ),
)
def create_ticket(
    payload: TicketCreate, db: Session = Depends(get_db)
) -> TicketRead:
    if not ticket_service.customer_exists(db, payload.customer_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="customer not found")
    return ticket_service.create_ticket(db, payload)


@router.get(
    "/tickets",
    response_model=list[TicketRead],
    tags=["Tickets"],
    summary="查询工单列表",
    description="查询工单列表。可以按 customer_id 过滤，只看某个客户的工单。",
)
def list_tickets(
    customer_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
) -> list[TicketRead]:
    return ticket_service.list_tickets(db, customer_id=customer_id)


@router.get(
    "/tickets/{ticket_id}",
    response_model=TicketRead,
    tags=["Tickets"],
    summary="按 ID 查询工单",
    description="按工单主键 ticket_id 查询单条工单详情。",
)
def get_ticket(
    ticket_id: int,
    db: Session = Depends(get_db),
) -> TicketRead:
    ticket = ticket_service.get_ticket_by_id(db, ticket_id)
    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ticket not found",
        )
    return ticket


@router.put(
    "/tickets/{ticket_id}",
    response_model=TicketRead,
    tags=["Tickets"],
    summary="更新工单",
    description="更新某条工单记录，例如修改问题类型、优先级、状态或填写解决方案。",
)
def update_ticket(
    ticket_id: int,
    payload: TicketUpdate,
    db: Session = Depends(get_db),
) -> TicketRead:
    ticket = ticket_service.get_ticket_by_id(db, ticket_id)
    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ticket not found",
        )
    return ticket_service.update_ticket(db, ticket, payload)


# ── Notifications ────────────────────────────────────────────


@router.get(
    "/notifications",
    response_model=list[NotificationRead],
    tags=["Notifications"],
    summary="获取客户通知",
)
def get_notifications(
    customer_id: int = Query(..., description="客户ID"),
    unread_only: bool = Query(False, description="仅未读"),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[NotificationRead]:
    if unread_only:
        return notification_service.get_unread_notifications(db, customer_id, limit)
    return notification_service.get_all_notifications(db, customer_id, limit)


@router.put(
    "/notifications/{notification_id}/read",
    tags=["Notifications"],
    summary="标记单条通知已读",
)
def mark_notification_read(
    notification_id: int,
    customer_id: int = Query(..., description="客户ID"),
    db: Session = Depends(get_db),
) -> dict:
    ok = notification_service.mark_read(db, notification_id, customer_id)
    if not ok:
        raise HTTPException(status_code=404, detail="notification not found")
    return {"success": True}


@router.put(
    "/notifications/read-all",
    tags=["Notifications"],
    summary="标记全部通知已读",
)
def mark_all_notifications_read(
    customer_id: int = Query(..., description="客户ID"),
    db: Session = Depends(get_db),
) -> dict:
    count = notification_service.mark_all_read(db, customer_id)
    return {"success": True, "marked_count": count}
