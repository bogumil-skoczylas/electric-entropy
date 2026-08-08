"""Hybrid search: exact catalog-number match + pgvector semantic similarity.

Every result carries a `score` and a human-readable `reason` (never just a bare
number) per the task's relevance-evaluation requirement.
"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.embeddings import embed_text
from app.models import Product
from app.parsing import CATALOG_NUMBER_RE


def _filter_suffix(manufacturer: str | None, category: str | None) -> str:
    parts = []
    if manufacturer:
        parts.append(f"manufacturer={manufacturer}")
    if category:
        parts.append(f"category={category}")
    return f" (filtered by {', '.join(parts)})" if parts else ""


def _matches_filters(product: Product, manufacturer: str | None, category: str | None) -> bool:
    if manufacturer and product.manufacturer.lower() != manufacturer.lower():
        return False
    if category and (product.category or "").lower() != category.lower():
        return False
    return True


def _serialize(product: Product, score: float | None, match_type: str, reason: str) -> dict:
    return {
        "catalog_number": product.catalog_number,
        "name": product.name,
        "manufacturer": product.manufacturer,
        "category": product.category,
        "price_amount": product.price_amount,
        "price_currency": product.price_currency,
        "status": product.status,
        "source": product.source,
        "score": score,
        "match_type": match_type,
        "reason": reason,
    }


def hybrid_search(
    db: Session,
    q: str | None,
    manufacturer: str | None = None,
    category: str | None = None,
    limit: int = 10,
) -> list[dict]:
    results: list[dict] = []
    seen: set[str] = set()
    suffix = _filter_suffix(manufacturer, category)

    if q:
        q_norm = q.strip().upper()
        exact = db.query(Product).filter(func.upper(Product.catalog_number) == q_norm).first()
        if exact and _matches_filters(exact, manufacturer, category):
            reason = f"Exact catalog number match for '{q}'." + suffix
            results.append(_serialize(exact, 1.0, "exact", reason))
            seen.add(exact.catalog_number)

        # Skip the semantic branch for queries shaped like a catalog number once an
        # exact match already answered it - embedding a bare SKU produces meaningless
        # similarity scores. If no exact match was found (e.g. an uncorrected typo),
        # still fall back to semantic search rather than returning nothing.
        looks_like_catalog_number = bool(CATALOG_NUMBER_RE.match(q_norm))
        if not (looks_like_catalog_number and seen):
            query_embedding = embed_text(q)
            similarity = (1 - Product.embedding.cosine_distance(query_embedding)).label("similarity")
            stmt = select(Product, similarity).where(Product.embedding.is_not(None))
            if manufacturer:
                stmt = stmt.where(func.lower(Product.manufacturer) == manufacturer.lower())
            if category:
                stmt = stmt.where(func.lower(Product.category) == category.lower())
            stmt = stmt.order_by(similarity.desc()).limit(limit + len(seen))

            for product, similarity_value in db.execute(stmt).all():
                if len(results) >= limit:
                    break
                if product.catalog_number in seen:
                    continue
                reason = (
                    f"Semantic similarity {float(similarity_value):.2f} to '{q}', based on the "
                    "product's name, category, package/attributes and (when available) harvested "
                    "description."
                ) + suffix
                results.append(_serialize(product, float(similarity_value), "semantic", reason))
                seen.add(product.catalog_number)
    else:
        stmt = select(Product).order_by(Product.name)
        if manufacturer:
            stmt = stmt.where(func.lower(Product.manufacturer) == manufacturer.lower())
        if category:
            stmt = stmt.where(func.lower(Product.category) == category.lower())
        stmt = stmt.limit(limit)
        for product in db.execute(stmt).scalars().all():
            reason = "Filtered listing (no search query provided)." + suffix
            results.append(_serialize(product, None, "filter", reason))

    return results[:limit]
