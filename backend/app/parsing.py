"""Parsing helpers for the messy raw CSV fields.

Kept dependency-free and pure so they're easy to unit test in isolation.
"""

import re

CATALOG_NUMBER_RE = re.compile(r"^([A-Z]{2}-\d{5})([A-Z]|-\d+)?$")

_PACKAGE_RE = re.compile(r"^[xX]?(\d+(?:[.,]\d+)?)\s*-?\s*([a-zA-Z.]*)$")

# Count-based units all normalize to "pcs"; physical units are kept as-is (the source
# data attaches kg/l/ml/g inconsistently even to reagent kits - documented as noise,
# not silently "fixed").
_UNIT_MAP: dict[str, str] = {
    "": None,
    "szt": "pcs",
    "szt.": "pcs",
    "pack": "pcs",
    "rxn": "pcs",
    "reactions": "pcs",
    "test": "pcs",
    "test.": "pcs",
    "op": "pcs",
}

_PRICE_RE = re.compile(r"^([\d.,]+)\s*(zl|pln)?$", re.IGNORECASE)

_ATTRIBUTE_TAG_MAP: dict[str, str] = {
    "wymaga suchego lodu przy transporcie": "dry_ice_required_for_transport",
    "przechowywanie 4c": "store_at_4c",
    "chronic przed swiatlem": "protect_from_light",  # source typo for "chronić"
    "temp. pokojowa": "room_temperature",
    "przechowywanie -20c": "store_at_minus_20c",
    "termin waznosci 12 mies. od daty produkcji": "shelf_life_12_months_from_production",
}


def normalize_catalog_number(raw: str) -> str:
    return raw.strip().upper()


def catalog_number_base(catalog_number: str) -> str:
    """Strip a suffix variant (trailing letter or "-<digits>") down to the base number.

    E.g. "PO-10093A" -> "PO-10093", "BI-10220-1" -> "BI-10220". Used only to *detect*
    candidate duplicates; the row content is still compared before merging.
    """
    match = CATALOG_NUMBER_RE.match(catalog_number)
    if not match:
        return catalog_number
    return match.group(1)


def parse_package(raw: str | None) -> tuple[float | None, str | None]:
    """Return (quantity, normalized_unit) from a package-size string."""
    if not raw or not raw.strip():
        return None, None
    match = _PACKAGE_RE.match(raw.strip())
    if not match:
        return None, None
    quantity = float(match.group(1).replace(",", "."))
    unit_token = match.group(2).strip(".").lower() if match.group(2) else ""
    unit = _UNIT_MAP.get(unit_token, unit_token or None)
    return quantity, unit


def parse_price(raw: str | None) -> tuple[float | None, str]:
    """Return (amount, currency). Currency is always PLN in this dataset."""
    if raw is None or not raw.strip():
        return None, "PLN"
    match = _PRICE_RE.match(raw.strip())
    if not match:
        return None, "PLN"
    amount = round(float(match.group(1).replace(",", ".")), 2)
    return amount, "PLN"


def parse_attributes(raw: str | None) -> list[str]:
    """Split the free-text attribute field into canonical English tags."""
    if not raw or not raw.strip():
        return []
    tags = []
    for part in raw.split(","):
        part = part.strip().lower()
        if not part:
            continue
        tags.append(_ATTRIBUTE_TAG_MAP.get(part, part.replace(" ", "_").replace(".", "")))
    return tags
