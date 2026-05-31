import json
import logging
import re
from typing import Any, Callable, Dict, List, Optional

from sqlalchemy.orm import Session

from app.llm.qwen_client import QwenClient
from app.llm.qwen_mcp_agent import QwenMCPAgent, AgentConfig
from app.services import mcp_tool_service

logger = logging.getLogger("uvicorn.error")

SUB_AGENT_CONFIGS: dict[str, AgentConfig] = {
    "order": AgentConfig(
        name="order",
        system_prompt=(
            "你是电商客服订单助手。可以查询订单状态、物流信息、商品搜索和商品详情，也可以帮用户创建新订单、取消订单、确认付款。\n"
            "涉及客户隐私数据时，优先完成身份验证。\n"
            "当出现以下情况时，使用 transfer_to_human 工具转接人工客服：\n"
            "1. 用户身份验证连续失败\n"
            "2. 用户明确要求转接人工或投诉上级\n"
            "3. 无法从现有工具和数据中找到答案"
        ),
        tool_names=[
            "verify_customer_identity",
            "get_customer_profile",
            "get_customer_orders",
            "create_order",
            "update_order",
            "cancel_order",
            "confirm_payment",
            "search_products",
            "get_product_details",
            "track_shipment",
            "search_knowledge_base",
            "transfer_to_human",
        ],
    ),
    "ticket": AgentConfig(
        name="ticket",
        system_prompt=(
            "你是电商客服售后工单助手。专注于查询售后工单、投诉进度和维修状态。\n"
            "涉及客户隐私数据时，优先完成身份验证。\n"
            "当以下情况时，使用 transfer_to_human 工具转接人工客服：\n"
            "1. 用户身份验证连续失败\n"
            "2. 用户明确要求转接人工或投诉上级\n"
            "3. 无法从现有工具和数据中找到答案"
        ),
        tool_names=[
            "verify_customer_identity",
            "get_customer_profile",
            "get_customer_tickets",
            "search_knowledge_base",
            "transfer_to_human",
        ],
    ),
    "policy": AgentConfig(
        name="policy",
        system_prompt=(
            "你是电商客服政策助手。专注于回答退货退款、保修、配送等政策问题。\n"
            "如果用户询问的政策细节不在知识库中，告知用户已有信息并建议转接人工。"
        ),
        tool_names=[
            "search_knowledge_base",
            "transfer_to_human",
        ],
        enable_planner=False,
    ),
}


class AgentOrchestrator:
    def __init__(self, db: Session, llm_client: QwenClient):
        self.db = db
        self.llm_client = llm_client

    def run(
        self,
        user_query: str,
        images: Optional[List[Dict[str, Any]]] = None,
        memory_context: Optional[Dict[str, Any]] = None,
        debug_planner: bool = False,
        progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
        stream_callback: Optional[Callable[[str], None]] = None,
    ) -> Dict[str, Any]:
        if progress_callback:
            progress_callback({"type": "status", "stage": "planning"})

        # 用通用 Agent 的 Planner 同时获取意图和计划
        planner_agent = QwenMCPAgent(
            db=self.db,
            llm_client=self.llm_client,
            config=AgentConfig(),
        )
        execution_plan, planner_debug = planner_agent._build_execution_plan(
            user_query=user_query,
            has_images=bool(images),
        )

        intent = execution_plan.get("intent", "general")
        confidence = execution_plan.get("confidence", 0.5)
        logger.info(
            "Intent from planner: intent=%s confidence=%.2f",
            intent,
            confidence,
        )

        if intent == "handoff" and confidence >= 0.6:
            if progress_callback:
                progress_callback({"type": "status", "stage": "handoff"})
            return self._direct_handoff(user_query, memory_context)

        config = SUB_AGENT_CONFIGS.get(intent)
        if config is None:
            config = AgentConfig()
        logger.info(
            "Dispatching to agent=%s for intent=%s",
            config.name,
            intent,
        )

        if progress_callback:
            progress_callback(
                {
                    "type": "status",
                    "stage": "executing",
                    "agent": config.name,
                    "intent": intent,
                }
            )

        agent = QwenMCPAgent(
            db=self.db,
            llm_client=self.llm_client,
            config=config,
        )
        result = agent.run(
            user_query=user_query,
            images=images or [],
            debug_planner=debug_planner,
            memory_context=memory_context,
            progress_callback=progress_callback,
            execution_plan=execution_plan,
            stream_callback=stream_callback,
        )

        handoff = self._check_handoff_conditions(result)
        if handoff:
            result["handoff"] = handoff
            result["answer"] = (
                result.get("answer", "")
                + "\n\n---\n[系统提示：已为您转接人工客服，请稍候。]"
            )

        result["intent"] = intent
        return result

    def _direct_handoff(
        self,
        query: str,
        memory_context: Optional[dict],
    ) -> Dict[str, Any]:
        customer_code = self._extract_customer_code(query)
        result = mcp_tool_service.transfer_to_human(
            self.db,
            customer_code=customer_code or "unknown",
            issue_summary=query[:200],
            reason="用户主动要求转接人工客服",
            priority="medium",
        )
        return {
            "answer": result.get("message", "已为您转接人工客服。"),
            "tool_outputs": [
                {
                    "tool_name": "transfer_to_human",
                    "arguments": {},
                    "result": result,
                }
            ],
            "handoff": result,
            "intent": "handoff",
        }

    def _check_handoff_conditions(
        self,
        result: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        for output in result.get("tool_outputs", []):
            if output["tool_name"] == "transfer_to_human":
                return output["result"]
        return None

    def _extract_customer_code(self, query: str) -> Optional[str]:
        match = re.search(r"C\d{4,}", query, flags=re.IGNORECASE)
        if match:
            return match.group(0).upper()
        return None
