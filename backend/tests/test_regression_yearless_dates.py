"""Regression tests: year-less OCR dates, statement periods and engine selection."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.services.extraction import ocr_service as ocr
from app.services.extraction.normalizer import normalize_transactions

PERIOD = "Statement Period: 06/01/2022 to 06/30/2022"
OPENING = "34,572.23"
CLOSING = "Balance on June 30: $37,511.46"

# (date, description, withdrawal, deposit, balance): same figures as the reported statement
ROWS = [
    ("06/01", "Rent Bill", "670.00", "", "33,902.23"),
    ("06/03", "Check 3456", "", "740.00", "34,642.23"),
    ("06/08", "Electric Bill", "347.85", "", "34,294.38"),
    ("06/13", "Phone Bill", "75.45", "", "34,218.93"),
    ("06/15", "Deposit", "", "7,245.00", "41,463.93"),
    ("06/18", "Tools Purchase", "339.96", "", "41,123.97"),
    ("06/24", "Deposit", "", "3,255.00", "44,378.97"),
    ("06/25", "Internet Bill", "88.88", "", "44,290.09"),
    ("06/28", "Check 0231", "", "935.00", "45,225.09"),
    ("06/29", "Payroll Run", "6,493.65", "", "38,731.44"),
    ("06/30", "Equipment", "1,234.98", "", "37,496.46"),
    ("06/30", "Interest Earned", "", "18.75", "37,515.21"),
    ("06/30", "Withholding Tax", "3.75", "", "37,511.46"),
]


def _word(text: str, left: float, top: float) -> ocr.OCRWord:
    return ocr.OCRWord(text, left, top, 10 * len(text), 20, 99)


def _right(text: str, right: float, top: float) -> ocr.OCRWord:
    return _word(text, right - 10 * len(text), top)


def _statement(rows=ROWS, period=PERIOD, opening=OPENING, closing=CLOSING) -> list[ocr.OCRWord]:
    """Centred DESCRIPTION header over left-aligned text, as on the reported statement."""
    words = [_word(t, 40, y) for t, y in ((period, 40), (closing, 80)) if t]
    words += [_word("DATE", 40, 140), _word("DESCRIPTION", 300, 140)]
    words += [_right("WITHDRAWAL", 690, 140), _right("DEPOSIT", 830, 140), _right("BALANCE", 990, 140)]
    top = 180
    if opening:
        words += [_word("Previous Balance", 120, top), _right(opening, 990, top)]
    for day, description, debit, credit, balance in rows:
        top += 40
        words += [_word(day, 40, top), _word(description, 120, top)]
        words += [_right(t, r, top) for t, r in ((debit, 690), (credit, 830), (balance, 990)) if t]
    return words


def _extract(**kwargs):
    result = ocr.reconstruct_statement_from_words([(1, _statement(**kwargs))])
    transactions, warnings = normalize_transactions(result.rows)
    return result, transactions, {w.code for w in [*result.warnings, *warnings]}


def _row(day: str, amount: str = "10.00", balance: str = "90.00"):
    return (day, "Shop", amount, "", balance)


def _dates(rows, period) -> list[date]:
    _, transactions, _ = _extract(rows=rows, period=period, opening="", closing="")
    return [t.transaction_date for t in transactions]


def test_date_and_description_are_separated() -> None:
    result, _, _ = _extract()
    assert [r.raw_description for r in result.rows] == [r[1] for r in ROWS]
    assert not any(" " in r.raw_date for r in result.rows)


def test_date_merged_with_description_in_one_box_is_separated() -> None:
    words = _statement(rows=[])
    words += [_word("06/01 Rent Bill", 40, 260), _right("670.00", 690, 260), _right("33,902.23", 990, 260)]
    row = ocr.reconstruct_statement_from_words([(1, words)]).rows[0]
    assert row.raw_description == "Rent Bill"


def test_thirteen_rows_get_year_from_period() -> None:
    result, transactions, codes = _extract()
    signed = [t.credit if t.credit else -t.debit for t in transactions]
    assert [t.transaction_date for t in transactions] == [
        date(2022, 6, int(r[0][3:])) for r in ROWS
    ]
    assert signed == [
        Decimal((r[3] or "-" + r[2]).replace(",", "")) for r in ROWS
    ]
    assert [t.balance for t in transactions] == [Decimal(r[4].replace(",", "")) for r in ROWS]
    assert result.opening_balance == Decimal("34572.23")
    assert result.closing_balance == Decimal("37511.46")
    assert codes == {"month_first_date_order"}


def test_period_without_spaces_is_read() -> None:
    _, transactions, _ = _extract(period="StatementPeriod:06/01/2022to06/30/2022")
    assert len(transactions) == 13


@pytest.mark.parametrize(
    "period",
    [
        "Statement Period: 15/12/2025 to 14/01/2026",
        "Statement Period: 12/15/2025 to 01/14/2026",
        "Statement Period: 15 Dec 2025 - 14 Jan 2026",
    ],
)
def test_december_to_january(period: str) -> None:
    us = period.startswith("Statement Period: 12/")
    days = ("12/20", "01/05") if us else ("20/12", "05/01")
    assert _dates([_row(d) for d in days], period) == [date(2025, 12, 20), date(2026, 1, 5)]


def test_textual_dates_without_year() -> None:
    assert _dates([_row("20 Dec"), _row("Jan 5")], "Statement Period: 15 Dec 2025 to 14 Jan 2026") == [
        date(2025, 12, 20),
        date(2026, 1, 5),
    ]


@pytest.mark.parametrize(
    ("period", "code"),
    [
        ("", "missing_statement_period"),
        ("Statement Period: 06/30/2022 to 06/01/2022", "invalid_statement_period"),
        ("Statement Period: 31/02/2022 to 30/06/2022", "invalid_statement_period"),
        ("Statement Period: 01/01/2020 to 30/06/2022", "invalid_statement_period"),
        ("Statement Period: June 2022", "invalid_statement_period"),
    ],
)
def test_no_year_is_guessed_without_a_usable_period(period: str, code: str) -> None:
    _, transactions, codes = _extract(period=period)
    assert transactions == [] and code in codes


def test_conflicting_periods_are_not_used() -> None:
    words = _statement() + [_word("Statement Period: 07/01/2023 to 07/31/2023", 40, 900)]
    rows = ocr.reconstruct_statement_from_words([(1, words)]).rows
    transactions, warnings = normalize_transactions(rows)
    assert transactions == [] and "invalid_statement_period" in {w.code for w in warnings}


def test_ambiguous_period_and_dates_default_to_day_month_with_warning() -> None:
    _, transactions, codes = _extract(
        rows=[_row("02/03")], period="Statement Period: 01/01/2022 to 12/11/2022",
        opening="", closing="",
    )
    assert [t.transaction_date for t in transactions] == [date(2022, 3, 2)]
    assert "ambiguous_date_order" in codes


def test_out_of_period_row_is_flagged_and_others_kept() -> None:
    rows = [*ROWS[:2], ("07/09", "Stray", "1.00", "", "34,641.23")]
    _, transactions, codes = _extract(rows=rows)
    assert len(transactions) == 2 and "date_outside_statement_period" in codes


def test_dates_with_years_are_unchanged_without_a_period() -> None:
    assert _dates([_row("2026-01-02")], "") == [date(2026, 1, 2)]


def _engines(monkeypatch, tesseract: list, rapidocr: list) -> list[str]:
    calls: list[str] = []
    words = {"tesseract": tesseract, "rapidocr": rapidocr}

    def fake(_path, _pages, config):
        name = "rapidocr" if config.engine == "rapidocr" else "tesseract"
        calls.append(name)
        return [(1, words[name])], name

    monkeypatch.setattr(ocr, "extract_ocr_words_for_pages", fake)
    monkeypatch.setattr(ocr, "_rapidocr_available", lambda: True)
    return calls


def _run() -> ocr.OCRTableResult:
    return ocr.extract_transactions_with_ocr(Path("x.pdf"), [0], ocr.OCRConfig())


def _misread() -> list:
    rows = list(ROWS)
    rows[8] = ("06/28", "Check 0231", "", "995.00", "45,225.09")
    return rows


def _flags(result) -> set[str]:
    return {w.code for w in result.warnings} & {
        "ocr_reconciliation_failed",
        "ocr_reconciliation_unavailable",
    }


def test_engine_that_reconciles_is_chosen(monkeypatch) -> None:
    _engines(monkeypatch, _statement(rows=_misread()), _statement())
    result = _run()
    assert result.engine_used == "rapidocr" and not _flags(result)


def test_reconciling_first_engine_skips_the_second(monkeypatch) -> None:
    calls = _engines(monkeypatch, _statement(), _statement())
    assert _run().engine_used == "tesseract" and calls == ["tesseract"]


def test_missing_trailing_rows_do_not_count_as_reconciled(monkeypatch) -> None:
    _engines(monkeypatch, _statement(rows=ROWS[:10]), _statement())
    assert len(_run().rows) == 13


def test_more_complete_result_wins_without_a_printed_closing_balance(monkeypatch) -> None:
    _engines(monkeypatch, _statement(rows=ROWS[:10], closing=""), _statement(closing=""))
    assert len(_run().rows) == 13


def test_neither_engine_reconciles_is_flagged_and_amounts_unchanged(monkeypatch) -> None:
    _engines(monkeypatch, _statement(rows=_misread()), _statement(rows=_misread()))
    result = _run()
    assert _flags(result) == {"ocr_reconciliation_failed"}
    assert result.rows[8].raw_credit == "995.00"
    assert result.closing_balance == Decimal("37511.46")


def test_no_opening_balance_is_flagged_as_unverified(monkeypatch) -> None:
    _engines(monkeypatch, _statement(opening=""), _statement(opening=""))
    assert _flags(_run()) == {"ocr_reconciliation_unavailable"}


@pytest.mark.parametrize("parts", [("02", "Jan", "2026"), ("Jan", "02,", "2026"), ("02", "January", "2026")])
def test_full_date_in_several_words_is_not_cut(parts: tuple[str, ...]) -> None:
    words = _statement(rows=[])
    words += [_word(part, 40 + 30 * i, 260) for i, part in enumerate(parts)]
    words += [_word("Shop", 330, 260), _right("10.00", 690, 260), _right("90.00", 990, 260)]
    row = ocr.reconstruct_statement_from_words([(1, words)]).rows[0]
    assert (row.raw_date, row.raw_description) == (" ".join(parts), "Shop")


def test_long_month_date_beside_description_keeps_its_year() -> None:
    words = _statement(rows=[])
    words += [_word(part, 40 + 20 * i, 260) for i, part in enumerate(("02", "January", "2026", "Shop"))]
    words += [_right("10.00", 690, 260), _right("90.00", 990, 260)]
    row = ocr.reconstruct_statement_from_words([(1, words)]).rows[0]
    assert (row.raw_date, row.raw_description) == ("02 January 2026", "Shop")
