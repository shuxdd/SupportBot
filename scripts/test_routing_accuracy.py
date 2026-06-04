"""
测试 Agent 意图路由准确率。
50 条测试对话，覆盖 order / ticket / policy / general / handoff 五类意图。
每条用 3 温度采样投票（和线上一致），统计分类准确率。
"""

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# 加载 .env
env_path = Path(__file__).resolve().parent.parent / ".env"
if env_path.exists():
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.llm.qwen_client import QwenClient

# ============================================================
# 50 条测试数据：(query, expected_intent)
# ============================================================
TEST_CASES = [
    # === order（12 条）===
    ("我上个月买的那个耳机到哪了", "order"),
    ("帮我查一下订单号 ORD20260501001 的物流信息", "order"),
    ("有没有蓝牙音箱推荐", "order"),
    ("我想买一台笔记本电脑，有什么优惠活动吗", "order"),
    ("帮我取消订单 ORD20260501003", "order"),
    ("我的订单付款了但是显示待支付", "order"),
    ("这个商品能改一下收货地址吗", "order"),
    ("我想查一下最近下了几单", "order"),
    ("帮我看看 P0003 这个商品的详细信息", "order"),
    ("我的快递显示已签收但我没收到", "order"),
    ("订单里的商品能换一个颜色吗", "order"),
    ("帮我看下 C0001 这个客户的订单", "order"),

    # === ticket（10 条）===
    ("我的售后工单处理到哪一步了", "ticket"),
    ("上次投诉的问题还没解决，帮我查一下进度", "ticket"),
    ("我的手机维修好了吗", "ticket"),
    ("帮我查一下 C0002 的售后工单", "ticket"),
    ("我要投诉上次客服态度差", "ticket"),
    ("我申请退货三天了还没人处理", "ticket"),
    ("维修单号 HF20260501ABC 的处理结果是什么", "ticket"),
    ("我的换货申请通过了吗", "ticket"),
    ("之前提交的售后申请能帮我催一下吗", "ticket"),
    ("产品有质量问题，售后进度怎么查", "ticket"),

    # === policy（12 条）===
    ("你们的退货政策是什么", "policy"),
    ("买了七天之内可以无理由退货吗", "policy"),
    ("保修期是多久", "policy"),
    ("运费险怎么用", "policy"),
    ("发票怎么开", "policy"),
    ("退款一般几天到账", "policy"),
    ("质量问题退货谁承担运费", "policy"),
    ("会员有什么权益", "policy"),
    ("你们发什么快递", "policy"),
    ("保修期内人为损坏能免费修吗", "policy"),
    ("用优惠券买的东西退货怎么退", "policy"),
    ("取消订单后多久退款到账", "policy"),

    # === general（10 条）===
    ("你好", "general"),
    ("你们客服上班时间是几点", "general"),
    ("今天天气真好啊", "general"),
    ("你能帮我做什么", "general"),
    ("你们公司在哪里", "general"),
    ("我就是随便看看", "general"),
    ("谢谢你的帮助", "general"),
    ("你是机器人还是真人", "general"),
    ("有没有什么活动推荐", "general"),
    ("我想了解一下你们的品牌故事", "general"),

    # === handoff（6 条）===
    ("转人工", "handoff"),
    ("我要找你们经理", "handoff"),
    ("让真人客服来跟我说", "handoff"),
    ("你解决不了，叫你们领导来", "handoff"),
    ("我要投诉到消费者协会，找你们负责人", "handoff"),
    ("别跟我说这些，我要转人工客服", "handoff"),
]

# 10 条模糊用例：expected 是可接受意图的列表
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
    """3 温度采样投票，返回 (intent, confidence)。"""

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

    results = []
    correct = 0
    total = 0

    # 按意图分类统计（仅精确用例）
    stats: dict[str, dict] = {}

    # ---- Part 1: 50 条精确用例 ----
    print(f"Part 1: 精确用例，共 {len(TEST_CASES)} 条\n")
    print(f"{'#':<4} {'查询':<30} {'期望':<10} {'实际':<10} {'置信度':<8} {'结果'}")
    print("-" * 80)

    for i, (query, expected) in enumerate(TEST_CASES, 1):
        predicted, confidence = classify_intent(client, query)
        is_correct = predicted == expected
        if is_correct:
            correct += 1
        total += 1

        mark = "OK" if is_correct else "MISS"
        print(f"{i:<4} {query:<28} {expected:<10} {predicted:<10} {confidence:<8} {mark}")

        if expected not in stats:
            stats[expected] = {"total": 0, "correct": 0, "missed_as": {}}
        stats[expected]["total"] += 1
        if is_correct:
            stats[expected]["correct"] += 1
        else:
            stats[expected]["missed_as"][predicted] = (
                stats[expected]["missed_as"].get(predicted, 0) + 1
            )

        results.append({
            "query": query,
            "expected": expected,
            "predicted": predicted,
            "confidence": confidence,
            "correct": is_correct,
            "type": "exact",
        })

    # ---- Part 2: 10 条模糊用例 ----
    print(f"\nPart 2: 模糊用例，共 {len(AMBIGUOUS_CASES)} 条（可接受多个意图）\n")
    print(f"{'#':<4} {'查询':<30} {'可接受':<20} {'实际':<10} {'置信度':<8} {'结果'}")
    print("-" * 80)

    ambiguous_correct = 0
    for i, (query, acceptable) in enumerate(AMBIGUOUS_CASES, 1):
        predicted, confidence = classify_intent(client, query)
        is_correct = predicted in acceptable
        if is_correct:
            correct += 1
            ambiguous_correct += 1
        total += 1

        accept_str = "/".join(acceptable)
        mark = "OK" if is_correct else "MISS"
        print(f"{i:<4} {query:<28} {accept_str:<20} {predicted:<10} {confidence:<8} {mark}")

        results.append({
            "query": query,
            "expected": acceptable,
            "predicted": predicted,
            "confidence": confidence,
            "correct": is_correct,
            "type": "ambiguous",
        })

    # ---- 汇总 ----
    exact_correct = sum(1 for r in results if r["type"] == "exact" and r["correct"])
    exact_total = sum(1 for r in results if r["type"] == "exact")
    amb_total = sum(1 for r in results if r["type"] == "ambiguous")

    print("\n" + "=" * 80)
    print(f"精确用例准确率: {exact_correct}/{exact_total} = {exact_correct/exact_total*100:.1f}%")
    print(f"模糊用例准确率: {ambiguous_correct}/{amb_total} = {ambiguous_correct/amb_total*100:.1f}%")
    print(f"总体准确率:     {correct}/{total} = {correct/total*100:.1f}%")
    print("=" * 80)

    print(f"\n{'意图':<10} {'准确数/总数':<12} {'准确率':<8} {'误分类详情'}")
    print("-" * 60)
    for intent in ["order", "ticket", "policy", "general", "handoff"]:
        s = stats.get(intent, {"total": 0, "correct": 0, "missed_as": {}})
        if s["total"] == 0:
            continue
        rate = s["correct"] / s["total"] * 100
        miss_detail = ", ".join(
            f"→{k}({v})" for k, v in s["missed_as"].items()
        ) if s["missed_as"] else "-"
        print(f"{intent:<10} {s['correct']}/{s['total']:<10} {rate:<8.1f} {miss_detail}")

    # 保存详细结果
    output_path = Path(__file__).resolve().parent.parent / "data" / "routing_test_results.json"
    output_path.parent.mkdir(exist_ok=True)
    output_path.write_text(
        json.dumps(results, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\n详细结果已保存到 {output_path}")


if __name__ == "__main__":
    main()
