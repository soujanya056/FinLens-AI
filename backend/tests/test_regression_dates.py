"""Regression tests for statement-level date interpretation (Phase 3.2, Milestone A).

DD/MM is the default. MM/DD needs two or more distinct unambiguous dates, no
day-first date, and rows in date order.
"""

from datetime import date

from app.services.extraction.base_parser import RawTransactionRow
from app.services.extraction.normalizer import normalize_transactions, parse_transaction_date
from app.services.extraction.ocr_service import _looks_like_date


def _run(*dates: str):
    rows = [
        RawTransactionRow(i, raw_date=d, raw_description=f"ROW {i}", raw_debit="10.00")
        for i, d in enumerate(dates, start=1)
    ]
    normalized, warnings = normalize_transactions(rows)
    return [t.transaction_date for t in normalized], [(w.code, w.row_number) for w in warnings]


def _d(month: int, day: int) -> date:
    return date(2026, month, day)


# Indian DD/MM
def test_indian_dates_with_proof_need_no_warning() -> None:
    assert _run("01/02/2026", "15/02/2026") == ([_d(2, 1), _d(2, 15)], [])


# US MM/DD
def test_two_unambiguous_dates_in_order_select_month_first_with_warning() -> None:
    assert _run("01/02/2026", "01/15/2026", "01/28/2026") == (
        [_d(1, 2), _d(1, 15), _d(1, 28)],
        [("month_first_date_order", None)],
    )


def test_newest_first_us_statement_is_in_order_too() -> None:
    dates, codes = _run("01/28/2026", "01/15/2026", "01/02/2026")
    assert dates == [_d(1, 28), _d(1, 15), _d(1, 2)]
    assert codes == [("month_first_date_order", None)]


# Ambiguous
def test_fully_ambiguous_statement_is_read_day_first_and_flagged() -> None:
    assert _run("03/04/2026", "05/04/2026") == (
        [_d(4, 3), _d(4, 5)],
        [("ambiguous_date_order", None)],
    )


def test_identical_day_and_month_is_not_ambiguous() -> None:
    assert _run("03/03/2026")[1] == []


# Isolated contradictory dates
def test_one_odd_date_does_not_flip_the_statement() -> None:
    assert _run("01/02/2026", "05/02/2026", "02/15/2026") == (
        [_d(2, 1), _d(2, 5)],
        [("ambiguous_date_order", None), ("conflicting_date_order", 3)],
    )


def test_repeated_single_month_first_date_is_not_two_proofs() -> None:
    dates, codes = _run("01/02/2026", "02/15/2026", "02/15/2026")
    assert dates == [_d(2, 1)]
    assert codes == [
        ("ambiguous_date_order", None),
        ("conflicting_date_order", 2),
        ("conflicting_date_order", 3),
    ]


def test_month_first_evidence_out_of_order_is_rejected() -> None:
    dates, codes = _run("01/28/2026", "05/02/2026", "01/15/2026", "07/02/2026")
    assert dates == [_d(2, 5), _d(2, 7)]
    assert codes == [
        ("ambiguous_date_order", None),
        ("conflicting_date_order", 1),
        ("conflicting_date_order", 3),
    ]


# Mixed formats
def test_mixed_orders_skip_only_the_contradicting_rows() -> None:
    assert _run("25/01/2026", "01/25/2026", "01/26/2026", "03/04/2026") == (
        [_d(1, 25), _d(4, 3)],
        [
            ("ambiguous_date_order", None),
            ("conflicting_date_order", 2),
            ("conflicting_date_order", 3),
        ],
    )


def test_iso_and_named_dates_mixed_with_day_first() -> None:
    assert _run("2026-02-01", "15/02/2026", "16 Feb 2026") == (
        [_d(2, 1), _d(2, 15), _d(2, 16)],
        [],
    )


def test_impossible_date_is_not_evidence_of_either_order() -> None:
    dates, codes = _run("02/30/2026", "01/02/2026")
    assert dates == [_d(2, 1)]
    assert codes == [("ambiguous_date_order", None), ("invalid_date", 1)]


def test_month_name_first_and_implausible_years() -> None:
    assert parse_transaction_date("Jan 5, 2026") == date(2026, 1, 5)
    assert parse_transaction_date("15/01/0026") is None


def test_ocr_accepts_month_first_dates() -> None:
    assert _looks_like_date("04/13/2026")
