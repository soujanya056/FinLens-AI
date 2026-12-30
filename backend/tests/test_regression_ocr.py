"""Regression tests for OCR amount recognition and engine fallback (Phase 3.2, Milestone A)."""

from pathlib import Path

import pytest

from app.services.extraction import ocr_service as ocr


@pytest.mark.parametrize(
    "token",
    ["-$62.47", "$-62.47", "62.47-", "C$10.00", "62.47DR", "$1,234.56", "1,00,000.00", "9685"],
)
def test_money_tokens_are_recognized(token: str) -> None:
    assert ocr._looks_like_money(token)


@pytest.mark.parametrize("token", ["A100", "x5", "INV100", "2003-10-14", "-", "Balance"])
def test_non_money_tokens_are_rejected(token: str) -> None:
    assert not ocr._looks_like_money(token)


def test_date_split_before_separator_is_rejoined() -> None:
    line = [
        ocr.OCRWord("2026", 40, 40, 50, 20, 99),
        ocr.OCRWord("-02-02", 94, 40, 70, 20, 99),
    ]
    assert [w.text for w in ocr._merge_split_date_tokens(line)] == ["2026-02-02"]


def _words(*rows: tuple[str, ...]) -> list[ocr.OCRWord]:
    xs = (40, 180, 620, 920)
    return [
        ocr.OCRWord(text, xs[c], 40 + 40 * r, 90, 20, 99)
        for r, row in enumerate(rows)
        for c, text in enumerate(row)
        if text
    ]


def _fake_engines(monkeypatch: pytest.MonkeyPatch, by_engine: dict[str, list[ocr.OCRWord]]) -> list[str]:
    calls: list[str] = []

    def fake_extract(_path, _pages, config):
        name = "tesseract" if config.engine in ("auto", "tesseract") else "rapidocr"
        calls.append(name)
        return [(1, by_engine[name])], name

    monkeypatch.setattr(ocr, "extract_ocr_words_for_pages", fake_extract)
    monkeypatch.setattr(ocr, "_rapidocr_available", lambda: True)
    return calls


GOOD = _words(("Date", "Description", "Debit", "Balance"), ("2026-01-02", "Shop", "10.00", "90.00"))


def test_auto_mode_falls_back_when_first_engine_finds_no_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _fake_engines(monkeypatch, {"tesseract": [], "rapidocr": GOOD})
    result = ocr.extract_transactions_with_ocr(Path("x.pdf"), [0], ocr.OCRConfig())
    assert calls == ["tesseract", "rapidocr"]
    assert result.engine_used == "rapidocr" and len(result.rows) == 1


def test_explicit_engine_does_not_fall_back(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _fake_engines(monkeypatch, {"tesseract": [], "rapidocr": GOOD})
    with pytest.raises(ocr.OCRProcessingError):
        ocr.extract_transactions_with_ocr(Path("x.pdf"), [0], ocr.OCRConfig(engine="tesseract"))
    assert calls == ["tesseract"]
