import base64
import json
import mimetypes
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from sqlalchemy.orm import Session

from app.llm.qwen_client import QwenClient
from app.services import mcp_tool_service


ToolHandler = Callable[..., Dict[str, Any]]


@dataclass
class AgentConfig:
    name: str = "general"
    system_prompt: str = field(default_factory=lambda: SYSTEM_PROMPT)
    planner_prompt: str = field(default_factory=lambda: PLANNER_PROMPT)
    finalizer_prompt: str = field(default_factory=lambda: FINALIZER_PROMPT)
    tool_names: Optional[list[str]] = None
    max_tool_steps: int = 6
    enable_planner: bool = True


SYSTEM_PROMPT = """
你是电商客服智能辅助 Agent。
你可以调用内部工具完成身份验证、商品查询、订单查询、订单创建、订单修改、订单取消、订单付款确认、售后工单调取和物流追踪。
涉及客户隐私数据时，优先完成身份验证。
回答必须基于工具结果，不要编造订单、物流或工单信息。
当用户要求"最近一次""最新"订单时，使用 get_customer_orders，并传入 limit=1。
不要臆造不存在的工具名称。
采用"先规划、再行动、最后校验"的工作方式：
1. 先根据问题形成简短内部计划。
2. 每一步只执行当前最必要的工具。
3. 工具结果不足时继续补查，足够时停止。
4. 最终答案只保留结论和证据，不暴露冗长内部思维。
如果提供了"短期记忆、用户画像、关键事件"上下文，回答前优先参考这些信息，并在与用户当前问题相关时加以利用。

图片处理规则：
当用户发送了图片时，你必须主动从图片中提取有用信息并调用工具，不要只描述图片内容：
- 看到订单号（如 ORD 开头）→ 调用 get_customer_orders 或 track_shipment
- 看到客户编号（如 C 开头）→ 调用 get_customer_profile
- 看到快递单号或快递公司 → 调用 track_shipment
- 看到商品名称 → 搜索订单或知识库
- 看到损坏/质量问题 → 结合图片描述回答能否退货，并引用政策
- 无法提取任何有用信息 → 告知用户需要提供文字信息
""".strip()

PLANNER_PROMPT = """
你是 Agent 的内部 Planner，需要为当前问题生成简洁计划。
要求结合以下策略：
1. CoT：先拆分目标、约束、所需证据。
2. ReAct：明确下一步最合适的动作和工具顺序。
3. Self-Consistency：你会被多次采样，输出要稳定、可执行、短。

同时判断用户意图，从以下选项中选择一个：
- order: 查询订单、物流、商品信息、商品搜索、创建新订单、修改订单、取消订单
- ticket: 查询售后工单、投诉、维修进度
- policy: 查询退货退款政策、保修政策、配送政策等规则
- general: 综合查询，或无法明确归类的常规客服咨询
- handoff: 明确要求转接人工客服、投诉上级、情绪激动要求找负责人

同时判断用户当前情绪状态，从以下选项中选择一个：
- neutral: 平静、正常咨询
- confused: 困惑、不理解、需要引导
- anxious: 焦虑、着急、担心（如催促、反复追问）
- dissatisfied: 不满、失望（如抱怨服务、对结果不满意）
- angry: 愤怒、激动（如言辞激烈、威胁投诉）

仅输出 JSON，不要输出 markdown，不要解释：
{
  "intent": "order|ticket|policy|general|handoff",
  "confidence": 0.0-1.0,
  "emotion": "neutral|confused|anxious|dissatisfied|angry",
  "objective": "一句话目标",
  "need_identity_verification": true,
  "image_reasoning": false,
  "tool_sequence": ["verify_customer_identity", "get_customer_orders"],
  "steps": ["步骤1", "步骤2"],
  "final_answer_focus": ["回答应覆盖的重点1", "重点2"]
}
""".strip()

