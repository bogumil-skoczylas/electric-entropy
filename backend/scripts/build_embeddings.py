"""Compute product embeddings and resolve any remaining empty/unmapped categories.

Must run after load_catalog.py and harvest_novagen.py so the embedding text can
include the harvested description/specs when available.

Category zero-shot step: for products whose category is still empty (not covered by
the static PL/EN map in app.categories), classify via cosine similarity between the
product's text embedding and each canonical category label's embedding. This reuses
the same local, offline model already required for search - no external LLM call -
and every decision is logged with its confidence score for auditability.
"""

import logging

import numpy as np

from app.categories import CANONICAL_CATEGORIES, UNCATEGORIZED
from app.config import settings
from app.db import SessionLocal
from app.embeddings import embed_text
from app.models import IngestionLog, Product

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def product_text(product: Product) -> str:
    parts = [
        product.name,
        product.name_harvester,
        product.category or product.category_raw,
        product.manufacturer,
        product.package_raw,
        product.attributes_raw,
        product.description,
    ]
    if product.specs:
        parts.extend(f"{k}: {v}" for k, v in product.specs.items() if v)
    return ". ".join(p for p in parts if p)


def classify_category(embedding: list[float], label_embeddings: dict[str, list[float]]) -> tuple[str, float]:
    vector = np.array(embedding)
    best_label, best_score = UNCATEGORIZED, -1.0
    for label, label_embedding in label_embeddings.items():
        score = float(np.dot(vector, np.array(label_embedding)))
        if score > best_score:
            best_label, best_score = label, score
    if best_score < settings.category_confidence_threshold:
        return UNCATEGORIZED, best_score
    return best_label, best_score


def main() -> None:
    label_embeddings = {label: embed_text(label) for label in CANONICAL_CATEGORIES}

    db = SessionLocal()
    try:
        products = db.query(Product).all()
        logger.info("Computing embeddings for %d products", len(products))

        classified = 0
        for product in products:
            embedding = embed_text(product_text(product))
            product.embedding = embedding

            if product.category is None:
                label, confidence = classify_category(embedding, label_embeddings)
                source = "embedding_zeroshot" if label != UNCATEGORIZED else "empty_default"
                product.category = label
                product.category_source = source
                product.category_confidence = round(confidence, 3)
                db.add(
                    IngestionLog(
                        stage="category",
                        action=source,
                        catalog_number=product.catalog_number,
                        reason=(
                            f"Raw category '{product.category_raw or ''}' was empty/unmapped; "
                            f"assigned '{label}' via embedding zero-shot classification "
                            f"(confidence {confidence:.2f})."
                        ),
                        detail={"raw_category": product.category_raw, "confidence": confidence},
                    )
                )
                classified += 1

        db.commit()
        logger.info("Done. %d products classified via embedding zero-shot.", classified)
    finally:
        db.close()


if __name__ == "__main__":
    main()
