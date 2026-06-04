"""
测试 Agent 工具调用准确率。
20 条用例，分 easy / medium / hard 三个难度。
每条运行完整 Agent 流程（意图路由 + 工具调用），检查是否调用了正确的工具。
"""

import json
import os
import sys
import time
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

from sqlalchemy.orm import Session
from app.db.session import SessionLocal
from app.llm.qwen_client import QwenClient
from app.llm.agent_orchestrator import AgentOrchestrator

# ============================================================
# 测试用例：(query, expected_tools, description)
# expected_tools: 期望调用的工具列表（子集匹配，actual 可以多但必须包含这些）
# ============================================================
TEST_CASES = [
    # ==================== Easy（7 条）====================
    # 意图明确，单一工具，直接表述
    {
        "query": "帮我取消订单 ORD20260501003",
        "expected_tools": ["cancel_order"],
        "desc": "取消指定订单",
        "level": "easy",
    },
    {
        "query": "帮我查一下订单号 ORD20260501001 的物流信息",
        "expected_tools": ["track_shipment"],
        "desc": "查指定订单物流",
        "level": "easy",
    },
    {
        "query": "帮我看下 C0001 最近的订单",
        "expected_tools": ["get_customer_orders"],
        "desc": "查客户订单列表",
        "level": "easy",
    },
    {
        "query": "有没有蓝牙音箱",
        "expected_tools": ["search_products"],
        "desc": "商品搜索",
        "level": "easy",
    },
    {
        "query": "帮我看看 P0003 这个商品的详细信息",
        "expected_tools": ["get_product_details"],
        "desc": "查商品详情",
        "level": "easy",
    },
    {
        "query": "你们的退货政策是什么",
        "expected_tools": ["search_knowledge_base"],
        "desc": "政策问答-退货",
        "level": "easy",
    },
    {
        "query": "帮我看下 C0002 的售后工单",
        "expected_tools": ["get_customer_tickets"],
        "desc": "查客户工单",
        "level": "easy",
    },

    # ==================== Medium（7 条）====================
    # 意图明确，但表述更自然或需要多个工具
    {
        "query": "我上个月买的那个耳机到哪了",
        "expected_tools": ["get_customer_orders"],
        "desc": "自然语言查订单（无订单号）",
        "level": "medium",
    },
    {
        "query": "我的订单付款了但是显示待支付，帮我确认一下",
        "expected_tools": ["get_customer_orders", "confirm_payment"],
        "desc": "查订单 + 确认支付",
        "level": "medium",
    },
    {
        "query": "我想买一台笔记本电脑，有什么推荐的",
        "expected_tools": ["search_products"],
        "desc": "自然语言商品搜索",
        "level": "medium",
    },
    {
        "query": "退款一般几天到账",
        "expected_tools": ["search_knowledge_base"],
        "desc": "政策问答-退款时效",
        "level": "medium",
    },
    {
        "query": "我的手机维修好了吗，帮我催一下",
        "expected_tools": ["get_customer_tickets"],
        "desc": "查工单 + 催促（可能转人工）",
        "level": "medium",
    },
    {
        "query": "这个商品能改一下收货地址吗",
        "expected_tools": ["get_customer_orders"],
        "desc": "修改地址（需先查订单）",
        "level": "medium",
    },
    {
        "query": "转人工",
        "expected_tools": ["transfer_to_human"],
        "desc": "直接转人工",
        "level": "medium",
    },

    # ==================== Hard（6 条）====================
    # 复合任务、模糊意图、需要多步推理
    {
        "query": "帮我看下 C0001 最近的订单，如果有退款中的帮我查下退款政策",
        "expected_tools": ["get_customer_orders"],
        "desc": "复合任务：查订单 + 条件查政策",
        "level": "hard",
    },
    {
        "query": "我之前买的那个有问题，想退货",
        "expected_tools": ["get_customer_orders"],
        "desc": "模糊指代 + 退货意图",
        "level": "hard",
    },
    {
        "query": "帮我查一下 HF20260501ABC 的处理结果，顺便看看保修政策",
        "expected_tools": ["get_customer_tickets", "search_knowledge_base"],
        "desc": "双工具：查工单 + 查政策",
        "level": "hard",
    },
    {
        "query": "我要投诉，上次买的东西质量差，售后也没人管",
        "expected_tools": ["get_customer_tickets"],
        "desc": "投诉场景（可能转人工）",
        "level": "hard",
    },
    {
        "query": "帮我看看 P0005 这个商品，如果不错就帮我下一单",
        "expected_tools": ["get_product_details", "create_order"],
        "desc": "多步：查商品 + 创建订单",
        "level": "hard",
    },
    {
        "query": "我的那个订单怎么样了，上次说发货了但一直没收到",
        "expected_tools": ["get_customer_orders"],
        "desc": "模糊指代 + 物流查询",
        "level": "hard",
    },
]