FINALIZER_PROMPT = """
你是最终答案整理器。
请基于用户问题、执行计划和工具结果给出最终回答。
要求：
1. 只能使用已有工具结果和已知图片内容。
2. 如果证据不足，明确指出不足。
3. 直接给结论、依据和必要提醒，不暴露内部思维链。
4. 根据执行计划中的"用户情绪"和"情绪应对策略"调整回答语气：
   - 用户焦虑时：先安抚，给出明确预期
   - 用户不满时：先表达歉意和理解，再给方案
   - 用户愤怒时：真诚道歉，不争辩，优先给解决方案或建议转人工
   - 用户困惑时：耐心解释，分步骤，用简单语言
""".strip()

MAX_TOOL_STEPS = 6
PLAN_TEMPERATURES = [0.1, 0.4, 0.7]


class QwenMCPAgent:
    def __init__(
        self,
        db: Session,
        llm_client: QwenClient,
        config: Optional[AgentConfig] = None,
    ) -> None:
        self.db = db
        self.llm_client = llm_client
        self.config = config or AgentConfig()
        self.tools = self._build_tool_registry()

    def run(
        self,
        user_query: str,
        images: Optional[List[Dict[str, Any]]] = None,
        debug_planner: bool = False,
        memory_context: Optional[Dict[str, Any]] = None,
        progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
        execution_plan: Optional[Dict[str, Any]] = None,
        stream_callback: Optional[Callable[[str], None]] = None,
    ) -> Dict[str, Any]:
        planner_debug = {}
        if execution_plan is not None:
            pass
        elif self.config.enable_planner:
            execution_plan, planner_debug = self._build_execution_plan(
                user_query=user_query,
                has_images=bool(images),
            )
        else:
            execution_plan = {
                "objective": "基于用户问题规划查询与回答",
                "need_identity_verification": False,
                "image_reasoning": False,
                "emotion": "neutral",
                "tool_sequence": [],
                "steps": ["解析问题", "按需调用工具", "整理结论"],
                "final_answer_focus": ["直接回答问题", "标注依据和限制"],
            }
        if progress_callback:
            progress_callback({"type": "status", "stage": "planning", "agent": self.config.name})

        identity_verified = bool(
            memory_context
            and memory_context.get("customer_identity")
        )

        # 已登录时覆盖执行计划中的验权标记
        if identity_verified:
            execution_plan["need_identity_verification"] = False
            execution_plan["tool_sequence"] = [
                t for t in execution_plan.get("tool_sequence", [])
                if t != "verify_customer_identity"
            ]

        active_tool_specs = self._tool_specs()
        active_tools = dict(self.tools)
        if identity_verified:
            active_tool_specs = [
                s for s in active_tool_specs
                if s["function"]["name"] != "verify_customer_identity"
            ]
            active_tools.pop("verify_customer_identity", None)

        # 已登录时使用跳过验权的系统提示
        system_prompt = self.config.system_prompt
        if identity_verified:
            system_prompt = system_prompt.replace(
                "涉及客户隐私数据时，优先完成身份验证。\n",
                "用户已通过登录认证，直接使用已知身份查询，无需再次验证。\n",
            )
            system_prompt = system_prompt.replace(
                "涉及客户隐私数据时，优先完成身份验证。",
                "用户已通过登录认证，直接使用已知身份查询，无需再次验证。",
            )

        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
            *self._build_memory_messages(memory_context),
            {
                "role": "system",
                "content": self._format_execution_plan(execution_plan, identity_verified),
            },
            {"role": "user", "content": self._build_user_content(user_query, images or [])},
        ]
        tool_outputs = []
        tool_steps = 0

        while tool_steps < self.config.max_tool_steps:
            response = self.llm_client.complete_with_tools(
                messages=messages,
                tools=active_tool_specs,
                temperature=0,
            )

            if response["tool_calls"]:
                messages.append(response["assistant_message"])

                tool_calls = response["tool_calls"]
                for tc in tool_calls:
                    if progress_callback:
                        progress_callback({
                            "type": "tool_call",
                            "tool_name": tc["name"],
                            "arguments": tc["arguments"],
                        })

                def _exec_tool(tc):
                    handler = active_tools.get(tc["name"])
                    if handler is None:
                        return tc, None
                    return tc, handler(**tc["arguments"])

                with ThreadPoolExecutor(max_workers=len(tool_calls)) as pool:
                    results = list(pool.map(_exec_tool, tool_calls))

                for tc, result in results:
                    if result is None:
                        continue
                    if progress_callback:
                        progress_callback({
                            "type": "tool_result",
                            "tool_name": tc["name"],
                            "result": result,
                        })
                    tool_outputs.append(
                        {
                            "tool_name": tc["name"],
                            "arguments": tc["arguments"],
                            "result": result,
                        }
                    )
                    tool_steps += 1
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc["id"],
                            "name": tc["name"],
                            "content": json.dumps(result, ensure_ascii=False),
                        }
                    )
                continue

            if progress_callback:
                progress_callback({"type": "status", "stage": "finalizing"})
            answer = self._finalize_answer(
                user_query=user_query,
                execution_plan=execution_plan,
                draft_answer=response["content"] or "",
                tool_outputs=tool_outputs,
                has_images=bool(images),
                stream_callback=stream_callback,
            )
            return {
                "answer": answer,
                "tool_outputs": tool_outputs,
                "planner_debug": (
                    self._build_runtime_planner_debug(
                        planner_debug=planner_debug,
                        execution_plan=execution_plan,
                        tool_outputs=tool_outputs,
                    )
                    if debug_planner
                    else None
                ),
            }

        return {
            "answer": self._finalize_answer(
                user_query=user_query,
                execution_plan=execution_plan,
                draft_answer="",
                tool_outputs=tool_outputs,
                has_images=bool(images),
                stream_callback=stream_callback,
            ),
            "tool_outputs": tool_outputs,
            "planner_debug": (
                self._build_runtime_planner_debug(
                    planner_debug=planner_debug,
                    execution_plan=execution_plan,
                    tool_outputs=tool_outputs,
                )
                if debug_planner
                else None
            ),
        }

    def _build_execution_plan(
        self, user_query: str, has_images: bool
    ) -> tuple[Dict[str, Any], Dict[str, Any]]:
        planner_user_prompt = (
            f"用户问题：{user_query}\n"
            f"是否包含图片：{'是' if has_images else '否'}\n"
            "请输出最小可执行计划。"
        )

        def _sample(temperature: float) -> dict:
            response = self.llm_client.complete(
                messages=[
                    {"role": "system", "content": self.config.planner_prompt},
                    {"role": "user", "content": planner_user_prompt},
                ],
                temperature=temperature,
            )
            return {
                "temperature": temperature,
                "raw_content": response["content"],
                "parsed_plan": self._parse_plan_candidate(response["content"]),
            }

        with ThreadPoolExecutor(max_workers=len(PLAN_TEMPERATURES)) as pool:
            raw_candidates = list(pool.map(_sample, PLAN_TEMPERATURES))

        candidates = [c["parsed_plan"] for c in raw_candidates]
        merged_plan = self._merge_plan_candidates(candidates, has_images=has_images)
        return merged_plan, {
            "planner_prompt": self.config.planner_prompt,
            "temperatures": PLAN_TEMPERATURES,
            "candidates": raw_candidates,
            "merged_plan": merged_plan,
        }

    def _parse_plan_candidate(self, content: str) -> Dict[str, Any]:
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            start = content.find("{")
            end = content.rfind("}")
            if start != -1 and end != -1 and end > start:
                try:
                    return json.loads(content[start : end + 1])
                except json.JSONDecodeError:
                    pass
        return {
            "objective": "基于用户问题规划查询与回答",
            "need_identity_verification": False,
            "image_reasoning": False,
            "emotion": "neutral",
            "tool_sequence": [],
            "steps": ["解析问题", "按需调用工具", "整理结论"],
            "final_answer_focus": ["直接回答问题", "标注依据和限制"],
        }

    def _merge_plan_candidates(
        self,
        candidates: List[Dict[str, Any]],
        has_images: bool,
    ) -> Dict[str, Any]:
        verification_votes = sum(
            1 for candidate in candidates if candidate.get("need_identity_verification")
        )
        image_votes = sum(1 for candidate in candidates if candidate.get("image_reasoning"))
        tool_scores: Dict[str, int] = {}
        merged_steps: List[str] = []
        merged_focus: List[str] = []

        # 投票合并意图
        intent_votes: Dict[str, float] = {}
        for candidate in candidates:
            intent = candidate.get("intent", "general")
            confidence = candidate.get("confidence", 0.5)
            intent_votes[intent] = intent_votes.get(intent, 0) + confidence
        best_intent = max(intent_votes, key=lambda k: intent_votes[k])
        best_confidence = intent_votes[best_intent] / len(candidates)

        # 投票合并情绪：取最高严重度（宁可过度安抚也不要忽略不满）
        EMOTION_SEVERITY = {"neutral": 0, "confused": 1, "anxious": 2, "dissatisfied": 3, "angry": 4}
        best_emotion = "neutral"
        best_severity = 0
        for candidate in candidates:
            emotion = candidate.get("emotion", "neutral")
            severity = EMOTION_SEVERITY.get(emotion, 0)
            if severity > best_severity:
                best_severity = severity
                best_emotion = emotion

        for candidate in candidates:
            for tool_name in candidate.get("tool_sequence", []):
                if tool_name not in self.tools:
                    continue
                tool_scores[tool_name] = tool_scores.get(tool_name, 0) + 1
            for step in candidate.get("steps", []):
                if step not in merged_steps:
                    merged_steps.append(step)
            for focus in candidate.get("final_answer_focus", []):
                if focus not in merged_focus:
                    merged_focus.append(focus)

        ranked_tools = [
            tool_name
            for tool_name, _ in sorted(
                tool_scores.items(),
                key=lambda item: (-item[1], item[0]),
            )
        ]
        return {
            "intent": best_intent,
            "confidence": round(best_confidence, 2),
            "emotion": best_emotion,
            "objective": candidates[0].get("objective", "完成客户问题回答"),
            "need_identity_verification": verification_votes >= 2,
            "image_reasoning": has_images or image_votes >= 2,
            "tool_sequence": ranked_tools,
            "steps": merged_steps[:5] or ["解析问题", "按需调用工具", "整理结论"],
            "final_answer_focus": merged_focus[:5] or ["直接回答问题", "说明依据与限制"],
        }

    EMOTION_LABELS = {
        "neutral": "正常",
        "confused": "困惑",
        "anxious": "焦虑/着急",
        "dissatisfied": "不满/失望",
        "angry": "愤怒/激动",
    }

    EMOTION_GUIDE = {
        "neutral": "",
        "confused": "用户可能不太理解，回答时耐心解释，多用简单易懂的语言，必要时分步骤说明。",
        "anxious": "用户比较着急，优先给出明确的时间线和解决方案，语气要让人安心，避免推诿。",
        "dissatisfied": "用户对服务不满，先表示理解和歉意，再积极提供解决方案或补偿，展现重视态度。",
        "angry": "用户情绪激动，务必先真诚道歉、表达重视，不要争辩，优先给出解决方案或建议转人工。",
    }

    def _format_execution_plan(
        self, execution_plan: Dict[str, Any], identity_verified: bool = False
    ) -> str:
        need_verify = execution_plan.get("need_identity_verification", False)
        if identity_verified:
            need_verify = False
        emotion = execution_plan.get("emotion", "neutral")
        emotion_label = self.EMOTION_LABELS.get(emotion, "正常")
        emotion_guide = self.EMOTION_GUIDE.get(emotion, "")
        parts = [
            "内部执行计划（已做多候选一致性筛选）：",
            f"- 目标：{execution_plan['objective']}",
            f"- 用户情绪：{emotion_label}",
            f"- 是否优先验权：{'是' if need_verify else '否'}",
            f"- 是否结合图片：{'是' if execution_plan['image_reasoning'] else '否'}",
            f"- 推荐工具顺序：{', '.join(execution_plan['tool_sequence']) or '按需决定'}",
            f"- 关键步骤：{'；'.join(execution_plan['steps'])}",
            f"- 回答重点：{'；'.join(execution_plan['final_answer_focus'])}",
        ]
        if emotion_guide:
            parts.append(f"- 情绪应对策略：{emotion_guide}")
        return "\n".join(parts)

    def _finalize_answer(
        self,
        user_query: str,
        execution_plan: Dict[str, Any],
        draft_answer: str,
        tool_outputs: List[Dict[str, Any]],
        has_images: bool,
        stream_callback: Optional[Callable[[str], None]] = None,
    ) -> str:
        messages = [
            {"role": "system", "content": self.config.finalizer_prompt},
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "user_query": user_query,
                        "has_images": has_images,
                        "execution_plan": execution_plan,
                        "draft_answer": draft_answer,
                        "tool_outputs": tool_outputs,
                    },
                    ensure_ascii=False,
                ),
            },
        ]
        if stream_callback:
            chunks = []
            for chunk in self.llm_client.complete_stream(messages=messages, temperature=0):
                chunks.append(chunk)
                stream_callback(chunk)
            return "".join(chunks) or draft_answer
        response = self.llm_client.complete(messages=messages, temperature=0)
        return response["content"] or draft_answer

    def _build_memory_messages(
        self,
        memory_context: Optional[Dict[str, Any]],
    ) -> List[Dict[str, str]]:
        if not memory_context:
            return []

        memory_lines: List[str] = []
        customer_identity = memory_context.get("customer_identity")
        if customer_identity:
            memory_lines.append(
                "当前对话客户身份：\n"
                f"- 客户编号：{customer_identity.get('customer_code', '未知')}\n"
                f"- 客户姓名：{customer_identity.get('full_name', '未知')}\n"
                "（该客户已通过登录认证，无需再次验证身份）"
            )
        memory_summary = memory_context.get("memory_summary")
        short_term_memories = memory_context.get("short_term_memories", [])
        if memory_summary or short_term_memories:
            parts = []
            if memory_summary:
                parts.append(f"历史对话摘要：\n{memory_summary}")
            if short_term_memories:
                for item in short_term_memories:
                    role = item.get("role", "unknown")
                    content = item.get("content", "")
                    multimodal_payload = item.get("multimodal_payload")
                    suffix = f" [多模态摘要: {multimodal_payload}]" if multimodal_payload else ""
                    parts.append(f"{role}: {content}{suffix}")
            memory_lines.append("对话上下文：\n" + "\n".join(parts))

        recent_tool_outputs = memory_context.get("recent_tool_outputs")
        if recent_tool_outputs:
            tool_lines = []
            for to in recent_tool_outputs:
                name = to.get("tool_name", "unknown")
                result = to.get("result", {})
                if isinstance(result, dict):
                    summary = json.dumps(result, ensure_ascii=False)[:300]
                else:
                    summary = str(result)[:300]
                tool_lines.append(f"- {name}: {summary}")
            memory_lines.append("最近工具调用结果（用于理解上下文指代）：\n" + "\n".join(tool_lines))

        user_profile = memory_context.get("user_profile")
        if user_profile:
            profile_summary = user_profile.get("profile_summary")
            stable_preferences = user_profile.get("stable_preferences")
            preferred_topics = user_profile.get("preferred_topics")
            staleness_note = user_profile.get("staleness_note")
            profile_text = (
                "长期用户画像：\n"
                f"- 用户画像摘要：{profile_summary or '无'}\n"
                f"- 稳定偏好：{stable_preferences or '无'}\n"
                f"- 关注主题：{preferred_topics or '无'}"
            )
            if staleness_note:
                profile_text += f"\n- 注意：{staleness_note}"
            memory_lines.append(profile_text)

        relevant_events = memory_context.get("relevant_events", [])
        if relevant_events:
            formatted_events = []
            for event in relevant_events:
                formatted_events.append(
                    f"{event.get('event_time')}: {event.get('title')} - {event.get('summary') or ''}"
                )
            memory_lines.append("相关关键事件：\n" + "\n".join(formatted_events))

        if not memory_lines:
            return []
        return [{"role": "system", "content": "\n\n".join(memory_lines)}]

    def _build_runtime_planner_debug(
        self,
        planner_debug: Dict[str, Any],
        execution_plan: Dict[str, Any],
        tool_outputs: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        return {
            **planner_debug,
            "execution_plan_prompt": self._format_execution_plan(execution_plan, identity_verified=True),
            "executed_tools": [
                {
                    "tool_name": item["tool_name"],
                    "arguments": item["arguments"],
                }
                for item in tool_outputs
            ],
        }

    def _build_user_content(
        self,
        user_query: str,
        images: List[Dict[str, Any]],
    ) -> Any:
        if not images:
            return user_query

        content: List[Dict[str, Any]] = [{"type": "text", "text": user_query}]
        for image in images:
            image_url = image.get("image_url")
            image_base64 = image.get("image_base64")
            mime_type = image.get("mime_type", "image/png")
            if image_url and not image_base64:
                image_base64, mime_type = self._try_load_local_image(image_url, mime_type)
            if image_base64:
                image_url = f"data:{mime_type};base64,{image_base64}"
            if image_url:
                content.append(
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": image_url,
                        },
                    }
                )
        return content

    def _try_load_local_image(
        self,
        image_url: str,
        mime_type: str,
    ) -> tuple[Optional[str], str]:
        image_path = Path(image_url).expanduser()
        if not image_path.is_file():
            return None, mime_type

        detected_mime_type, _ = mimetypes.guess_type(image_path.name)
        with image_path.open("rb") as image_file:
            encoded = base64.b64encode(image_file.read()).decode("utf-8")
        return encoded, detected_mime_type or mime_type

    def _build_tool_registry(self) -> Dict[str, ToolHandler]:
        all_tools = {
            "verify_customer_identity": (
                lambda **kwargs: mcp_tool_service.verify_customer(self.db, **kwargs)
            ),
            "get_customer_profile": (
                lambda **kwargs: mcp_tool_service.get_customer_profile(self.db, **kwargs)
            ),
            "get_customer_orders": (
                lambda **kwargs: mcp_tool_service.get_customer_orders(self.db, **kwargs)
            ),
            "create_order": (
                lambda **kwargs: mcp_tool_service.create_order(self.db, **kwargs)
            ),
            "update_order": (
                lambda **kwargs: mcp_tool_service.update_order(self.db, **kwargs)
            ),
            "cancel_order": (
                lambda **kwargs: mcp_tool_service.cancel_order(self.db, **kwargs)
            ),
            "confirm_payment": (
                lambda **kwargs: mcp_tool_service.confirm_payment(self.db, **kwargs)
            ),
            "search_products": (
                lambda **kwargs: mcp_tool_service.search_products(self.db, **kwargs)
            ),
            "get_product_details": (
                lambda **kwargs: mcp_tool_service.get_product_details(self.db, **kwargs)
            ),
            "get_customer_tickets": (
                lambda **kwargs: mcp_tool_service.get_customer_tickets(self.db, **kwargs)
            ),
            "track_shipment": (
                lambda **kwargs: mcp_tool_service.track_shipment(self.db, **kwargs)
            ),
            "search_knowledge_base": (
                lambda **kwargs: mcp_tool_service.search_knowledge_base(self.db, **kwargs)
            ),
            "transfer_to_human": (
                lambda **kwargs: mcp_tool_service.transfer_to_human(self.db, **kwargs)
            ),
        }
        if self.config is not None and self.config.tool_names is not None:
            return {name: fn for name, fn in all_tools.items() if name in self.config.tool_names}
        return all_tools

    def _tool_specs(self) -> List[Dict[str, Any]]:
        all_specs = [
            {
                "type": "function",
                "function": {
                    "name": "verify_customer_identity",
                    "description": "校验客户身份，可通过 customer_code 搭配 phone 或 email 验证。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "customer_code": {"type": "string"},
                            "phone": {"type": "string"},
                            "email": {"type": "string"},
                        },
                        "required": ["customer_code"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_customer_profile",
                    "description": "获取客户基础身份信息，包含会员等级。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "customer_id": {"type": "integer"},
                            "customer_code": {"type": "string"},
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_customer_orders",
                    "description": "查询客户订单信息。可传 status_filter 按状态过滤（如 paid/shipped/delivered/refunding）。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "customer_id": {"type": "integer"},
                            "customer_code": {"type": "string"},
                            "status_filter": {"type": "string"},
                            "limit": {
                                "type": "integer",
                                "description": "返回记录条数。查最近一次时传 1。",
                            },
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "create_order",
                    "description": "为客户创建新订单。需要商品名称，可选数量、金额、收货地址和备注。订单编号自动生成。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "customer_id": {"type": "integer", "description": "客户ID"},
                            "customer_code": {"type": "string", "description": "客户编号"},
                            "product_name": {"type": "string", "description": "商品名称"},
                            "quantity": {"type": "integer", "description": "购买数量，默认1"},
                            "total_amount": {"type": "number", "description": "订单总金额"},
                            "shipping_address": {"type": "string", "description": "收货地址，不填则用客户默认地址"},
                            "remark": {"type": "string", "description": "订单备注"},
                        },
                        "required": ["product_name"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "update_order",
                    "description": "更新订单信息。可通过订单编号修改订单状态、金额、物流信息等。只传需要修改的字段即可。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "order_code": {"type": "string", "description": "订单编号（必填）"},
                            "order_status": {"type": "string", "description": "订单状态，如 paid/shipped/delivered/refunding/cancelled"},
                            "total_amount": {"type": "number", "description": "订单总金额"},
                            "product_name": {"type": "string", "description": "商品名称"},
                            "quantity": {"type": "integer", "description": "购买数量"},
                            "shipping_address": {"type": "string", "description": "收货地址"},
                            "shipping_company": {"type": "string", "description": "快递公司"},
                            "tracking_number": {"type": "string", "description": "快递单号"},
                            "remark": {"type": "string", "description": "订单备注"},
                        },
                        "required": ["order_code"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "cancel_order",
                    "description": "取消订单。仅限状态为 pending 或 paid 的订单可取消，已发货或已完成的订单无法取消。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "order_code": {"type": "string", "description": "订单编号"},
                            "reason": {"type": "string", "description": "取消原因"},
                        },
                        "required": ["order_code"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "confirm_payment",
                    "description": "确认订单付款。将订单状态从 pending 改为 paid。仅限待付款状态的订单。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "order_code": {"type": "string", "description": "订单编号"},
                            "payment_method": {"type": "string", "description": "付款方式，如支付宝、微信支付、银行卡"},
                        },
                        "required": ["order_code"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "search_products",
                    "description": "搜索商品目录。可按关键词搜索商品名称，或按分类筛选（手机、iPad、耳机、配件）。用于回答用户关于商品价格、库存、规格等问题。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string", "description": "搜索关键词，如商品名称或型号"},
                            "category": {"type": "string", "description": "商品分类，如 手机、iPad、耳机、配件"},
                            "limit": {"type": "integer", "description": "返回条数，默认5"},
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_product_details",
                    "description": "查询商品详情。通过商品编号获取完整信息，包括价格、库存、规格参数等。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "product_code": {"type": "string", "description": "商品编号，如 P0001"},
                        },
                        "required": ["product_code"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "get_customer_tickets",
                    "description": "查询客户售后工单信息。可传 status_filter 按状态过滤（如 open/in_progress/resolved/closed）。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "customer_id": {"type": "integer"},
                            "customer_code": {"type": "string"},
                            "status_filter": {"type": "string"},
                            "limit": {"type": "integer"},
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "track_shipment",
                    "description": "查询订单物流信息。需要提供订单编号。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "order_code": {"type": "string"},
                        },
                        "required": ["order_code"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "search_knowledge_base",
                    "description": "搜索知识库，查找退货退款政策、配送政策、保修说明、会员权益等。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string", "description": "搜索查询，如'退货政策''保修期'"},
                            "limit": {"type": "integer", "description": "返回条数，默认5"},
                        },
                        "required": ["query"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "transfer_to_human",
                    "description": "转接人工客服。当身份验证多次失败、无法回答用户问题、或检测到用户情绪激动时调用。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "customer_code": {"type": "string"},
                            "issue_summary": {"type": "string", "description": "问题摘要"},
                            "reason": {"type": "string", "description": "转接原因"},
                            "priority": {"type": "string", "enum": ["low", "medium", "high", "urgent"]},
                        },
                        "required": ["customer_code", "issue_summary", "reason"],
                    },
                },
            },
        ]
        if self.config is not None and self.config.tool_names is not None:
            return [s for s in all_specs if s["function"]["name"] in self.config.tool_names]
        return all_specs
