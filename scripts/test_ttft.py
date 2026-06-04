"""
测试 WebSocket 首字延迟 (Time-To-First-Token, TTFT)。
通过 WebSocket 发送消息，记录各阶段事件的时间戳，统计各环节耗时。
"""

import asyncio
import json
import statistics
import time

import websockets

WS_URL = "ws://localhost:8000/api/agent/query/ws"

TEST_QUERIES = [
    "你好",
    "你们的退货政策是什么",
    "退款一般几天到账",
    "保修期是多久",
    "帮我看看有什么蓝牙耳机",
    "配送范围包括哪些地区",
    "你们支持哪些支付方式",
    "发票怎么开",
    "会员有什么权益",
    "怎么联系人工客服",
]


async def measure_ttft(query: str) -> dict:
    """发送一条消息，记录各阶段时间戳。"""
    async with websockets.connect(WS_URL) as ws:
        payload = {"query": query}
        t_send = time.perf_counter()
        await ws.send(json.dumps(payload))

        t_first_token = None
        t_first_event = None
        events_log = []
        async for raw in ws:
            event = json.loads(raw)
            now = time.perf_counter()
            elapsed = round((now - t_send) * 1000, 1)
            etype = event.get("type", "?")

            if t_first_event is None:
                t_first_event = now

            events_log.append({"type": etype, "elapsed_ms": elapsed})

            if etype == "answer_token" and t_first_token is None:
                t_first_token = now
                break
            if etype in ("complete", "error"):
                t_first_token = now
                break

        ttft = round((t_first_token - t_send) * 1000, 1) if t_first_token else None
        first_event_ms = round((t_first_event - t_send) * 1000, 1) if t_first_event else None

        return {
            "query": query,
            "ttft_ms": ttft,
            "first_event_ms": first_event_ms,
            "events": events_log,
        }


def format_events(events: list) -> str:
    """把事件列表压缩成一行摘要。"""
    parts = []
    for e in events:
        parts.append(f"{e['type']}@{e['elapsed_ms']}ms")
    return " -> ".join(parts)


async def main():
    print("WebSocket 首字延迟测试")
    print(f"目标: {WS_URL}")
    print(f"用例数: {len(TEST_QUERIES)}")
    print("=" * 100)

    results = []
    for i, query in enumerate(TEST_QUERIES, 1):
        try:
            r = await measure_ttft(query)
            results.append(r)
            print(f"\n[{i:>2}] {query}")
            print(f"    感知延迟: {r['first_event_ms']:>7.1f} ms  |  内容延迟: {r['ttft_ms']:>7.1f} ms  |  事件链: {format_events(r['events'])}")
        except Exception as e:
            print(f"\n[{i:>2}] {query}")
            print(f"    ERROR: {e}")

    # 汇总
    valid = [r for r in results if r["ttft_ms"] is not None]
    if not valid:
        print("\n没有有效数据")
        return

    first_events = [r["first_event_ms"] for r in valid if r["first_event_ms"] is not None]
    ttfts = [r["ttft_ms"] for r in valid]

    print("\n" + "=" * 100)
    print(f"有效样本: {len(valid)}/{len(TEST_QUERIES)}")
    if first_events:
        print(f"\n感知延迟（发送 → 第一个 status 事件）:")
        print(f"  平均: {statistics.mean(first_events):>7.1f} ms")
        print(f"  中位: {statistics.median(first_events):>7.1f} ms")
    print(f"\n内容延迟（发送 → 第一个 answer_token）:")
    print(f"  平均: {statistics.mean(ttfts):>7.1f} ms  ({statistics.mean(ttfts)/1000:.1f}s)")
    print(f"  中位: {statistics.median(ttfts):>7.1f} ms")
    print(f"  最小: {min(ttfts):>7.1f} ms")
    print(f"  最大: {max(ttfts):>7.1f} ms")
    if len(ttfts) > 1:
        print(f"  标准差: {statistics.stdev(ttfts):>7.1f} ms")
    print("=" * 100)

    # 保存详细结果
    output = []
    for r in valid:
        output.append({
            "query": r["query"],
            "ttft_ms": r["ttft_ms"],
            "events": r["events"],
        })
    from pathlib import Path
    out_path = Path(__file__).resolve().parent.parent / "data" / "ttft_results.json"
    out_path.parent.mkdir(exist_ok=True)
    out_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n详细结果已保存到 {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
