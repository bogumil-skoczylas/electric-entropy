"""Duplicate / near-duplicate catalog number resolution.

Operates on raw row dicts straight out of `csv.DictReader`, each augmented with a
normalized `catalog_number` and its original `line_no` (1-based, header excluded).
Every merge/drop decision is returned as a log entry instead of applied silently, so
the ingestion script can persist it to the `ingestion_log` table for auditability.
"""

from collections import defaultdict

from app.parsing import catalog_number_base

# Fields compared to decide whether two rows describe the "same" product. Comparing
# the raw strings (rather than parsed values) keeps this robust to parsing changes.
COMPARABLE_FIELDS = ["nazwa", "producent", "kategoria", "opakowanie", "cena", "atrybuty_dodatkowe"]


def _rows_equal(a: dict, b: dict) -> bool:
    return all(a.get(field) == b.get(field) for field in COMPARABLE_FIELDS)


def group_rows_by_base_catalog_number(rows: list[dict]) -> dict[str, list[dict]]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        groups[catalog_number_base(row["catalog_number"])].append(row)
    return groups


def merge_duplicate_group(group_key: str, rows: list[dict]) -> tuple[dict, list[dict]]:
    """Collapse all rows sharing a base catalog number into one kept row + logs."""
    rows = sorted(rows, key=lambda r: r["line_no"])
    kept = dict(rows[0])
    logs: list[dict] = []

    for other in rows[1:]:
        if _rows_equal(kept, other):
            reason = (
                f"Line {other['line_no']} (catalog number {other['catalog_number']}) is an exact "
                f"duplicate of the row kept from line {kept['line_no']}"
                + (f", a suffix variant of base {group_key}" if other["catalog_number"] != group_key else "")
                + "; dropped."
            )
            logs.append(
                {
                    "action": "dropped_duplicate_row",
                    "detail": {"kept_line": kept["line_no"], "dropped_line": other["line_no"]},
                    "reason": reason,
                }
            )
            continue

        conflicts = {}
        for field in COMPARABLE_FIELDS:
            kv, ov = kept.get(field), other.get(field)
            if (kv is None or kv == "") and ov not in (None, ""):
                kept[field] = ov
            elif kv not in (None, "") and ov not in (None, "") and kv != ov:
                conflicts[field] = {"kept": kv, "conflicting_value": ov}

        reason = (
            f"Line {other['line_no']} shares base catalog number {group_key} with the row kept "
            f"from line {kept['line_no']}"
        )
        if other["catalog_number"] != group_key:
            reason += f" (suffix variant {other['catalog_number']})"
        reason += (
            f"; conflicting field(s) {sorted(conflicts)} resolved by keeping the first-seen value."
            if conflicts
            else "; filled missing field(s) from the duplicate row."
        )
        logs.append(
            {
                "action": "merged_duplicate_row",
                "detail": {
                    "kept_line": kept["line_no"],
                    "dropped_line": other["line_no"],
                    "conflicts": conflicts,
                },
                "reason": reason,
            }
        )

    kept["catalog_number"] = group_key
    for log in logs:
        log["catalog_number"] = group_key
    return kept, logs


def deduplicate_rows(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """Return (kept_rows, log_entries) after resolving all duplicate catalog numbers."""
    kept_rows = []
    all_logs = []
    for group_key, group_rows in group_rows_by_base_catalog_number(rows).items():
        kept, logs = merge_duplicate_group(group_key, group_rows)
        kept_rows.append(kept)
        all_logs.extend(logs)
    return kept_rows, all_logs
