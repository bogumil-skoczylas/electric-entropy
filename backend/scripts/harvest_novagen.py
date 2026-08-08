"""Merge `Data_producent_novagen_snapshot.html` into the `products` table.

Matches harvester cards to catalog rows strictly by catalog number (never by name,
since names can legitimately differ between the two sources). Handles:
  - a typo'd SKU in the snapshot (look-alike character correction)
  - a name mismatch for an otherwise-matched SKU (catalog name stays canonical)
  - cards with no catalog counterpart (inserted as harvester_only products)
"""

import argparse
import logging
import os
import sys

from app.db import SessionLocal
from app.harvester import correct_typo_sku, looks_discontinued, names_differ, parse_novagen_html
from app.models import IngestionLog, Product
from app.parsing import normalize_catalog_number

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

DEFAULT_HTML_PATH = os.environ.get(
    "HARVESTER_HTML_PATH", "/app/sources/Data_producent_novagen_snapshot.html"
)
HARVESTER_MANUFACTURER = "NovaGen Labs"


def main(html_path: str) -> None:
    with open(html_path, encoding="utf-8") as f:
        cards = parse_novagen_html(f.read())
    logger.info("Parsed %d product cards from %s", len(cards), html_path)

    db = SessionLocal()
    try:
        known_catalog_numbers = {c for (c,) in db.query(Product.catalog_number).all()}

        matched, corrected, new_products, name_mismatches = 0, 0, 0, 0
        for card in cards:
            sku_norm = normalize_catalog_number(card["sku_raw"])
            matched_sku, was_corrected = correct_typo_sku(sku_norm, known_catalog_numbers)

            if matched_sku is None:
                status = "discontinued" if looks_discontinued(card["description"]) else "new"
                db.add(
                    Product(
                        catalog_number=sku_norm,
                        name=card["name"],
                        manufacturer=HARVESTER_MANUFACTURER,
                        description=card["description"],
                        specs=card["specs"] or None,
                        source="harvester_only",
                        status=status,
                    )
                )
                db.add(
                    IngestionLog(
                        stage="harvester",
                        action="harvester_only_product",
                        catalog_number=sku_norm,
                        reason=(
                            f"Snapshot SKU {sku_norm} has no counterpart in the catalog CSV; "
                            f"inserted as a harvester-only product with status='{status}'."
                        ),
                        detail={"name": card["name"]},
                    )
                )
                new_products += 1
                continue

            if was_corrected:
                db.add(
                    IngestionLog(
                        stage="harvester",
                        action="sku_typo_corrected",
                        catalog_number=matched_sku,
                        reason=(
                            f"Snapshot SKU '{card['sku_raw']}' does not exist in the catalog but "
                            f"matches '{matched_sku}' after correcting a look-alike character typo; "
                            "accepted since it resolves to exactly one known catalog number."
                        ),
                        detail={"raw_sku": card["sku_raw"]},
                    )
                )
                corrected += 1

            product = db.query(Product).filter(Product.catalog_number == matched_sku).one()
            product.description = card["description"]
            product.specs = card["specs"] or None
            product.source = "catalog+harvester"

            if names_differ(card["name"], product.name):
                product.name_harvester = card["name"]
                db.add(
                    IngestionLog(
                        stage="harvester",
                        action="name_mismatch_kept_catalog_name",
                        catalog_number=matched_sku,
                        reason=(
                            f"Harvester name '{card['name']}' differs from catalog name "
                            f"'{product.name}' for the same catalog number; matched by catalog "
                            "number only, kept the catalog name as canonical and stored the "
                            "harvester name separately."
                        ),
                        detail={"catalog_name": product.name, "harvester_name": card["name"]},
                    )
                )
                name_mismatches += 1

            matched += 1

        db.commit()
        logger.info(
            "Matched %d cards (%d via typo correction, %d name mismatches), "
            "inserted %d harvester-only products",
            matched,
            corrected,
            name_mismatches,
            new_products,
        )
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html-path", default=DEFAULT_HTML_PATH)
    args = parser.parse_args(sys.argv[1:])
    main(args.html_path)
