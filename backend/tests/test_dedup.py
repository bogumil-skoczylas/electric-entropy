from app.dedup import deduplicate_rows


def _row(line_no, catalog_number, **overrides):
    base = {
        "line_no": line_no,
        "catalog_number": catalog_number,
        "nazwa": "Produkt X",
        "producent": "PolyLab Systems",
        "kategoria": "PCR reagents",
        "opakowanie": "50 rxn",
        "cena": "100,00",
        "atrybuty_dodatkowe": "",
    }
    base.update(overrides)
    return base


def test_exact_duplicate_row_is_dropped():
    rows = [_row(2, "CH-10160"), _row(58, "CH-10160")]
    kept, logs = deduplicate_rows(rows)
    assert len(kept) == 1
    assert len(logs) == 1
    assert logs[0]["action"] == "dropped_duplicate_row"


def test_suffix_variant_is_merged_into_base_catalog_number():
    rows = [_row(43, "PO-10093"), _row(157, "PO-10093A")]
    kept, logs = deduplicate_rows(rows)
    assert len(kept) == 1
    assert kept[0]["catalog_number"] == "PO-10093"
    assert logs[0]["action"] == "dropped_duplicate_row"
    assert "suffix variant" in logs[0]["reason"]


def test_conflicting_field_merge_fills_missing_value_and_keeps_first_seen_on_conflict():
    rows = [
        _row(2, "PO-10022", atrybuty_dodatkowe="wymaga suchego lodu przy transporcie"),
        _row(152, "PO-10022", atrybuty_dodatkowe=""),
    ]
    kept, logs = deduplicate_rows(rows)
    assert len(kept) == 1
    assert kept[0]["atrybuty_dodatkowe"] == "wymaga suchego lodu przy transporcie"
    assert logs[0]["action"] == "dropped_duplicate_row" or logs[0]["action"] == "merged_duplicate_row"


def test_distinct_catalog_numbers_are_not_merged():
    rows = [_row(2, "PO-10022"), _row(3, "PO-10029")]
    kept, logs = deduplicate_rows(rows)
    assert len(kept) == 2
    assert logs == []


def test_non_duplicate_rows_with_same_base_but_different_product_are_merged_with_conflict_logged():
    rows = [
        _row(1, "BI-10220", cena="2921,00"),
        _row(2, "BI-10220-1", cena="1500,00"),
    ]
    kept, logs = deduplicate_rows(rows)
    assert len(kept) == 1
    assert kept[0]["cena"] == "2921,00"
    assert logs[0]["detail"]["conflicts"]["cena"]["conflicting_value"] == "1500,00"
