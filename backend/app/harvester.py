"""Parsing + typo-tolerant SKU matching for the NovaGen manufacturer HTML snapshot."""

import re

from bs4 import BeautifulSoup

# Characters that are easy to confuse when a catalog number is retyped/OCR'd/scraped
# (e.g. the source snapshot has "NO-103l6" instead of "NO-10316"). Mapping is built
# bidirectionally so a typo in either direction can be corrected.
_LOOKALIKES = {"L": "1", "O": "0", "I": "1", "S": "5", "B": "8", "Z": "2"}
_LOOKALIKES.update({v: k for k, v in _LOOKALIKES.items()})

_DISCONTINUED_HINT_RE = re.compile(r"wycofywan", re.IGNORECASE)


def parse_novagen_html(html: str) -> list[dict]:
    """Extract product cards as [{sku_raw, name, description, specs}, ...]."""
    soup = BeautifulSoup(html, "lxml")
    cards = []
    for card in soup.select(".product-card"):
        name_el = card.select_one(".product-name")
        desc_el = card.select_one(".product-desc")
        specs: dict[str, str | None] = {}
        for li in card.select(".specs li"):
            text = li.get_text(strip=True)
            if ":" in text:
                key, value = text.split(":", 1)
                specs[key.strip()] = value.strip()
            else:
                specs[text] = None
        cards.append(
            {
                "sku_raw": (card.get("data-sku") or "").strip(),
                "name": name_el.get_text(strip=True) if name_el else "",
                "description": " ".join(desc_el.get_text(" ", strip=True).split()) if desc_el else None,
                "specs": specs,
            }
        )
    return cards


def correct_typo_sku(normalized_sku: str, known_catalog_numbers: set[str]) -> tuple[str | None, bool]:
    """Try to resolve `normalized_sku` against known catalog numbers.

    Returns (matched_catalog_number, was_corrected). If the SKU isn't found as-is,
    tries single-character look-alike substitutions and accepts the correction only
    if it resolves to exactly one known catalog number (avoids guessing when
    ambiguous).
    """
    if normalized_sku in known_catalog_numbers:
        return normalized_sku, False

    candidates = set()
    for i, ch in enumerate(normalized_sku):
        replacement = _LOOKALIKES.get(ch)
        if replacement:
            candidates.add(normalized_sku[:i] + replacement + normalized_sku[i + 1 :])

    matches = [c for c in candidates if c in known_catalog_numbers]
    if len(matches) == 1:
        return matches[0], True
    return None, False


def looks_discontinued(description: str | None) -> bool:
    return bool(description and _DISCONTINUED_HINT_RE.search(description))
