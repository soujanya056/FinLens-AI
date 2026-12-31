"""Regression tests for monetary parsing (Phase 3.2, Milestone A)."""

from decimal import Decimal

import pytest

from app.services.extraction.base_parser import RawTransactionRow
from app.services.extraction.normalizer import normalize_transactions, parse_decimal_amount
from app.services.extraction.pdf_parser import _extract_rows_from_text


@pytest.mark.parametrize(
    ("raw", "value", "marker", "currency"),
    [
        # "Rs." was read as a decimal point: Rs. 500 became 0.50
        ("Rs. 500", "500.00", None, "INR"),
        ("Rs.45", "45.00", None, "INR"),
        ("Rs. 1,250.00", "1250.00", None, "INR"),
        ("Rs. 500/-", "500.00", None, "INR"),
        ("INR 1,00,000.00", "100000.00", None, "INR"),
        ("₹1,00,000", "100000.00", None, "INR"),
        # Dollar amounts were rejected
        ("$10", "10.00", None, "XXX"),
        ("$1,234.56", "1234.56", None, "XXX"),
        ("-$62.47", "-62.47", None, "XXX"),
        ("$-62.47", "-62.47", None, "XXX"),
        ("C$100.00", "100.00", None, "CAD"),
        ("CA$100.00", "100.00", None, "CAD"),
        ("100.00 CAD", "100.00", None, "CAD"),
        ("US$100.00", "100.00", None, "USD"),
        ("USD 100.00", "100.00", None, "USD"),
        # Markers and signs
        ("100.00Dr", "100.00", "debit", None),
        ("100.00CR", "100.00", "credit", None),
        ("100.00 Cr.", "100.00", "credit", None),
        ("100.00-", "-100.00", None, None),
        ("−100.00", "-100.00", None, None),
        ("(42.10)", "-42.10", None, None),
        ("1 234.56", "1234.56", None, None),
        (".50", "0.50", None, None),
        ("100.", "100.00", None, None),
    ],
)
def test_supported_amounts(raw: str, value: str, marker: str | None, currency: str | None) -> None:
    assert parse_decimal_amount(raw) == (Decimal(value), marker, currency)


@pytest.mark.parametrize(
    "raw",
    [
        "1.234,56",  # was read as 1.23
        "100,50",  # was read as 10050
        "12,34.5",  # broken digit grouping
        "1,000.005",  # more than two decimals was silently rounded
        "1.234",
        "1e5",
        "100 200",  # two numbers were glued together
        "-100.00-",
        "CHF 100.00",  # unsupported currency must not become USD
        "AED 100.00",
        "A100",
    ],
)
def test_ambiguous_or_unsupported_amounts_are_flagged(raw: str) -> None:
    value, _, _ = parse_decimal_amount(raw)
    assert value is not None and value.is_nan()


def test_bare_dollar_sign_never_becomes_inr_or_usd() -> None:
    rows = [RawTransactionRow(1, raw_date="15/01/2026", raw_description="X", raw_debit="$10.00")]
    normalized, warnings = normalize_transactions(rows)
    assert [(t.amount, t.currency) for t in normalized] == [(Decimal("10.00"), "XXX")]
    assert [w.code for w in warnings] == ["ambiguous_currency"]


def test_negative_amount_marked_credit_is_flagged() -> None:
    rows = [RawTransactionRow(1, raw_date="15/01/2026", raw_description="X", raw_amount="-50.00", raw_type="CR")]
    normalized, warnings = normalize_transactions(rows)
    assert normalized == []
    assert [w.code for w in warnings] == ["conflicting_transaction_direction"]


def test_type_column_with_trailing_period() -> None:
    rows = [RawTransactionRow(1, raw_date="15/01/2026", raw_description="X", raw_amount="50.00", raw_type="Dr.")]
    normalized, _ = normalize_transactions(rows)
    assert [t.transaction_type for t in normalized] == ["debit"]


def test_text_pdf_line_keeps_large_ungrouped_amounts() -> None:
    rows = _extract_rows_from_text([(1, "15/01/2026 RENT 1234.56 98765.43")])
    assert [(r.raw_description, r.raw_amount, r.raw_balance) for r in rows] == [
        ("RENT", "1234.56", "98765.43")
    ]
