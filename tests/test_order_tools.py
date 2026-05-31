from app.services import mcp_tool_service


class TestCreateOrder:
    def test_create_order_success(self, db, customer):
        result = mcp_tool_service.create_order(
            db,
            product_name="iPhone 16",
            customer_code=customer.customer_code,
            quantity=2,
            total_amount=11998.0,
        )
        assert result["success"] is True
        order = result["order"]
        assert order["product_name"] == "iPhone 16"
        assert order["quantity"] == 2
        assert order["total_amount"] == 11998.0
        assert order["order_status"] == "pending"

    def test_create_order_customer_not_found(self, db):
        result = mcp_tool_service.create_order(
            db,
            product_name="iPhone 16",
            customer_code="C0000",
        )
        assert result["success"] is False
        assert "customer not found" in result["reason"]


class TestConfirmPayment:
    def test_confirm_payment_success(self, db, pending_order):
        result = mcp_tool_service.confirm_payment(
            db,
            order_code=pending_order.order_code,
            payment_method="支付宝",
        )
        assert result["success"] is True
        assert result["order"]["order_status"] == "paid"

    def test_confirm_payment_already_paid(self, db, paid_order):
        result = mcp_tool_service.confirm_payment(
            db,
            order_code=paid_order.order_code,
        )
        assert result["success"] is False
        assert "非待付款状态" in result["reason"]

    def test_confirm_payment_order_not_found(self, db):
        result = mcp_tool_service.confirm_payment(
            db,
            order_code="ORD_NOT_EXIST",
        )
        assert result["success"] is False
        assert "not found" in result["reason"]

    def test_confirm_payment_creates_notification(self, db, pending_order, customer):
        from app.services import notification_service

        before = notification_service.get_unread_notifications(db, customer.id)
        mcp_tool_service.confirm_payment(db, order_code=pending_order.order_code)
        after = notification_service.get_unread_notifications(db, customer.id)
        assert len(after) == len(before) + 1
        assert "已付款" in after[0].content


class TestCancelOrder:
    def test_cancel_pending_order(self, db, pending_order):
        result = mcp_tool_service.cancel_order(
            db,
            order_code=pending_order.order_code,
            reason="不想要了",
        )
        assert result["success"] is True
        assert result["order"]["order_status"] == "cancelled"

    def test_cancel_paid_order(self, db, paid_order):
        result = mcp_tool_service.cancel_order(
            db,
            order_code=paid_order.order_code,
        )
        assert result["success"] is True
        assert result["order"]["order_status"] == "cancelled"

    def test_cancel_shipped_order_fails(self, db, customer):
        o = mcp_tool_service.create_order(
            db,
            product_name="测试",
            customer_code=customer.customer_code,
        )
        mcp_tool_service.update_order(
            db,
            order_code=o["order"]["order_code"],
            order_status="shipped",
        )
        result = mcp_tool_service.cancel_order(
            db,
            order_code=o["order"]["order_code"],
        )
        assert result["success"] is False
        assert "无法取消" in result["reason"]

    def test_cancel_order_not_found(self, db):
        result = mcp_tool_service.cancel_order(db, order_code="ORD_NOT_EXIST")
        assert result["success"] is False


class TestUpdateOrder:
    def test_update_order_status(self, db, pending_order):
        result = mcp_tool_service.update_order(
            db,
            order_code=pending_order.order_code,
            order_status="shipped",
            shipping_company="顺丰速运",
            tracking_number="SF123456",
        )
        assert result["success"] is True
        assert result["order"]["order_status"] == "shipped"
        assert result["order"]["shipping_company"] == "顺丰速运"

    def test_update_order_no_fields(self, db, pending_order):
        result = mcp_tool_service.update_order(
            db,
            order_code=pending_order.order_code,
        )
        assert result["success"] is False
        assert "no fields" in result["reason"]

    def test_update_order_status_change_creates_notification(self, db, pending_order, customer):
        from app.services import notification_service

        before = notification_service.get_unread_notifications(db, customer.id)
        mcp_tool_service.update_order(
            db,
            order_code=pending_order.order_code,
            order_status="shipped",
        )
        after = notification_service.get_unread_notifications(db, customer.id)
        assert len(after) == len(before) + 1
        assert "已发货" in after[0].content


class TestSearchProducts:
    def test_search_by_keyword(self, db, product):
        result = mcp_tool_service.search_products(db, query="手机")
        assert result["found"] is True
        assert result["count"] >= 1
        assert any(p["product_code"] == "P9999" for p in result["products"])

    def test_search_by_category(self, db, product):
        result = mcp_tool_service.search_products(db, category="手机")
        assert result["found"] is True

    def test_search_no_results(self, db):
        result = mcp_tool_service.search_products(db, query="不存在的商品")
        assert result["found"] is False
        assert result["count"] == 0


class TestGetProductDetails:
    def test_get_existing_product(self, db, product):
        result = mcp_tool_service.get_product_details(db, product_code="P9999")
        assert result["found"] is True
        assert result["product"]["name"] == "测试手机"
        assert result["product"]["price"] == 4999.0

    def test_get_nonexistent_product(self, db):
        result = mcp_tool_service.get_product_details(db, product_code="P0000")
        assert result["found"] is False
