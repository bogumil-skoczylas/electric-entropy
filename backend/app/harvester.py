"""Parsing + typo-tolerant SKU matching for the NovaGen manufacturer HTML snapshot."""

import re
import unicodedata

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


def _edit_distance(a: str, b: str) -> int:
    """Edit distance: insertions, deletions, substitutions, adjacent transpositions.

    Adjacent-transposition support (a restricted/OSA Damerau-Levenshtein distance)
    matters here because swapped adjacent characters ("10136" vs "10316") are a very
    common typo shape that a plain Levenshtein distance would otherwise charge two
    edits for, pushing it outside the default correction radius.
    """
    if a == b:
        return 0
    la, lb = len(a), len(b)
    d = [[0] * (lb + 1) for _ in range(la + 1)]
    for i in range(la + 1):
        d[i][0] = i
    for j in range(lb + 1):
        d[0][j] = j
    for i in range(1, la + 1):
        for j in range(1, lb + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[la][lb]


def correct_typo_sku(
    normalized_sku: str, known_catalog_numbers: set[str], max_distance: int = 1
) -> tuple[str | None, bool]:
    """Try to resolve `normalized_sku` against known catalog numbers.

    Returns (matched_catalog_number, was_corrected). Two strategies are tried, in
    order, and a correction is only ever accepted if it resolves to exactly one
    known catalog number - ambiguous corrections are rejected rather than guessed:

    1. Single-character look-alike substitution (cheap fast path for the common
       OCR/typing confusions like "L"/"1", "O"/"0"). This is a shortlist, not a
       full scan, so it stays fast even against a very large catalog.
    2. A general edit-distance fallback against every known catalog number, which
       also catches typo shapes we can't enumerate in advance - transpositions,
       missing/extra characters, digit swaps not in the look-alike table, etc.
       `max_distance` controls how many single-character edits are tolerated;
       keep it small (default 1) since a larger radius increases the chance of
       an ambiguous (and therefore rejected) match at catalog scale.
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
    if len(matches) > 1:
        return None, False

    best_distance = max_distance + 1
    best_matches: list[str] = []
    for candidate in known_catalog_numbers:
        if abs(len(candidate) - len(normalized_sku)) > max_distance:
            continue
        distance = _edit_distance(normalized_sku, candidate)
        if distance < best_distance:
            best_distance = distance
            best_matches = [candidate]
        elif distance == best_distance:
            best_matches.append(candidate)

    if best_distance <= max_distance and len(best_matches) == 1:
        return best_matches[0], True
    return None, False


def looks_discontinued(description: str | None) -> bool:
    return bool(description and _DISCONTINUED_HINT_RE.search(description))


def names_differ(name_a: str, name_b: str) -> bool:
    """Compare two product names ignoring case, whitespace and Polish diacritics.

    The CSV catalog is plain-ASCII ("plytek") while the HTML snapshot uses proper
    Polish spelling ("płytek") for the same product - that's not a real mismatch,
    only a genuine wording difference (e.g. "Mix do PCR 2x" vs "Mix PCR 2x Universal")
    should be flagged.
    """

    def _fold(name: str) -> str:
        # "ł" doesn't decompose via NFKD like other Polish diacritics (ą, ć, ę, ...),
        # it's its own letterform, so it needs an explicit substitution first.
        folded = name.strip().lower().replace("ł", "l")
        decomposed = unicodedata.normalize("NFKD", folded)
        return "".join(ch for ch in decomposed if not unicodedata.combining(ch))

    return _fold(name_a) != _fold(name_b)
