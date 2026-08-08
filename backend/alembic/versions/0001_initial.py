"""initial schema: products, ingestion_log

Revision ID: 0001
Revises:
Create Date: 2026-08-08
"""

import pgvector.sqlalchemy
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY, JSONB

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "products",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("catalog_number", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("name_harvester", sa.String(length=255), nullable=True),
        sa.Column("manufacturer", sa.String(length=100), nullable=False),
        sa.Column("category_raw", sa.String(length=100), nullable=True),
        sa.Column("category", sa.String(length=100), nullable=True),
        sa.Column("category_source", sa.String(length=30), nullable=True),
        sa.Column("category_confidence", sa.Numeric(4, 3), nullable=True),
        sa.Column("package_raw", sa.String(length=50), nullable=True),
        sa.Column("package_quantity", sa.Numeric(10, 2), nullable=True),
        sa.Column("package_unit", sa.String(length=20), nullable=True),
        sa.Column("price_raw", sa.String(length=50), nullable=True),
        sa.Column("price_amount", sa.Numeric(10, 2), nullable=True),
        sa.Column("price_currency", sa.String(length=10), nullable=True, server_default="PLN"),
        sa.Column("attributes_raw", sa.Text(), nullable=True),
        sa.Column("attributes_tags", ARRAY(sa.String(length=50)), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("specs", JSONB(), nullable=True),
        sa.Column("source", sa.String(length=20), nullable=False, server_default="catalog"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("embedding", pgvector.sqlalchemy.Vector(384), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("catalog_number", name="uq_products_catalog_number"),
    )
    op.create_index("ix_products_catalog_number", "products", ["catalog_number"])
    op.create_index("ix_products_manufacturer", "products", ["manufacturer"])
    op.create_index("ix_products_category", "products", ["category"])
    # HNSW doesn't need pre-existing data to build (unlike IVFFlat), which matters
    # here since this migration runs before the catalog is loaded.
    op.execute(
        "CREATE INDEX ix_products_embedding ON products "
        "USING hnsw (embedding vector_cosine_ops)"
    )

    op.create_table(
        "ingestion_log",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("stage", sa.String(length=30), nullable=False),
        sa.Column("action", sa.String(length=50), nullable=False),
        sa.Column("catalog_number", sa.String(length=50), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("detail", JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_ingestion_log_catalog_number", "ingestion_log", ["catalog_number"])


def downgrade() -> None:
    op.drop_table("ingestion_log")
    op.drop_index("ix_products_embedding", table_name="products")
    op.drop_table("products")
