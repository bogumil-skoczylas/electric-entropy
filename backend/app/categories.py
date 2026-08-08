"""Category taxonomy: canonical labels + static PL/EN synonym mapping.

Every non-empty raw `kategoria` value observed in the source CSV maps cleanly to one
of the canonical labels below (verified by inspecting all distinct raw values). Empty
raw categories are left unmapped here and resolved later via embedding zero-shot
classification in scripts/build_embeddings.py, so that decision can be logged with a
confidence score instead of guessed silently.
"""

CANONICAL_CATEGORIES = [
    "PCR Reagents",
    "Nucleic Acid Isolation Kits",
    "Laboratory Plasticware",
    "Measuring Equipment",
    "Chemicals & Reagents",
]

UNCATEGORIZED = "Uncategorized"

# Raw values are matched case-insensitively after stripping whitespace.
_STATIC_CATEGORY_MAP: dict[str, str] = {
    # PCR Reagents
    "pcr reagents": "PCR Reagents",
    "pcr - odczynniki": "PCR Reagents",
    "odczynniki do pcr": "PCR Reagents",
    "odczynniki pcr": "PCR Reagents",
    # Nucleic Acid Isolation Kits
    "nucleic acid isolation": "Nucleic Acid Isolation Kits",
    "izolacja kwasow nukleinowych": "Nucleic Acid Isolation Kits",
    "izolacja dna/rna": "Nucleic Acid Isolation Kits",
    "izolacja dna": "Nucleic Acid Isolation Kits",
    # Laboratory Plasticware
    "plastik laboratoryjny": "Laboratory Plasticware",
    "plastiki lab.": "Laboratory Plasticware",
    "sprzet jednorazowy": "Laboratory Plasticware",
    "laboratory plasticware": "Laboratory Plasticware",
    # Measuring Equipment
    "measuring equipment": "Measuring Equipment",
    "pomiary": "Measuring Equipment",
    "aparatura pomiarowa": "Measuring Equipment",
    "sprzet pomiarowy": "Measuring Equipment",
    # Chemicals & Reagents
    "chemia laboratoryjna": "Chemicals & Reagents",
    "odczynniki": "Chemicals & Reagents",
    "chemicals": "Chemicals & Reagents",
    "odczynniki chemiczne": "Chemicals & Reagents",
}


def map_static_category(raw_category: str | None) -> str | None:
    """Return the canonical category for a known raw value, or None if unmapped/empty."""
    if not raw_category or not raw_category.strip():
        return None
    return _STATIC_CATEGORY_MAP.get(raw_category.strip().lower())
