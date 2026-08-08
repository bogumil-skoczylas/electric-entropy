import pytest

from app.parsing import (
    catalog_number_base,
    normalize_catalog_number,
    parse_attributes,
    parse_package,
    parse_price,
)


def test_normalize_catalog_number_strips_and_uppercases():
    assert normalize_catalog_number("  po-10022 ") == "PO-10022"


@pytest.mark.parametrize(
    "raw,expected_base",
    [
        ("PO-10093", "PO-10093"),
        ("PO-10093A", "PO-10093"),
        ("BI-10220-1", "BI-10220"),
        ("BI-10282", "BI-10282"),
        ("CH-10248A", "CH-10248"),
    ],
)
def test_catalog_number_base_strips_suffix_variants(raw, expected_base):
    assert catalog_number_base(raw) == expected_base


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("x50", (50.0, None)),
        ("50 rxn", (50.0, "pcs")),
        ("50 reactions", (50.0, "pcs")),
        ("50szt", (50.0, "pcs")),
        ("50-pack", (50.0, "pcs")),
        ("50 szt.", (50.0, "pcs")),
        ("50 test.", (50.0, "pcs")),
        ("50", (50.0, None)),
        ("50 kg", (50.0, "kg")),
        ("50 l", (50.0, "l")),
        ("5 -", (5.0, None)),
        ("100 op", (100.0, "pcs")),
        ("", (None, None)),
        (None, (None, None)),
    ],
)
def test_parse_package(raw, expected):
    assert parse_package(raw) == expected


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("1021 zl", (1021.0, "PLN")),
        ("4199 PLN", (4199.0, "PLN")),
        ("2156", (2156.0, "PLN")),
        ("1990,00", (1990.0, "PLN")),
        ("385,00", (385.0, "PLN")),
        ("", (None, "PLN")),
        (None, (None, "PLN")),
    ],
)
def test_parse_price(raw, expected):
    assert parse_price(raw) == expected


def test_parse_attributes_maps_known_phrases_to_tags():
    raw = "przechowywanie 4C, chronic przed swiatlem"
    assert parse_attributes(raw) == ["store_at_4c", "protect_from_light"]


def test_parse_attributes_handles_single_phrase():
    assert parse_attributes("temp. pokojowa") == ["room_temperature"]


def test_parse_attributes_empty():
    assert parse_attributes("") == []
    assert parse_attributes(None) == []
