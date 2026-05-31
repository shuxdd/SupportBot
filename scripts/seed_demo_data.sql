-- 客服助手演示数据
-- 使用方式: psql -U agent -d customer_service -f scripts/seed_demo_data.sql

-- 统一更新所有客户密码为 123456
UPDATE customers SET password_hash = '8d969eef6ecad3c29a3a629280e686cf0c3f5d5a86aff3ca12020c923adc6c92';

INSERT INTO customers (
  customer_code, full_name, password_hash, phone, email, address, vip_level, registered_at
) VALUES
  ('C0001', '张伟', '8d969eef6ecad3c29a3a629280e686cf0c3f5d5a86aff3ca12020c923adc6c92', '13800001111', 'zhangwei@email.com', '北京市朝阳区建国路88号', '金卡', '2025-06-15 10:30:00'),
  ('C0002', '李娜', '8d969eef6ecad3c29a3a629280e686cf0c3f5d5a86aff3ca12020c923adc6c92', '13900002222', 'lina@email.com', '上海市浦东新区张江路200号', '普通', '2025-08-20 14:15:00'),
  ('C0003', '王强', '8d969eef6ecad3c29a3a629280e686cf0c3f5d5a86aff3ca12020c923adc6c92', '13700003333', 'wangqiang@email.com', '深圳市南山区科技园南路12号', '钻石', '2024-11-01 09:00:00'),
  ('C0004', '赵敏', '8d969eef6ecad3c29a3a629280e686cf0c3f5d5a86aff3ca12020c923adc6c92', '13600004444', 'zhaomin@email.com', '广州市天河区体育西路58号', '银卡', '2026-01-10 16:45:00')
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

INSERT INTO customers (
  customer_code, full_name, password_hash, phone, email, address, vip_level, registered_at
) VALUES
  ('C0005', '陈静', '8d969eef6ecad3c29a3a629280e686cf0c3f5d5a86aff3ca12020c923adc6c92', '13500005555', 'chenjing@email.com', '杭州市西湖区文三路100号', '金卡', '2025-03-10 09:00:00'),
  ('C0006', '刘洋', '8d969eef6ecad3c29a3a629280e686cf0c3f5d5a86aff3ca12020c923adc6c92', '15800006666', 'liuyang@email.com', '成都市武侯区天府大道999号', '普通', '2025-07-22 11:30:00'),
  ('C0007', '周婷', '8d969eef6ecad3c29a3a629280e686cf0c3f5d5a86aff3ca12020c923adc6c92', '18600007777', 'zhouting@email.com', '武汉市洪山区珞喻路88号', '钻石', '2024-09-05 15:00:00'),
  ('C0008', '孙浩然', '8d969eef6ecad3c29a3a629280e686cf0c3f5d5a86aff3ca12020c923adc6c92', '15000008888', 'sunhaoran@email.com', '南京市鼓楼区中山北路66号', '银卡', '2026-02-18 08:45:00'),
  ('C0009', '吴磊', '8d969eef6ecad3c29a3a629280e686cf0c3f5d5a86aff3ca12020c923adc6c92', '13300009999', 'wulei@email.com', '西安市雁塔区科技路88号', '金卡', '2025-05-15 10:00:00'),
  ('C0010', '郑雪', '8d969eef6ecad3c29a3a629280e686cf0c3f5d5a86aff3ca12020c923adc6c92', '18800001010', 'zhengxue@email.com', '重庆市渝中区解放碑步行街88号', '钻石', '2024-12-01 14:00:00')
ON CONFLICT (customer_code) DO NOTHING;

