"""Shared column header detection and alias mapping utilities."""

from collections.abc import Sequence
import re
from typing import Any

from app.services.extraction.base_parser import RawTransactionRow

HEADER_ALIASES: dict[str, tuple[str, ...]] = {
    "date": (
        "transaction date",
        "txn date",
        "trans date",
        "posting date",
        "value date",
        "date",
    ),
    "description": (
        "transaction details",
        "transaction narration",
        "description",
        "narration",
        "particulars",
        "details",
        "remarks",
        "memo",
    ),
    "debit": (
        "withdrawal amt",
        "withdrawal amount",
        "withdrawals",
        "withdrawal",
        "debit amount",
        "debit amt",
        "paid out",
        "debit",
        "dr amount",
        "dr amt",
        "dr",
    ),
    "credit": (
        "deposit amt",
        "deposit amount",
        "deposits",
        "deposit",
        "credit amount",
        "credit amt",
        "paid in",
        "credit",
        "cr amount",
        "cr amt",
        "cr",
    ),
    "amount": (
        "transaction amount",
        "txn amount",
        "amount",
        "amt",
    ),
    "balance": (
        "closing balance",
        "running balance",
        "available balance",
        "balance",
        "bal",
    ),
    "reference": (
        "transaction id",
        "txn id",
        "reference number",
        "reference no",
        "chq ref no",
        "chq ref",
        "cheque no",
        "ref number",
        "ref no",
        "reference",
        "utr",
        "ref",
    ),
    "currency": ("currency", "ccy", "curr"),
    "type": ("transaction type", "txn type", "dr cr", "cr dr", "type"),
}


def normalize_header_text(value: Any) -> str:
    """Clean a header cell value for alias matching."""
    if value is None:
        return ""
    text = str(value).strip().lower()
    text = text.replace("(inr)", "").replace("(usd)", "").replace("(eur)", "")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def detect_column_mapping(row: Sequence[Any]) -> dict[str, int]:
    """Map canonical field names to column indices for a candidate header row."""
    mapping: dict[str, int] = {}
    used_indices: set[int] = set()

    normalized_cells = [normalize_header_text(cell) for cell in row]

    # Exact alias match first
    for field_name, aliases in HEADER_ALIASES.items():
        for alias in aliases:
            for idx, cell in enumerate(normalized_cells):
                if idx in used_indices or not cell:
                    continue
                if cell == alias:
                    mapping[field_name] = idx
                    used_indices.add(idx)
                    break
            if field_name in mapping:
                break

    # Safe substring fallback for descriptive headers like "Withdrawal Amt (Rs.)"
    for field_name, aliases in HEADER_ALIASES.items():
        if field_name in mapping:
            continue
        for alias in aliases:
            if len(alias) < 4:
                continue
            for idx, cell in enumerate(normalized_cells):
                if idx in used_indices or not cell:
                    continue
                if re.search(rf"\b{re.escape(alias)}\b", cell):
                    mapping[field_name] = idx
                    used_indices.add(idx)
                    break
            if field_name in mapping:
                break

    return mapping


def is_valid_header_mapping(mapping: dict[str, int]) -> bool:
    """Require date, description, and at least one monetary column."""
    has_date = "date" in mapping
    has_desc = "description" in mapping
    has_money = "debit" in mapping or "credit" in mapping or "amount" in mapping
    return has_date and has_desc and has_money


def find_header_row(
    rows: Sequence[Sequence[Any]],
    max_scan_rows: int = 30,
) -> tuple[int, dict[str, int]] | None:
    """Scan top rows to locate the best-matching transaction header row."""
    best_idx = -1
    best_mapping: dict[str, int] = {}

    for idx, row in enumerate(rows[:max_scan_rows]):
        if not row or all(cell is None or str(cell).strip() == "" for cell in row):
            continue
        mapping = detect_column_mapping(row)
        if is_valid_header_mapping(mapping) and len(mapping) > len(best_mapping):
            best_idx = idx
            best_mapping = mapping

    if best_idx < 0:
        return None
    return best_idx, best_mapping


def is_row_empty(row: Sequence[Any]) -> bool:
    """Return True if all cells in a row are None or blank whitespace."""
    return all(cell is None or str(cell).strip() == "" for cell in row)


def row_to_raw_transaction(
    row: Sequence[Any],
    mapping: dict[str, int],
    row_number: int,
) -> RawTransactionRow:
    """Convert a positional row sequence into a RawTransactionRow using column mapping."""

    def get_value(field_name: str) -> Any:
        col_idx = mapping.get(field_name)
        if col_idx is None or col_idx >= len(row):
            return None
        return row[col_idx]

    return RawTransactionRow(
        row_number=row_number,
        raw_date=get_value("date"),
        raw_description=get_value("description"),
        raw_reference=get_value("reference"),
        raw_debit=get_value("debit"),
        raw_credit=get_value("credit"),
        raw_amount=get_value("amount"),
        raw_balance=get_value("balance"),
        raw_currency=get_value("currency"),
        raw_type=get_value("type"),
    )
