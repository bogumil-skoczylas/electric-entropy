"""Load `Data_katalog_probka.csv` into the `products` table.

Pipeline: read raw rows -> resolve duplicate/near-duplicate catalog numbers
(app.dedup) -> parse package/price/attributes/category (app.parsing,
app.categories) -> upsert into Postgres -> persist every dedup decision to
`ingestion_log` for auditability.

Category values left unmapped here (empty or, in this dataset, never actually
unmapped-but-nonempty) are resolved later by scripts/build_embeddings.py via
embedding zero-shot classification.
"""

import argparse
import csv
import logging
import os
import sys

from sqlalchemy.dialects.postgresql import insert

from app.categories import map_static_category
from app.db import SessionLocal
from app.dedup import deduplicate_rows
from app.models import IngestionLog, Product
from app.parsing import normalize_catalog_number, parse_attributes, parse_package, parse_price

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

DEFAULT_CSV_PATH = os.environ.get("CATALOG_CSV_PATH", "/app/sources/Data_katalog_probka.csv")


def read_raw_rows(csv_path: str) -> list[dict]:
    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = []
        for line_no, row in enumerate(reader, start=2):  # header is line 1
            row["line_no"] = line_no
            row["catalog_number"] = normalize_catalog_number(row["nr_katalogowy"])
            rows.append(row)
    return rows


def row_to_product_fields(row: dict) -> dict:
    package_quantity, package_unit = parse_package(row.get("opakowanie"))
    price_amount, price_currency = parse_price(row.get("cena"))
    attributes_tags = parse_attributes(row.get("atrybuty_dodatkowe"))
    category_raw = (row.get("kategoria") or "").strip() or None
    category = map_static_category(category_raw)

    return {
        "catalog_number": row["catalog_number"],
        "name": row["nazwa"].strip(),
        "manufacturer": row["producent"].strip(),
        "category_raw": category_raw,
        "category": category,
        "category_source": "static_map" if category else None,
        "package_raw": (row.get("opakowanie") or "").strip() or None,
        "package_quantity": package_quantity,
        "package_unit": package_unit,
        "price_raw": (row.get("cena") or "").strip() or None,
        "price_amount": price_amount,
        "price_currency": price_currency,
        "attributes_raw": (row.get("atrybuty_dodatkowe") or "").strip() or None,
        "attributes_tags": attributes_tags or None,
        "source": "catalog",
        "status": "active",
    }


def upsert_products(db, kept_rows: list[dict]) -> int:
    count = 0
    for row in kept_rows:
        fields = row_to_product_fields(row)
        stmt = insert(Product).values(**fields)
        update_fields = {k: v for k, v in fields.items() if k != "catalog_number"}
        stmt = stmt.on_conflict_do_update(index_elements=["catalog_number"], set_=update_fields)
        db.execute(stmt)
        count += 1
    return count


def log_dedup_decisions(db, dedup_logs: list[dict]) -> None:
    for log in dedup_logs:
        db.add(
            IngestionLog(
                stage="dedup",
                action=log["action"],
                catalog_number=log["catalog_number"],
                reason=log["reason"],
                detail=log["detail"],
            )
        )


def main(csv_path: str) -> None:
    raw_rows = read_raw_rows(csv_path)
    logger.info("Read %d raw rows from %s", len(raw_rows), csv_path)

    kept_rows, dedup_logs = deduplicate_rows(raw_rows)
    logger.info(
        "Resolved to %d canonical products (%d duplicate rows dropped/merged)",
        len(kept_rows),
        len(dedup_logs),
    )

    db = SessionLocal()
    try:
        upsert_products(db, kept_rows)
        log_dedup_decisions(db, dedup_logs)
        db.commit()
    finally:
        db.close()

    logger.info("Done.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv-path", default=DEFAULT_CSV_PATH)
    args = parser.parse_args(sys.argv[1:])
    main(args.csv_path)
