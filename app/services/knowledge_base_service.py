from __future__ import annotations

import logging
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import PolicyDocument
from app.schemas.policy_document import PolicyDocumentCreate, PolicyDocumentRead
from app.services import knowledge_vector_service

logger = logging.getLogger("uvicorn.error")

POLICY_KEYWORDS = [
    "退款", "退货", "换货", "保修", "维修", "配送", "物流",
    "发货", "运费", "会员", "权益", "发票", "支付", "账号",
    "密码", "促销", "优惠券", "取消订单",
]


def get_document(db: Session, document_id: int) -> Optional[PolicyDocument]:
    return db.get(PolicyDocument, document_id)


def list_documents(
    db: Session,
    category: Optional[str] = None,
) -> list[PolicyDocument]:
    stmt = select(PolicyDocument).order_by(PolicyDocument.category, PolicyDocument.id)
    if category:
        stmt = stmt.where(PolicyDocument.category == category)
    return list(db.scalars(stmt).all())


def create_document(db: Session, payload: PolicyDocumentCreate) -> PolicyDocument:
    doc = PolicyDocument(**payload.model_dump())
    db.add(doc)
    db.commit()
    db.refresh(doc)
    rebuild_index(db)
    return doc


def rebuild_index(db: Session) -> int:
    documents = list_documents(db)
    reads = [
        PolicyDocumentRead.model_validate(doc)
        for doc in documents
    ]
    knowledge_vector_service.replace_documents(reads)
    logger.info("Knowledge base index rebuilt document_count=%s", len(reads))
    return len(reads)


def search_documents(
    db: Session,
    query: str,
    top_n: int = 5,
) -> list[dict]:
    documents = list_documents(db)
    if not documents:
        logger.info("No documents available for hybrid search")
        return []

    doc_map = {doc.id: doc for doc in documents}
    ranked: dict[int, dict] = {}
    query_keywords = [kw for kw in POLICY_KEYWORDS if kw in query]

    for doc in documents:
        keyword_hits = _count_keyword_hits(query_keywords, doc)
        if keyword_hits <= 0:
            continue
        keyword_score = 0.6 + min(keyword_hits, 5) * 0.08
        ranked[doc.id] = {
            "document": doc,
            "retrieval_score": keyword_score,
            "retrieval_sources": ["keyword"],
        }

    vector_rows = knowledge_vector_service.search_documents(
        query=query,
        top_n=top_n * 2,
    )
    for row in vector_rows:
        doc = doc_map.get(row["document_id"])
        if doc is None:
            continue
        vector_score = row["vector_score"] * 0.7
        existing = ranked.get(doc.id)
        if existing is None:
            ranked[doc.id] = {
                "document": doc,
                "retrieval_score": vector_score,
                "retrieval_sources": ["vector"],
            }
            continue
        existing["retrieval_score"] += vector_score
        if "vector" not in existing["retrieval_sources"]:
            existing["retrieval_sources"].append("vector")

    results = sorted(
        ranked.values(),
        key=lambda item: item["retrieval_score"],
        reverse=True,
    )
    if results:
        logger.info(
            "Knowledge hybrid search query=%r top_n=%s keyword_hits=%s vector_hits=%s merged_hits=%s",
            query, top_n,
            sum(1 for item in ranked.values() if "keyword" in item["retrieval_sources"]),
            len(vector_rows),
            len(results[:top_n]),
        )
        return results[:top_n]

    logger.info(
        "Knowledge hybrid search fallback to all documents query=%r top_n=%s",
        query, top_n,
    )
    return [
        {"document": doc, "retrieval_score": 0.0, "retrieval_sources": ["recent"]}
        for doc in documents[:top_n]
    ]


def _count_keyword_hits(keywords: list[str], doc: PolicyDocument) -> int:
    if not keywords:
        return 0
    haystack = f"{doc.title} {doc.content} {doc.tags or ''}"
    return sum(1 for keyword in keywords if keyword in haystack)
