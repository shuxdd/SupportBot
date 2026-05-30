-- 客服助手演示数据
-- 使用方式: psql -U agent -d customer_service -f scripts/seed_demo_data.sql

INSERT INTO customers (
  customer_code, full_name, password_hash, phone, email, address, vip_level, registered_at
) VALUES
  ('C0001', '张伟', '6bad6750c16a35e4a66a300d3138c07522a07dff48b0defeb75f0b90571bc931', '13800001111', 'zhangwei@email.com', '北京市朝阳区建国路88号', '金卡', '2025-06-15 10:30:00'),
  ('C0002', '李娜', 'db8cc4c4d65ff2b6ba865ab9119cd50fdfc81f9a3bcd4dbdd44b20d674745f0f', '13900002222', 'lina@email.com', '上海市浦东新区张江路200号', '普通', '2025-08-20 14:15:00'),
  ('C0003', '王强', '0bcd36103176155590d0eb2718ed1de118edb84885aad2392914cc1ba3446760', '13700003333', 'wangqiang@email.com', '深圳市南山区科技园南路12号', '钻石', '2024-11-01 09:00:00'),
  ('C0004', '赵敏', '981fd9ab335bdcd4c425149015887c1369759c7295ab62b06efc66dcd3ee0deb', '13600004444', 'zhaomin@email.com', '广州市天河区体育西路58号', '银卡', '2026-01-10 16:45:00')
ON CONFLICT (customer_code) DO NOTHING;

INSERT INTO orders (
  customer_id, order_code, order_status, total_amount, product_name, quantity,
  order_date, shipping_address, shipping_company, tracking_number, remark
) VALUES
  (
    (SELECT id FROM customers WHERE customer_code = 'C0001'),
    'ORD20260526001', 'delivered', 9999.00, 'iPhone 16 Pro Max 256GB', 1,
    '2026-05-20 09:15:00', '北京市朝阳区建国路88号', '顺丰速运', 'SF1234567890',
    '请放在快递柜'
  ),
  (
    (SELECT id FROM customers WHERE customer_code = 'C0001'),
    'ORD20260526002', 'shipped', 1999.00, 'AirPods Pro 3', 1,
    '2026-05-24 14:30:00', '北京市朝阳区建国路88号', '顺丰速运', 'SF1234567891',
    NULL
  ),
  (
    (SELECT id FROM customers WHERE customer_code = 'C0002'),
    'ORD20260526003', 'paid', 5999.00, '联想小新Pro 16 笔记本', 1,
    '2026-05-25 10:00:00', '上海市浦东新区张江路200号', NULL, NULL,
    '请尽快发货'
  ),
  (
    (SELECT id FROM customers WHERE customer_code = 'C0002'),
    'ORD20260526004', 'pending', 899.00, '罗技G Pro X 游戏耳机', 1,
    '2026-05-26 08:20:00', '上海市浦东新区张江路200号', NULL, NULL,
    NULL
  ),
  (
    (SELECT id FROM customers WHERE customer_code = 'C0003'),
    'ORD20260526005', 'delivered', 25999.00, '索尼A7M5 全画幅微单相机', 1,
    '2026-05-18 11:00:00', '深圳市南山区科技园南路12号', '京东物流', 'JD9876543210',
    '送货前电话联系'
  ),
  (
    (SELECT id FROM customers WHERE customer_code = 'C0003'),
    'ORD20260526006', 'refunding', 599.00, 'SanDisk 1TB 极速存储卡', 1,
    '2026-05-22 16:40:00', '深圳市南山区科技园南路12号', NULL, NULL,
    '商品无法识别，要求退款'
  ),
  (
    (SELECT id FROM customers WHERE customer_code = 'C0004'),
    'ORD20260526007', 'cancelled', 3299.00, '戴尔U2724D 27寸显示器', 1,
    '2026-05-19 13:10:00', '广州市天河区体育西路58号', NULL, NULL,
    '已取消，下错单了'
  ),
  (
    (SELECT id FROM customers WHERE customer_code = 'C0003'),
    'ORD20260526008', 'delivered', 19999.00, 'Apple MacBook Pro 16寸 M4 Max', 1,
    '2026-05-10 09:30:00', '深圳市南山区科技园南路12号', '顺丰速运', 'SF1234567892',
    NULL
  )
ON CONFLICT (order_code) DO NOTHING;

INSERT INTO tickets (
  customer_id, ticket_code, issue_type, priority, status, subject, description, assigned_agent, resolution
) VALUES
  (
    (SELECT id FROM customers WHERE customer_code = 'C0001'),
    'TK20260526001', 'inquiry', 'low', 'resolved',
    '询问iPhone保修政策',
    '我购买的iPhone 16 Pro Max保修期多久？包括哪些范围？',
    '客服小陈', '已告知：整机一年，主要部件两年，电池一年内免费更换'
  ),
  (
    (SELECT id FROM customers WHERE customer_code = 'C0002'),
    'TK20260526002', 'after_sale', 'medium', 'open',
    '笔记本充电器有异响',
    '联想小新Pro 16的充电器插上后会有滋滋声，是否正常？',
    NULL, NULL
  ),
  (
    (SELECT id FROM customers WHERE customer_code = 'C0003'),
    'TK20260526003', 'refund', 'high', 'in_progress',
    '存储卡无法识别要求退款',
    'SanDisk 1TB存储卡插入相机和电脑都无法识别，要求退款处理。订单编号：ORD20260526006',
    '客服小李', NULL
  ),
  (
    (SELECT id FROM customers WHERE customer_code = 'C0003'),
    'TK20260526004', 'complaint', 'urgent', 'open',
    '相机发货缺少配件',
    '索尼A7M5相机收到的包装内没有充电器和肩带，怀疑发货遗漏。订单编号：ORD20260526005',
    NULL, NULL
  ),
  (
    (SELECT id FROM customers WHERE customer_code = 'C0004'),
    'TK20260526005', 'return', 'medium', 'closed',
    '显示器色彩不准要求退货',
    '戴尔U2724D显示器到手后发现色彩偏黄，已申请退货。订单编号：ORD20260526007',
    '客服小张', '已同意退货退款，请通过顺丰到付寄回，退款将在签收后3个工作日内到账'
  ),
  (
    (SELECT id FROM customers WHERE customer_code = 'C0001'),
    'TK20260526006', 'inquiry', 'low', 'open',
    '询问会员权益升级方式',
    '我现在是金卡会员，请问怎么升级到钻石会员？需要什么条件？',
    NULL, NULL
  )