def run_single_test(db: Session, client: QwenClient, case: dict) -> dict:
    """运行单条测试，返回结果。"""
    orchestrator = AgentOrchestrator(db=db, llm_client=client)

    # 模拟已登录用户 C0001，提供身份上下文
    from app.services import customer_service
    customer = customer_service.get_customer_by_code(db, "C0001")
    memory_context = None
    if customer:
        memory_context = {
            "customer_identity": {
                "customer_code": customer.customer_code,
                "full_name": customer.full_name,
            },
            "memory_summary": None,
            "short_term_memories": [],
            "user_profile": None,
            "recent_tool_outputs": None,
            "relevant_events": [],
        }

    start = time.time()
    result = orchestrator.run(user_query=case["query"], memory_context=memory_context)
    elapsed = round(time.time() - start, 2)

    actual_tools = [t["tool_name"] for t in result.get("tool_outputs", [])]
    expected = set(case["expected_tools"])
    actual = set(actual_tools)

    # 匹配规则：expected 是 actual 的子集即通过
    # 但要排除 transfer_to_human 干扰（Agent 可能因为没数据而转人工）
    filtered_actual = {t for t in actual if t != "transfer_to_human"}
    is_correct = expected.issubset(actual) or (
        expected.issubset(filtered_actual)
    )

    # 如果 actual 只有 transfer_to_human，也算 MISS（除非期望的就是它）
    if actual == {"transfer_to_human"} and "transfer_to_human" not in expected:
        is_correct = False

    return {
        "query": case["query"],
        "desc": case["desc"],
        "level": case["level"],
        "expected_tools": sorted(expected),
        "actual_tools": actual_tools,
        "intent": result.get("intent", "?"),
        "correct": is_correct,
        "elapsed": elapsed,
    }


def main():
    client = QwenClient()

    results = []

    print(f"开始测试工具调用准确率，共 {len(TEST_CASES)} 条用例...\n")
    print(f"{'#':<4} {'难度':<6} {'描述':<25} {'期望工具':<25} {'实际工具':<25} {'意图':<10} {'耗时':<6} {'结果'}")
    print("-" * 120)

    for i, case in enumerate(TEST_CASES, 1):
        db = SessionLocal()
        try:
            r = run_single_test(db, client, case)
        finally:
            db.close()

        mark = "OK" if r["correct"] else "MISS"
        expected_str = ",".join(r["expected_tools"])
        actual_str = ",".join(r["actual_tools"]) if r["actual_tools"] else "-"
        print(f"{i:<4} {r['level']:<6} {r['desc']:<23} {expected_str:<25} {actual_str:<25} {r['intent']:<10} {r['elapsed']:<6} {mark}")

        results.append(r)

    # ---- 汇总 ----
    total = len(results)
    correct = sum(1 for r in results if r["correct"])

    print("\n" + "=" * 120)
    print(f"总体准确率: {correct}/{total} = {correct/total*100:.1f}%")
    print(f"平均耗时:   {sum(r['elapsed'] for r in results)/total:.1f}s")
    print("=" * 120)

    for level in ["easy", "medium", "hard"]:
        level_results = [r for r in results if r["level"] == level]
        if not level_results:
            continue
        level_correct = sum(1 for r in level_results if r["correct"])
        level_total = len(level_results)
        print(f"\n{level.upper()} ({level_correct}/{level_total} = {level_correct/level_total*100:.1f}%):")
        for r in level_results:
            if not r["correct"]:
                print(f"  MISS: {r['desc']}")
                print(f"        期望: {r['expected_tools']}")
                print(f"        实际: {r['actual_tools']}")

    # 保存结果
    output_path = Path(__file__).resolve().parent.parent / "data" / "tool_test_results.json"
    output_path.parent.mkdir(exist_ok=True)
    output_path.write_text(
        json.dumps(results, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\n详细结果已保存到 {output_path}")


if __name__ == "__main__":
    main()
