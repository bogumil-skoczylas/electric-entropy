from datetime import datetime, timezone

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    DateTime,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.config import settings
from app.db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Product(Base):
    """Canonical, deduplicated product record (one row per real-world SKU)."""

    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)

    # Identity
    catalog_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    # Set when the manufacturer snapshot uses a different name for the same catalog_number.
    name_harvester: Mapped[str | None] = mapped_column(String(255))
    manufacturer: Mapped[str] = mapped_column(String(100), nullable=False, index=True)

    # Category
    category_raw: Mapped[str | None] = mapped_column(String(100))
    category: Mapped[str | None] = mapped_column(String(100), index=True)
    # How `category` was decided: 'static_map' | 'embedding_zeroshot' | 'empty_default'
    category_source: Mapped[str | None] = mapped_column(String(30))
    category_confidence: Mapped[float | None] = mapped_column(Numeric(4, 3))

    # Package size
    package_raw: Mapped[str | None] = mapped_column(String(50))
    package_quantity: Mapped[float | None] = mapped_column(Numeric(10, 2))
    package_unit: Mapped[str | None] = mapped_column(String(20))

    # Price
    price_raw: Mapped[str | None] = mapped_column(String(50))
    price_amount: Mapped[float | None] = mapped_column(Numeric(10, 2))
    price_currency: Mapped[str | None] = mapped_column(String(10), default="PLN")

    # Free-text attributes from the CSV, plus canonicalized tags parsed out of them.
    attributes_raw: Mapped[str | None] = mapped_column(Text)
    attributes_tags: Mapped[list[str] | None] = mapped_column(ARRAY(String(50)))

    # Harvester enrichment
    description: Mapped[str | None] = mapped_column(Text)
    specs: Mapped[dict | None] = mapped_column(JSONB)

    # 'catalog' | 'catalog+harvester' | 'harvester_only'
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="catalog")
    # 'active' | 'new' | 'discontinued'
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")

    embedding: Mapped[list[float] | None] = mapped_column(Vector(settings.embedding_dim))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class IngestionLog(Base):
    """Audit trail for every automated decision made while loading/enriching data.

    Powers the "show how and why" requirement for dedup / category / harvester decisions.
    """

    __tablename__ = "ingestion_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    stage: Mapped[str] = mapped_column(String(30), nullable=False)  # dedup | category | harvester
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    catalog_number: Mapped[str | None] = mapped_column(String(50), index=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    detail: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