INSERT INTO orders (
  customer_id, order_code, order_status, total_amount, product_name, quantity,
  order_date, shipping_address, shipping_company, tracking_number, remark
) VALUES
  ((SELECT id FROM customers WHERE customer_code = 'C0001'), 'ORD20260526009', 'delivered', 129.00, 'iPhone 16 Pro Max 透明保护壳', 2, '2026-05-15 10:00:00', '北京市朝阳区建国路88号', '中通快递', 'ZT1234567899', NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0001'), 'ORD20260526010', 'returned', 399.00, '小米智能插座3', 1, '2026-05-08 20:15:00', '北京市朝阳区建国路88号', '圆通速递', 'YT9876543210', '产品无法连接WiFi，已退货退款'),
  ((SELECT id FROM customers WHERE customer_code = 'C0001'), 'ORD20260526024', 'delivered', 299.00, 'Anker 65W 氮化镓充电器', 1, '2026-05-02 11:00:00', '北京市朝阳区建国路88号', '顺丰速运', 'SF2234567891', NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0001'), 'ORD20260526025', 'delivered', 1599.00, 'AirPods Pro 2', 1, '2026-04-28 16:30:00', '北京市朝阳区建国路88号', '京东物流', 'JD2234567892', NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0001'), 'ORD20260526026', 'shipped', 899.00, 'Apple Watch S10 45mm', 1, '2026-05-25 09:15:00', '北京市朝阳区建国路88号', '顺丰速运', 'SF2234567893', '生日礼物请包装精美'),
  ((SELECT id FROM customers WHERE customer_code = 'C0001'), 'ORD20260526041', 'delivered', 699.00, 'Bose SoundLink Flex 音箱', 1, '2026-04-25 14:00:00', '北京市朝阳区建国路88号', '中通快递', 'ZT2234567904', NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0001'), 'ORD20260526042', 'returned', 159.00, 'iPhone 15 Pro 磁吸手机壳', 1, '2026-05-18 20:00:00', '北京市朝阳区建国路88号', '圆通速递', 'YT2234567905', '颜色不喜欢，已退货'),
  ((SELECT id FROM customers WHERE customer_code = 'C0001'), 'ORD20260526050', 'delivered', 2299.00, 'iPad Pro 11 M4', 1, '2026-05-08 14:00:00', '北京市朝阳区建国路88号', '顺丰速运', 'SF2234567911', '包装很专业'),
  ((SELECT id FROM customers WHERE customer_code = 'C0002'), 'ORD20260526011', 'delivered', 259.00, '罗技MX Master 3S 鼠标', 1, '2026-05-12 14:00:00', '上海市浦东新区张江路200号', '顺丰速运', 'SF1234567893', NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0002'), 'ORD20260526012', 'paid', 1699.00, '华为MatePad SE 11', 1, '2026-05-25 18:30:00', '上海市浦东新区张江路200号', NULL, NULL, '请发顺丰'),
  ((SELECT id FROM customers WHERE customer_code = 'C0002'), 'ORD20260526027', 'delivered', 499.00, 'ikbc机械键盘cherry轴', 1, '2026-05-10 14:00:00', '上海市浦东新区张江路200号', '顺丰速运', 'SF2234567894', NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0002'), 'ORD20260526028', 'paid', 2299.00, 'iPad Air 13 M3', 1, '2026-05-26 10:30:00', '上海市浦东新区张江路200号', NULL, NULL, '加急配送'),
  ((SELECT id FROM customers WHERE customer_code = 'C0002'), 'ORD20260526043', 'delivered', 1899.00, '华为FreeBuds Pro 3', 1, '2026-05-20 15:30:00', '上海市浦东新区张江路200号', '顺丰速运', 'SF2234567906', NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0002'), 'ORD20260526051', 'pending', 399.00, '罗技MX Keys Mini 键盘', 1, '2026-05-26 06:00:00', '上海市浦东新区张江路200号', NULL, NULL, NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0003'), 'ORD20260526013', 'shipped', 2499.00, '索尼FE 50mm F1.4 GM 镜头', 1, '2026-05-23 09:00:00', '深圳市南山区科技园南路12号', '顺丰速运', 'SF1234567894', '镜头包装请加厚'),
  ((SELECT id FROM customers WHERE customer_code = 'C0003'), 'ORD20260526014', 'pending', 89.00, '相机清洁套装', 1, '2026-05-26 07:00:00', '深圳市南山区科技园南路12号', NULL, NULL, NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0003'), 'ORD20260526029', 'delivered', 1299.00, 'GoPro Hero 13 Black', 1, '2026-05-14 11:30:00', '深圳市南山区科技园南路12号', '京东物流', 'JD2234567895', NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0003'), 'ORD20260526030', 'returned', 699.00, '大疆Osmo Mobile 6', 1, '2026-05-20 18:00:00', '深圳市南山区科技园南路12号', '顺丰速运', 'SF2234567896', '稳定器夹不住手机，已退货'),
  ((SELECT id FROM customers WHERE customer_code = 'C0003'), 'ORD20260526044', 'pending', 399.00, '索尼PS5 手柄', 1, '2026-05-26 07:30:00', '深圳市南山区科技园南路12号', NULL, NULL, '请尽快发货'),
  ((SELECT id FROM customers WHERE customer_code = 'C0004'), 'ORD20260526031', 'delivered', 899.00, '漫步者S2000MKIII 音箱', 1, '2026-05-18 15:00:00', '广州市天河区体育西路58号', '中通快递', 'ZT2234567897', NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0004'), 'ORD20260526032', 'paid', 129.00, '小米移动电源3 20000mAh', 2, '2026-05-25 20:00:00', '广州市天河区体育西路58号', NULL, NULL, NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0004'), 'ORD20260526045', 'delivered', 2499.00, '索尼WH-1000XM4 降噪耳机', 1, '2026-05-22 11:00:00', '广州市天河区体育西路58号', '京东物流', 'JD2234567907', NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0005'), 'ORD20260526015', 'delivered', 4599.00, '戴尔XPS 13 笔记本', 1, '2026-05-05 10:30:00', '杭州市西湖区文三路100号', '顺丰速运', 'SF1234567895', '家里没人放快递柜'),
  ((SELECT id FROM customers WHERE customer_code = 'C0005'), 'ORD20260526016', 'shipped', 249.00, 'JBL Go 4 蓝牙音箱', 1, '2026-05-24 16:00:00', '杭州市西湖区文三路100号', '中通快递', 'ZT2234567890', NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0005'), 'ORD20260526033', 'delivered', 2999.00, 'iPhone 15 Plus 256GB', 1, '2026-05-12 10:00:00', '杭州市西湖区文三路100号', '顺丰速运', 'SF2234567898', NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0005'), 'ORD20260526034', 'shipped', 699.00, '罗技C922 Pro 摄像头', 1, '2026-05-24 14:30:00', '杭州市西湖区文三路100号', '中通快递', 'ZT2234567899', '用于视频会议'),
  ((SELECT id FROM customers WHERE customer_code = 'C0005'), 'ORD20260526046', 'shipped', 1299.00, '小米电视ES65 65寸', 1, '2026-05-23 09:00:00', '杭州市西湖区文三路100号', '顺丰速运', 'SF2234567908', '电视清晰度很好'),
  ((SELECT id FROM customers WHERE customer_code = 'C0006'), 'ORD20260526017', 'paid', 6999.00, '联想拯救者Y9000P 游戏本', 1, '2026-05-25 22:10:00', '成都市武侯区天府大道999号', NULL, NULL, '尽快发货，急用'),
  ((SELECT id FROM customers WHERE customer_code = 'C0006'), 'ORD20260526018', 'pending', 149.00, '雷蛇毒蝰V3 鼠标', 1, '2026-05-26 06:30:00', '成都市武侯区天府大道999号', NULL, NULL, NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0006'), 'ORD20260526035', 'delivered', 1299.00, '小米14 Ultra 手机壳', 1, '2026-05-08 09:00:00', '成都市武侯区天府大道999号', '顺丰速运', 'SF2234567900', NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0006'), 'ORD20260526036', 'pending', 399.00, '倍思100W 桌面充电器', 1, '2026-05-26 08:00:00', '成都市武侯区天府大道999号', NULL, NULL, NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0006'), 'ORD20260526047', 'paid', 5999.00, '苹果MacBook Air M3 15寸', 1, '2026-05-26 11:00:00', '成都市武侯区天府大道999号', NULL, NULL, '工作需要，请尽快发货'),
  ((SELECT id FROM customers WHERE customer_code = 'C0007'), 'ORD20260526019', 'delivered', 12999.00, 'LG 42C4 OLED 电视', 1, '2026-04-28 11:00:00', '武汉市洪山区珞喻路88号', '京东物流', 'JD1234567890', NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0007'), 'ORD20260526020', 'delivered', 1899.00, '索尼WH-1000XM5 降噪耳机', 1, '2026-05-06 15:30:00', '武汉市洪山区珞喻路88号', '顺丰速运', 'SF1234567896', NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0007'), 'ORD20260526021', 'shipped', 3299.00, '富士instax mini Evo 相机', 2, '2026-05-22 13:00:00', '武汉市洪山区珞喻路88号', '顺丰速运', 'SF1234567897', '送人的，请帮忙包装精美一点'),
  ((SELECT id FROM customers WHERE customer_code = 'C0007'), 'ORD20260526037', 'delivered', 4999.00, '极米H6 4K投影仪', 1, '2026-05-15 13:00:00', '武汉市洪山区珞喻路88号', '京东物流', 'JD2234567901', '投影效果很好'),
  ((SELECT id FROM customers WHERE customer_code = 'C0007'), 'ORD20260526038', 'shipped', 129.00, '坚果投影仪支架', 1, '2026-05-25 16:00:00', '武汉市洪山区珞喻路88号', '顺丰速运', 'SF2234567902', NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0007'), 'ORD20260526048', 'delivered', 899.00, '小米净水器H800G', 1, '2026-05-05 16:00:00', '武汉市洪山区珞喻路88号', '顺丰速运', 'SF2234567909', NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0008'), 'ORD20260526022', 'paid', 799.00, '小米智能门锁2', 1, '2026-05-24 20:00:00', '南京市鼓楼区中山北路66号', NULL, NULL, '预约周六安装'),
  ((SELECT id FROM customers WHERE customer_code = 'C0008'), 'ORD20260526023', 'pending', 59.00, '公牛8位插线板', 2, '2026-05-26 07:15:00', '南京市鼓楼区中山北路66号', NULL, NULL, NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0008'), 'ORD20260526039', 'delivered', 299.00, '米家空气净化器4 Lite', 1, '2026-05-10 11:00:00', '南京市鼓楼区中山北路66号', '顺丰速运', 'SF2234567903', NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0008'), 'ORD20260526040', 'paid', 899.00, '石头扫拖机器人G20S', 1, '2026-05-26 09:30:00', '南京市鼓楼区中山北路66号', NULL, NULL, '期待已久终于下单'),
  ((SELECT id FROM customers WHERE customer_code = 'C0008'), 'ORD20260526049', 'shipped', 599.00, '米家空气炸锅5L', 1, '2026-05-24 10:00:00', '南京市鼓楼区中山北路66号', '中通快递', 'ZT2234567910', NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0009'), 'ORD20260526052', 'delivered', 6999.00, '联想ThinkPad X1 Carbon Gen11', 1, '2026-05-10 11:00:00', '西安市雁塔区科技路88号', '顺丰速运', 'SF3234567891', NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0009'), 'ORD20260526053', 'delivered', 299.00, 'ThinkPad无线鼠标', 1, '2026-05-12 14:30:00', '西安市雁塔区科技路88号', '顺丰速运', 'SF3234567892', NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0009'), 'ORD20260526054', 'shipped', 1299.00, '戴尔U2723QE 27寸4K显示器', 1, '2026-05-23 09:00:00', '西安市雁塔区科技路88号', '中通快递', 'ZT3234567893', '双屏办公用'),
  ((SELECT id FROM customers WHERE customer_code = 'C0009'), 'ORD20260526055', 'paid', 599.00, '罗技MX Keys S 键盘', 1, '2026-05-26 10:00:00', '西安市雁塔区科技路88号', NULL, NULL, '公司采购'),
  ((SELECT id FROM customers WHERE customer_code = 'C0010'), 'ORD20260526056', 'delivered', 15999.00, '苹果MacBook Pro 14寸 M4 Pro', 1, '2026-05-05 15:00:00', '重庆市渝中区解放碑步行街88号', '顺丰速运', 'SF3234567894', NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0010'), 'ORD20260526057', 'delivered', 999.00, 'Apple AirPods Max 银色', 1, '2026-05-08 11:30:00', '重庆市渝中区解放碑步行街88号', '顺丰速运', 'SF3234567895', NULL),
  ((SELECT id FROM customers WHERE customer_code = 'C0010'), 'ORD20260526058', 'shipped', 2999.00, 'iPhone 15 Pro Max 512GB', 1, '2026-05-24 16:00:00', '重庆市渝中区解放碑步行街88号', '京东物流', 'JD3234567896', '金色很好看'),
  ((SELECT id FROM customers WHERE customer_code = 'C0010'), 'ORD20260526059', 'delivered', 2499.00, 'Apple Watch Ultra 2', 1, '2026-05-15 10:00:00', '重庆市渝中区解放碑步行街88号', '顺丰速运', 'SF3234567897', '运动健身用'),
  ((SELECT id FROM customers WHERE customer_code = 'C0010'), 'ORD20260526060', 'pending', 799.00, '倍思磁吸充电宝10000mAh', 1, '2026-05-26 07:00:00', '重庆市渝中区解放碑步行街88号', NULL, NULL, NULL)
ON CONFLICT (order_code) DO NOTHING;

-- ═══════════════════════════════════════════
-- 商品目录（数码产品）
-- ═══════════════════════════════════════════

INSERT INTO products (
  product_code, name, category, price, original_price, stock_quantity, description, specs, image_url, is_active
) VALUES
  -- 手机
  ('P0001', 'iPhone 16 Pro Max 256GB', '手机', 9999.00, 10999.00, 50, '苹果旗舰手机，A18 Pro芯片，钛金属边框，4800万像素三摄系统', '{"屏幕":"6.9英寸 Super Retina XDR","芯片":"A18 Pro","内存":"8GB","存储":"256GB","电池":"4685mAh","重量":"227g"}', NULL, true),
  ('P0002', 'iPhone 16 128GB', '手机', 5999.00, 6999.00, 80, '苹果主力机型，A18芯片，4800万像素双摄，操作按钮', '{"屏幕":"6.1英寸 Super Retina XDR","芯片":"A18","内存":"8GB","存储":"128GB","电池":"3561mAh","重量":"170g"}', NULL, true),
  ('P0003', '华为 Mate 70 Pro 512GB', '手机', 7999.00, NULL, 30, '华为旗舰手机，麒麟芯片，红枫原色影像，超可靠玄武架构', '{"屏幕":"6.9英寸 LTPO OLED","芯片":"麒麟9020","内存":"12GB","存储":"512GB","电池":"5700mAh","重量":"225g"}', NULL, true),
  ('P0004', '小米 15 Pro 256GB', '手机', 4999.00, 5299.00, 60, '小米旗舰手机，骁龙8至尊版，徕卡光学镜头，5000mAh大电池', '{"屏幕":"6.73英寸 2K AMOLED","芯片":"骁龙8至尊版","内存":"12GB","存储":"256GB","电池":"5000mAh","重量":"213g"}', NULL, true),

  -- iPad
  ('P0005', 'iPad Pro 13英寸 M4 256GB', 'iPad', 10999.00, NULL, 25, '苹果最强平板，M4芯片，Ultra Retina XDR OLED显示屏，支持Apple Pencil Pro', '{"屏幕":"13英寸 Ultra Retina XDR OLED","芯片":"M4","内存":"16GB","存储":"256GB","重量":"579g","接口":"USB-C（雷雳4）"}', NULL, true),
  ('P0006', 'iPad Air 11英寸 M2 128GB', 'iPad', 4799.00, 5499.00, 40, '轻薄高性能平板，M2芯片，Liquid Retina显示屏，支持Apple Pencil Pro', '{"屏幕":"11英寸 Liquid Retina","芯片":"M2","内存":"8GB","存储":"128GB","重量":"462g","接口":"USB-C"}', NULL, true),
  ('P0007', 'iPad mini 7 128GB', 'iPad', 3999.00, NULL, 35, '便携小平板，A17 Pro芯片，8.3英寸全面屏，支持Apple Pencil Pro', '{"屏幕":"8.3英寸 Liquid Retina","芯片":"A17 Pro","内存":"8GB","存储":"128GB","重量":"293g","接口":"USB-C"}', NULL, true),

  -- 耳机
  ('P0008', 'AirPods Pro 2（USB-C）', '耳机', 1899.00, 2299.00, 100, '苹果主动降噪耳机，自适应透明模式，个性化空间音频，MagSafe充电盒', '{"类型":"入耳式","降噪":"主动降噪+自适应透明","芯片":"H2","续航":"单次6小时/充电盒30小时","防水":"IP54"}', NULL, true),
  ('P0009', 'AirPods 4', '耳机', 999.00, NULL, 120, '苹果半入耳式耳机，H2芯片，个性化空间音频，USB-C充电', '{"类型":"半入耳式","芯片":"H2","续航":"单次5小时/充电盒30小时","防水":"IP54"}', NULL, true),
  ('P0010', '索尼 WH-1000XM5', '耳机', 2499.00, 2999.00, 45, '索尼旗舰头戴式降噪耳机，30级降噪，30小时续航，LDAC高解析音频', '{"类型":"头戴式","降噪":"30级自动降噪","芯片":"V1+Q1","续航":"30小时","重量":"250g"}', NULL, true),
  ('P0011', '华为 FreeBuds Pro 4', '耳机', 1299.00, 1499.00, 70, '华为旗舰降噪耳机，智慧降噪3.0，高清通话，多设备连接', '{"类型":"入耳式","降噪":"智慧降噪3.0","芯片":"麒麟A2","续航":"单次6.5小时/充电盒30小时","防水":"IP54"}', NULL, true),

  -- 配件
  ('P0012', 'Apple Watch Series 10 46mm', '配件', 3299.00, NULL, 30, '苹果智能手表，S10芯片，更大更亮的广角OLED显示屏，睡眠呼吸暂停检测', '{"屏幕":"46mm 广角OLED","芯片":"S10","防水":"50米","续航":"18小时","健康":"心率/血氧/体温/ECG"}', NULL, true),
  ('P0013', 'MagSafe 充电器', '配件', 399.00, NULL, 200, '苹果磁吸无线充电器，支持iPhone 15W无线快充，磁吸对齐', '{"功率":"最高15W","接口":"USB-C","兼容":"iPhone 12及以上"}', NULL, true),
  ('P0014', 'AirPods Max（USB-C）银色', '配件', 4399.00, NULL, 15, '苹果头戴式耳机，H2芯片，主动降噪+通透模式，高保真音质', '{"类型":"头戴式","降噪":"主动降噪+通透模式","芯片":"H2","续航":"20小时","重量":"384g"}', NULL, true),
  ('P0015', 'iPad妙控键盘 13英寸', '配件', 2799.00, NULL, 20, '适用于iPad Pro 13英寸，内置触控板，背光键盘，USB-C直通充电', '{"兼容":"iPad Pro 13英寸 M4","接口":"USB-C","背光":"是","触控板":"是"}', NULL, true)
ON CONFLICT (product_code) DO NOTHING;