ON CONFLICT (ticket_code) DO NOTHING;

INSERT INTO policy_documents (title, content, category, tags) VALUES
('退货退款政策',
 '【退货退款政策】\n1. 商品签收后 7 天内支持无理由退货（不影响二次销售）。\n2. 质量问题可在签收后 15 天内申请免费退换货。\n3. 已发货未签收的订单申请退款，需承担退件运费。\n4. 虚拟商品、定制商品不支持无理由退货。\n5. 退款将在商家确认后 1-3 个工作日内原路返回。\n6. 如遇促销活动商品，退货政策以活动页面说明为准。',
 'refund', '退货,退款,7天,无理由'),
('退货运费说明',
 '【退货运费承担规则】\n1. 质量问题退换货：运费由商家承担。\n2. 非质量问题（无理由退货）：运费由客户承担。\n3. 商家发错商品/漏发：运费由商家承担，并补发正确商品。\n4. 拒收退回：非质量问题拒收的，客户需承担退件运费。',
 'refund', '运费,退货,退款,承担'),
('标准配送政策',
 '【配送时效与费用】\n1. 标准配送：满 99 元包邮，不满收 10 元运费。\n2. 预计时效：一线城市 2-3 天，二三线城市 3-5 天。\n3. 偏远地区（新疆/西藏/青海等）加收 15 元偏远附加费，时效 5-7 天。\n4. 发货时间：工作日 16:00 前下单当日发货，之后次日发货。\n5. 节假日配送时效可能延长，以实际物流信息为准。',
 'shipping', '配送,物流,运费,时效,包邮'),
('加急配送政策',
 '【加急配送说明】\n1. 加急配送费用：15 元/单。\n2. 适用区域：仅限一线城市及主要二线城市。\n3. 时效承诺：下单后 24 小时内送达。\n4. 超时赔付：如未在承诺时间内送达，退还加急运费。',
 'shipping', '加急,配送,运费,时效'),
('整机保修政策',
 '【主要产品保修说明】\n1. 手机/平板：整机 1 年，电池 1 年，充电器 6 个月。\n2. 笔记本/台式机：整机 2 年，电池 1 年，适配器 1 年。\n3. 耳机/音箱：保修 1 年。\n4. 相机/镜头：机身 2 年，镜头 2 年。\n5. 非保修范围：外观磨损、人为损坏、未经授权的维修。\n6. 保修期内维修：通过在线客服提交工单，寄回检测后免费维修。',
 'warranty', '保修,维修,整机,部件'),
('电池保修政策',
 '【电池保修说明】\n1. 手机/平板电池：保修 1 年，正常使用损耗不在保修范围。\n2. 笔记本电池：保修 1 年，电池容量低于 80% 可免费更换。\n3. 其他设备电池：以产品保修说明为准。\n4. 电池更换方式：联系客服预约到店或寄送更换。',
 'warranty', '电池,保修,更换'),
('会员权益说明',
 '【会员等级与权益】\n1. 普通会员：基础售后保障，积分累计。\n2. 银卡会员（年消费 5000+）：生日礼券、专属客服、延长保修 3 个月。\n3. 金卡会员（年消费 20000+）：免运费、优先发货、生日礼券、专属客服、延长保修 6 个月。\n4. 钻石会员（年消费 50000+）：全场 95 折、免运费、优先发货、专属 VIP 客服、延长保修 12 个月。\n5. 升级条件：按自然年累计消费金额自动升级，每年 1 月 1 日重新评定。',
 'faq', '会员,等级,权益,金卡,钻石'),
('常见问题-账号',
 '【账号相关 FAQ】\nQ: 如何注册账号？\nA: 使用手机号验证码注册，或通过微信/支付宝快捷登录。\nQ: 忘记密码怎么办？\nA: 在登录页点击"忘记密码"，按提示通过手机号重置。\nQ: 如何修改个人信息？\nA: 登录后在"个人中心"中修改姓名、手机号、收货地址等。\nQ: 账号被锁定怎么办？\nA: 连续 5 次密码错误将锁定 30 分钟，或联系客服人工解锁。',
 'faq', '账号,登录,密码,注册'),
('常见问题-支付',
 '【支付相关 FAQ】\nQ: 支持哪些支付方式？\nA: 微信支付、支付宝、银联云闪付、信用卡分期（部分商品支持）。\nQ: 如何开具发票？\nA: 订单完成后在订单详情页申请电子发票，或联系客服。\nQ: 退款多久到账？\nA: 退款审核通过后 1-3 个工作日原路返回。\nQ: 可以使用优惠券吗？\nA: 下单时在优惠券栏选择可用优惠券，每单限用一张。',
 'faq', '支付,退款,发票,优惠券')
ON CONFLICT DO NOTHING;
