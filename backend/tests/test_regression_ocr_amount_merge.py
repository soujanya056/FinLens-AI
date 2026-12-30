"""Separate OCR words must never be glued into one amount (Phase 3.2, Milestone A)."""

from decimal import Decimal

import pytest

from app.services.extraction import ocr_service as ocr
from app.services.extraction.normalizer import normalize_transactions

W = ocr.OCRWord
HEADER = [
    W("Date", 40, 40, 60, 20, 99),
    W("Description", 180, 40, 120, 20, 99),
    W("Debit", 620, 40, 80, 20, 99),
    W("Balance", 920, 40, 85, 20, 99),
]


def _cell(texts: tuple[str, ...], left: int, y: int, gap: int) -> list[ocr.OCRWord]:
    words = []
    for text in texts:
        width = 10 * len(text)
        words.append(W(text, left, y, width, 20, 99))
        left += width + gap
    return words


def _run(debit: tuple[str, ...], balance: tuple[str, ...] = ("900.00",), gap: int = 6):
    words = [
        *HEADER,
        W("2026-01-02", 40, 80, 100, 20, 99),
        W("Shop", 180, 80, 60, 20, 99),
        *_cell(debit, 590, 80, gap),
        *_cell(balance, 915, 80, gap),
    ]
    result = ocr.reconstruct_statement_from_words([(1, words)])
    normalized, warnings = normalize_transactions(result.rows)
    return result, normalized, [w.code for w in [*result.warnings, *warnings]]


@pytest.mark.parametrize(
    "debit",
    [("100", "200"), ("1", "200.00"), ("409", "100.00"), ("1", "234.56"), ("100 200",),
     ("1 234.56",), ("-100", "200")],
)
def test_separate_numbers_are_flagged_not_saved(debit: tuple[str, ...]) -> None:
    _, normalized, codes = _run(debit)
    assert normalized == []
    assert codes == ["ocr_ambiguous_amount"]


@pytest.mark.parametrize(
    ("debit", "amount"),
    [
        (("12345678.90",), "12345678.90"),
        (("1,00,000.00",), "100000.00"),
        (("1,", "234.56"), "1234.56"),
        (("1,234", ".56"), "1234.56"),
        (("-62.47",), "62.47"),
        (("-", "62.47"), "62.47"),
        (("62.47", "DR"), "62.47"),
        (("Rs.", "500.00"), "500.00"),
        (("₹", "1,00,000.00"), "100000.00"),
        (("C$", "10.00"), "10.00"),
        (("CAD", "1,250.00"), "1250.00"),
    ],
)
def test_valid_amounts_are_preserved(debit: tuple[str, ...], amount: str) -> None:
    _, normalized, codes = _run(debit)
    assert [t.amount for t in normalized] == [Decimal(amount)]
    assert codes == []


def test_fragments_far_apart_are_not_joined() -> None:
    _, normalized, codes = _run(("1,", "234.56"), gap=40)
    assert normalized == []
    assert codes == ["ocr_ambiguous_amount"]


def test_ambiguous_balance_is_left_empty_and_flagged() -> None:
    result, normalized, codes = _run(("10.00",), balance=("9", "900.00"))
    assert [(t.amount, t.balance) for t in normalized] == [(Decimal("10.00"), None)]
    assert result.closing_balance is None
    assert codes == ["ocr_ambiguous_balance"]
