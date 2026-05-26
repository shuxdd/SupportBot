"""
Generate more test data.
Usage: python scripts/seed_more_data.py [--force]
  --force  delete existing data for these customers first
"""
import hashlib
import sys
from datetime import datetime

from sqlalchemy import select, text

from app.db.init_db import init_db
from app.db.session import SessionLocal
from app.db.models import Customer, Order, Ticket, MemoryPreference, MemoryEvent

d = lambda s: datetime.strptime(s, "%Y-%m-%d %H:%M:%S")


def hpw(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()


FORCE = "--force" in sys.argv

# ── Customers ────────────────────────────────────────────────
CUSTOMERS = [
    ("C0005", "陈静",   hpw("13500005555"), "13500005555", "chenjing@email.com",
     "杭州市西湖区文三路100号", "金卡", d("2025-03-10 09:00:00")),
    ("C0006", "刘洋",   hpw("15800006666"), "15800006666", "liuyang@email.com",
     "成都市武侯区天府大道999号", "普通", d("2025-07-22 11:30:00")),
    ("C0007", "周婷",   hpw("18600007777"), "18600007777", "zhouting@email.com",
     "武汉市洪山区珞喻路88号", "钻石", d("2024-09-05 15:00:00")),
    ("C0008", "孙浩然", hpw("15000008888"), "15000008888", "sunhaoran@email.com",
     "南京市鼓楼区中山北路66号", "银卡", d("2026-02-18 08:45:00")),
]

# ── Orders ───────────────────────────────────────────────────
# (customer_code, order_code, status, amount, product, qty, date, address, company, tracking, remark)
ORDERS = [
    ("C0001","ORD20260526009","delivered",129.00,"iPhone 16 Pro Max 透明保护壳",2,
     d("2026-05-15 10:00:00"),"北京市朝阳区建国路88号","中通快递","ZT1234567899",None),
    ("C0001","ORD20260526010","returned",399.00,"小米智能插座3",1,
     d("2026-05-08 20:15:00"),"北京市朝阳区建国路88号","圆通速递","YT9876543210",
     "产品无法连接WiFi，已退货退款"),
    ("C0002","ORD20260526011","delivered",259.00,"罗技MX Master 3S 鼠标",1,
     d("2026-05-12 14:00:00"),"上海市浦东新区张江路200号","顺丰速运","SF1234567893",None),
    ("C0002","ORD20260526012","paid",1699.00,"华为MatePad SE 11",1,
     d("2026-05-25 18:30:00"),"上海市浦东新区张江路200号",None,None,"请发顺丰"),
    ("C0003","ORD20260526013","shipped",2499.00,"索尼FE 50mm F1.4 GM 镜头",1,
     d("2026-05-23 09:00:00"),"深圳市南山区科技园南路12号","顺丰速运","SF1234567894","镜头包装请加厚"),
    ("C0003","ORD20260526014","pending",89.00,"相机清洁套装",1,
     d("2026-05-26 07:00:00"),"深圳市南山区科技园南路12号",None,None,None),
    ("C0005","ORD20260526015","delivered",4599.00,"戴尔XPS 13 笔记本",1,
     d("2026-05-05 10:30:00"),"杭州市西湖区文三路100号","顺丰速运","SF1234567895","家里没人放快递柜"),
    ("C0005","ORD20260526016","shipped",249.00,"JBL Go 4 蓝牙音箱",1,
     d("2026-05-24 16:00:00"),"杭州市西湖区文三路100号","中通快递","ZT2234567890",None),
    ("C0006","ORD20260526017","paid",6999.00,"联想拯救者Y9000P 游戏本",1,
     d("2026-05-25 22:10:00"),"成都市武侯区天府大道999号",None,None,"尽快发货，急用"),
    ("C0006","ORD20260526018","pending",149.00,"雷蛇毒蝰V3 鼠标",1,
     d("2026-05-26 06:30:00"),"成都市武侯区天府大道999号",None,None,None),
    ("C0007","ORD20260526019","delivered",12999.00,"LG 42C4 OLED 电视",1,
     d("2026-04-28 11:00:00"),"武汉市洪山区珞喻路88号","京东物流","JD1234567890",None),
    ("C0007","ORD20260526020","delivered",1899.00,"索尼WH-1000XM5 降噪耳机",1,
     d("2026-05-06 15:30:00"),"武汉市洪山区珞喻路88号","顺丰速运","SF1234567896",None),
    ("C0007","ORD20260526021","shipped",3299.00,"富士instax mini Evo 相机",2,
     d("2026-05-22 13:00:00"),"武汉市洪山区珞喻路88号","顺丰速运","SF1234567897","送人的，请帮忙包装精美一点"),
    ("C0008","ORD20260526022","paid",799.00,"小米智能门锁2",1,
     d("2026-05-24 20:00:00"),"南京市鼓楼区中山北路66号",None,None,"预约周六安装"),
    ("C0008","ORD20260526023","pending",59.00,"公牛8位插线板",2,
     d("2026-05-26 07:15:00"),"南京市鼓楼区中山北路66号",None,None,None),
]

# ── Tickets ─────────────────────────────────────────────────
# (customer_code, ticket_code, issue_type, priority, status, subject, description, agent, resolution)
TICKETS = [
    ("C0005","TK20260526007","after_sale","medium","open",
     "笔记本键盘有几个键不灵敏",
     "戴尔XPS 13买回来一周，发现空格键和回车键偶尔按下去没反应，需要处理。订单编号：ORD20260526015",
     None,None),
    ("C0006","TK20260526008","inquiry","low","open",
     "游戏本屏幕是否有坏点保险",
     "我刚买了拯救者Y9000P，想问一下屏幕坏点是否在保修范围内？如果有一个坏点能换吗？",
     None,None),
    ("C0007","TK20260526009","complaint","urgent","in_progress",
     "OLED电视屏幕有划痕",
     "LG电视收到开箱发现屏幕右上角有一道细划痕，影响观看。已拍照留存，要求换货。订单编号：ORD20260526019",
     "客服小陈",None),
    ("C0007","TK20260526010","refund","high","open",
     "富士相机多扣了运费",
     "买了两个富士相机，订单金额3299，但实际扣款3398，多扣了99元运费。我是钻石会员应该免运费的，请退回多扣的款项。订单编号：ORD20260526021",
     None,None),
    ("C0008","TK20260526011","inquiry","low","resolved",
     "智能门锁安装费用咨询",
     "小米智能门锁2的安装是免费的还是需要额外收费？如果是不包安装的我需要预约师傅。",
     "客服小赵","已告知：小米智能门锁2包含免费上门安装服务，下单后可在线预约安装时间。"),
]

# ── Memory preferences ─────────────────────────────────────
PREFERENCES = [
    ("C0005","静静","简洁专业","medium","zh-CN","电脑,数码,办公设备","工作日上午联系最佳"),
    ("C0007","周女士","热情详细","long","zh-CN","影音,家电,摄影","对价格敏感，下单前常咨询优惠"),
    ("C0008","孙先生","专业严谨","short","zh-CN","智能家居,安防","偏好文字沟通，不喜欢电话"),
]

# ── Memory events ──────────────────────────────────────────
# (customer_code, event_type, event_time, title, summary, source_type, source_id)
EVENTS = [
    ("C0005","order_delivered",d("2026-05-08 14:00:00"),
     "戴尔XPS 13已签收",
     "客户C0005陈静购买的戴尔XPS 13笔记本已于5月8日签收，配送至杭州地址。","order","ORD20260526015"),
    ("C0005","after_sale_opened",d("2026-05-12 09:30:00"),
     "笔记本键盘问题反馈",
     "客户反馈戴尔XPS 13键盘空格键和回车键不灵敏，已创建售后工单TK20260526007。","ticket","TK20260526007"),
    ("C0007","complaint",d("2026-04-30 10:00:00"),
     "LG电视划痕投诉",
     "客户C0007周婷收到的LG OLED电视屏幕有划痕，已升级为紧急投诉工单TK20260526009，要求换货。","ticket","TK20260526009"),
    ("C0007","vip_upgrade",d("2025-09-05 00:00:00"),
     "升级为钻石会员",
     "C0007周婷2024年年消费超过5万元，自动升级为钻石会员，享全场95折和免运费。","system",None),
    ("C0008","inquiry_resolved",d("2026-05-25 11:00:00"),
     "智能门锁安装咨询已解决",
     "客户C0008孙浩然咨询小米智能门锁2安装费用，已告知包含免费安装，工单TK20260526011已关闭。","ticket","TK20260526011"),
    ("C0001","order_delivered",d("2026-05-20 11:30:00"),
     "iPhone 16 Pro Max已签收",
     "C0001张伟的iPhone 16 Pro Max已于5月20日签收，放置于快递柜。","order","ORD20260526001"),
    ("C0003","order_delivered",d("2026-05-18 14:00:00"),
     "索尼A7M5相机已签收",
     "C0003王强的索尼A7M5全画幅微单相机已签收。客户反馈缺少配件，已创建投诉工单。","order","ORD20260526005"),
]


def _get_customer(db, code):
    return db.scalar(select(Customer).where(Customer.customer_code == code))


def seed():
    init_db()
    db = SessionLocal()

    if FORCE:
        print("--force: clearing data for C0005-C0008 ...")
        for code in ("C0005","C0006","C0007","C0008"):
            c = _get_customer(db, code)
            if c:
                db.execute(text("DELETE FROM conversation_memories WHERE customer_id = :id"), {"id": c.id})
                db.execute(text("DELETE FROM memory_events WHERE customer_id = :id"), {"id": c.id})
                db.execute(text("DELETE FROM user_profiles WHERE customer_id = :id"), {"id": c.id})
                db.execute(text("DELETE FROM memory_preferences WHERE customer_id = :id"), {"id": c.id})
                db.execute(text("DELETE FROM tickets WHERE customer_id = :id"), {"id": c.id})
                db.execute(text("DELETE FROM orders WHERE customer_id = :id"), {"id": c.id})
                db.execute(text("DELETE FROM customers WHERE id = :id"), {"id": c.id})
        db.commit()

    # Customers
    n = 0
    for row in CUSTOMERS:
        if _get_customer(db, row[0]):
            continue
        db.add(Customer(customer_code=row[0], full_name=row[1], password_hash=row[2],
                         phone=row[3], email=row[4], address=row[5], vip_level=row[6],
                         registered_at=row[7]))
        n += 1
    db.commit()
    print(f"Customers: {n}")

    # Orders
    n = 0
    for row in ORDERS:
        if db.scalar(select(Order).where(Order.order_code == row[1])):
            continue
        c = _get_customer(db, row[0])
        if not c: continue
        db.add(Order(customer_id=c.id, order_code=row[1], order_status=row[2],
                      total_amount=row[3], product_name=row[4], quantity=row[5],
                      order_date=row[6], shipping_address=row[7],
                      shipping_company=row[8], tracking_number=row[9], remark=row[10]))
        n += 1
    db.commit()
    print(f"Orders: {n}")

    # Tickets
    n = 0
    for row in TICKETS:
        if db.scalar(select(Ticket).where(Ticket.ticket_code == row[1])):
            continue
        c = _get_customer(db, row[0])
        if not c: continue
        db.add(Ticket(customer_id=c.id, ticket_code=row[1], issue_type=row[2],
                       priority=row[3], status=row[4], subject=row[5],
                       description=row[6], assigned_agent=row[7], resolution=row[8]))
        n += 1
    db.commit()
    print(f"Tickets: {n}")

    # Memory preferences
    n = 0
    for row in PREFERENCES:
        c = _get_customer(db, row[0])
        if not c: continue
        if db.scalar(select(MemoryPreference).where(MemoryPreference.customer_id == c.id)):
            continue
        db.add(MemoryPreference(customer_id=c.id, preferred_name=row[1],
                                 response_style=row[2], response_length=row[3],
                                 preferred_language=row[4], focus_topics=row[5],
                                 additional_preferences=row[6]))
        n += 1
    db.commit()
    print(f"Preferences: {n}")

    # Memory events
    n = 0
    for row in EVENTS:
        c = _get_customer(db, row[0])
        if not c: continue
        db.add(MemoryEvent(customer_id=c.id, event_type=row[1], event_time=row[2],
                            title=row[3], summary=row[4], source_type=row[5],
                            source_id=row[6]))
        n += 1
    db.commit()
    print(f"Events: {n}")

    db.close()
    print("Done.")


if __name__ == "__main__":
    seed()
