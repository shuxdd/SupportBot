import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.models import Customer, Order, Product


@pytest.fixture(scope="session")
def engine():
    eng = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(eng)
    return eng


@pytest.fixture()
def db(engine):
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)
    yield session
    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture()
def customer(db):
    c = Customer(
        customer_code="C9999",
        full_name="测试用户",
        phone="13900009999",
        email="test@test.com",
        address="测试地址",
        vip_level="普通",
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


@pytest.fixture()
def product(db):
    p = Product(
        product_code="P9999",
        name="测试手机",
        category="手机",
        price=4999.0,
        original_price=5999.0,
        stock_quantity=100,
        description="测试商品",
        is_active=True,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


@pytest.fixture()
def pending_order(db, customer):
    o = Order(
        customer_id=customer.id,
        order_code="ORD_TEST_001",
        order_status="pending",
        total_amount=4999.0,
        product_name="测试手机",
        quantity=1,
        shipping_address="测试地址",
    )
    db.add(o)
    db.commit()
    db.refresh(o)
    return o


@pytest.fixture()
def paid_order(db, customer):
    o = Order(
        customer_id=customer.id,
        order_code="ORD_TEST_002",
        order_status="paid",
        total_amount=999.0,
        product_name="测试耳机",
        quantity=1,
        shipping_address="测试地址",
    )
    db.add(o)
    db.commit()
    db.refresh(o)
    return o
