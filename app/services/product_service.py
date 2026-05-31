from typing import Optional

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.models import Product
from app.schemas.product import ProductCreate, ProductUpdate


def create_product(db: Session, payload: ProductCreate) -> Product:
    product = Product(**payload.model_dump(exclude_none=True))
    db.add(product)
    db.commit()
    db.refresh(product)
    return product


def get_product_by_code(db: Session, product_code: str) -> Optional[Product]:
    stmt = select(Product).where(Product.product_code == product_code)
    return db.scalar(stmt)


def list_products(
    db: Session,
    category: Optional[str] = None,
    limit: Optional[int] = None,
) -> list[Product]:
    stmt = select(Product).where(Product.is_active == True).order_by(Product.id)
    if category is not None:
        stmt = stmt.where(Product.category == category)
    if limit is not None and limit > 0:
        stmt = stmt.limit(limit)
    return list(db.scalars(stmt).all())


def search_products(
    db: Session,
    query: Optional[str] = None,
    category: Optional[str] = None,
    limit: int = 5,
) -> list[Product]:
    stmt = select(Product).where(Product.is_active == True)
    if query:
        like_pattern = f"%{query}%"
        stmt = stmt.where(
            or_(
                Product.name.ilike(like_pattern),
                Product.description.ilike(like_pattern),
                Product.product_code.ilike(like_pattern),
            )
        )
    if category:
        stmt = stmt.where(Product.category == category)
    stmt = stmt.order_by(Product.id).limit(limit)
    return list(db.scalars(stmt).all())
