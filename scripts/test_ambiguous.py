"""只跑 10 条模糊用例"""

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

env_path = Path(__file__).resolve().parent.parent / ".env"
if env_path.exists():
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.llm.qwen_client import QwenClient

AMBIGUOUS_CASES = [
    ("帮我看看还能不能退", ["order", "policy"]),
    ("上次那个不满意", ["ticket", "general"]),
    ("我的那个东西怎么办", ["order", "ticket", "general"]),
    ("这个能不能换", ["order", "ticket", "policy"]),
    ("我之前买的那个有问题", ["order", "ticket"]),
    ("你们这个怎么处理", ["ticket", "policy", "general"]),
    ("钱什么时候退给我", ["order", "policy"]),
    ("帮我催一下", ["order", "ticket"]),
    ("这个不行啊", ["ticket", "general"]),
    ("到底能不能解决", ["ticket", "general", "handoff"]),
]

PLAN_TEMPERATURES = [0.1, 0.4, 0.7]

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
  "image_reasoning": false,
  "tool_sequence": ["get_customer_orders"],
  "steps": ["步骤1", "步骤2"],
  "final_answer_focus": ["回答应覆盖的重点1", "重点2"]
}
""".strip()


def parse_plan(content: str) -> dict:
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
    return {"intent": "general", "confidence": 0.0}


def classify_intent(client: QwenClient, query: str) -> tuple[str, float]:
    def _sample(temperature: float) -> dict:
        response = client.complete(
            messages=[
                {"role": "system", "content": PLANNER_PROMPT},
                {"role": "user", "content": f"用户问题：{query}\n是否包含图片：否\n请输出最小可执行计划。"},
            ],
            temperature=temperature,
        )
        return parse_plan(response["content"])

    with ThreadPoolExecutor(max_workers=3) as pool:
        candidates = list(pool.map(_sample, PLAN_TEMPERATURES))

    intent_votes: dict[str, float] = {}
    for c in candidates:
        intent = c.get("intent", "general")
        confidence = c.get("confidence", 0.5)
        intent_votes[intent] = intent_votes.get(intent, 0) + confidence

    best_intent = max(intent_votes, key=lambda k: intent_votes[k])
    best_confidence = intent_votes[best_intent] / len(candidates)
    return best_intent, round(best_confidence, 2)


def main():
    client = QwenClient()
    correct = 0

    print(f"{'#':<4} {'查询':<28} {'可接受':<22} {'实际':<10} {'置信度':<8} {'结果'}")
    print("-" * 80)

    for i, (query, acceptable) in enumerate(AMBIGUOUS_CASES, 1):
        predicted, confidence = classify_intent(client, query)
        is_correct = predicted in acceptable
        if is_correct:
            correct += 1

        accept_str = "/".join(acceptable)
        mark = "OK" if is_correct else "MISS"
        print(f"{i:<4} {query:<28} {accept_str:<22} {predicted:<10} {confidence:<8} {mark}")

    total = len(AMBIGUOUS_CASES)
    print(f"\n模糊用例准确率: {correct}/{total} = {correct/total*100:.1f}%")


if __name__ == "__main__":
    main()
