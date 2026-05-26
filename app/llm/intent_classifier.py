import json
import logging
from typing import Optional

from pydantic import BaseModel, Field

from app.llm.qwen_client import QwenClient

logger = logging.getLogger("uvicorn.error")

CLASSIFIER_PROMPT = """
你是一个客服查询意图分类器。请判断用户问题属于以下哪一类：

- order: 查询订单、物流、商品信息
- ticket: 查询售后工单、投诉、维修进度
- policy: 查询退货退款政策、保修政策、配送政策等规则
- general: 综合查询，或无法明确归类的常规客服咨询
- handoff: 明确要求转接人工客服、投诉上级、情绪激动要求找负责人

仅输出 JSON，不要解释：
{"intent": "order|ticket|policy|general|handoff", "confidence": 0.0-1.0, "reasoning": "简短理由"}
""".strip()


class IntentResult(BaseModel):
    intent: str = Field(pattern=r"^(order|ticket|policy|general|handoff)$")
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning: str


class IntentClassifier:
    def __init__(self, llm_client: QwenClient):
        self.llm_client = llm_client

    def classify(
        self,
        query: str,
        memory_context: Optional[dict] = None,
    ) -> IntentResult:
        user_content = f"用户问题：{query}"
        if memory_context:
            events = memory_context.get("relevant_events", [])
            if events:
                user_content += (
                    "\n\n用户近期相关事件："
                    + json.dumps(
                        [{"title": e["title"]} for e in events[:3]],
                        ensure_ascii=False,
                    )
                )

        response = self.llm_client.complete(
            messages=[
                {"role": "system", "content": CLASSIFIER_PROMPT},
                {"role": "user", "content": user_content},
            ],
            temperature=0.1,
        )
        return self._parse(response["content"])

    def _parse(self, content: str) -> IntentResult:
        try:
            data = json.loads(content)
            return IntentResult(**data)
        except (json.JSONDecodeError, ValueError):
            logger.warning("Failed to parse intent classification: %s", content[:100])
            return IntentResult(
                intent="general", confidence=0.5, reasoning="解析失败，默认使用通用意图"
            )
