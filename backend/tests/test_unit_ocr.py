"""Unit tests for local OCR service, coordinate reconstruction, and mixed PDFs.

All fixtures in this module are synthetically generated at test runtime.
"""

from decimal import Decimal
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
import pymupdf
import pytest

from app.services.extraction.base_parser import (
    OCREngineUnavailableError,
    OCRProcessingError,
    RawTransactionRow,
)
from app.services.extraction.normalizer import normalize_transactions
from app.services.extraction.ocr_service import (
    OCRConfig,
    OCRWord,
    reconstruct_statement_from_words,
    resolve_ocr_engine,
)
from app.services.extraction.pdf_parser import (
    PDFStatementParser,
    _check_running_balance_reconciliation,
)
from tests.fixtures_helper import build_synthetic_table_pdf


def _render_statement_image(rows: list[tuple[str, str, str, str, str, str]]) -> bytes:
    """Render a crisp synthetic bank statement table image (PNG bytes)."""
    width, height = 1600, 120 + len(rows) * 58
    img = Image.new("RGB", (width, height), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    try:
        font = ImageFont.truetype("arial.ttf", 26)
        header_font = ImageFont.truetype("arialbd.ttf", 26)
    except OSError:
        # Pillow's bundled scalable font, so results do not depend on installed fonts.
        font = ImageFont.load_default(size=26)
        header_font = font

    col_xs = [40, 260, 820, 990, 1180, 1380]
    headers = ("Date", "Description", "Ref.", "Withdrawals", "Deposits", "Balance")

    draw.rectangle([20, 30, width - 20, 82], fill=(240, 240, 245))
    for x, text in zip(col_xs, headers, strict=True):
        draw.text((x, 42), text, fill=(0, 0, 0), font=header_font)

    y = 100
    for row in rows:
        for x, text in zip(col_xs, row, strict=True):
            if text:
                draw.text((x, y), text, fill=(0, 0, 0), font=font)
        y += 56

    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _create_image_pdf(path: Path, page_images: list[bytes]) -> Path:
    """Embed one or more PNG images as image-only PDF pages preserving aspect ratio."""
    doc = pymupdf.open()
    try:
        for png_bytes in page_images:
            page = doc.new_page(width=612, height=792)
            page.insert_image(
                pymupdf.Rect(18, 40, 594, 480),
                stream=png_bytes,
                keep_proportion=True,
            )
        doc.save(str(path))
    finally:
        doc.close()
    return path


def test_missing_tesseract_raises_actionable_error() -> None:
    cfg = OCRConfig(
        enabled=True,
        engine="tesseract",
        tesseract_cmd="definitely_missing_tesseract_binary_xyz",
    )
    with pytest.raises(OCREngineUnavailableError, match="Tesseract"):
        resolve_ocr_engine(cfg)


def test_disabled_ocr_raises_unavailable_error() -> None:
    cfg = OCRConfig(enabled=False)
    with pytest.raises(OCREngineUnavailableError, match="disabled"):
        resolve_ocr_engine(cfg)


def test_reconstruct_handles_multiline_description_and_low_confidence() -> None:
    words = [
        # Header row
        OCRWord("Date", 40, 40, 60, 20, 99),
        OCRWord("Description", 180, 40, 120, 20, 99),
        OCRWord("Ref.", 520, 40, 45, 20, 99),
        OCRWord("Withdrawals", 620, 40, 120, 20, 99),
        OCRWord("Deposits", 780, 40, 90, 20, 99),
        OCRWord("Balance", 920, 40, 85, 20, 99),
        # Opening balance (must NOT become a transaction)
        OCRWord("2026-01-01", 40, 80, 100, 20, 99),
        OCRWord("Previous balance", 180, 80, 180, 20, 99),
        OCRWord("100.00", 930, 80, 70, 20, 99),
        # Transaction 1 (low confidence amount)
        OCRWord("2026-01-02", 40, 120, 100, 20, 98),
        OCRWord("Online Purchase", 180, 120, 160, 20, 95),
        OCRWord("1234", 520, 120, 50, 20, 95),
        OCRWord("45.50", 660, 120, 60, 20, 48),  # low confidence!
        OCRWord("54.50", 935, 120, 65, 20, 96),
        # Continuation description line
        OCRWord("Store Location Branch 7", 180, 148, 220, 20, 92),
    ]

    result = reconstruct_statement_from_words(
        [(1, words)],
        low_confidence_threshold=70,
        engine_used="unit_test",
    )

    assert result.opening_balance == Decimal("100.00")
    assert result.closing_balance == Decimal("54.50")
    assert len(result.rows) == 1
    assert "Online Purchase Store Location Branch 7" in str(result.rows[0].raw_description)
    assert result.rows[0].raw_reference == "1234"
    assert result.rows[0].raw_debit == "45.50"
    assert result.low_confidence_rows == 1
    assert any(w.code == "low_ocr_confidence" for w in result.warnings)


def test_running_balance_reconciliation_flags_mismatch() -> None:
    rows = [
        RawTransactionRow(1, raw_date="2026-01-01", raw_description="A", raw_debit="10.00", raw_balance="90.00"),
        RawTransactionRow(2, raw_date="2026-01-02", raw_description="B", raw_debit="20.00", raw_balance="50.00"),  # wrong!
    ]
    warnings = _check_running_balance_reconciliation(rows, Decimal("100.00"))
    assert len(warnings) == 1
    assert warnings[0].code == "ocr_balance_mismatch"


def test_scanned_and_multipage_pdf_ocr_extraction(tmp_path: Path) -> None:
    page1 = _render_statement_image(
        [
            ("2026-02-01", "Previous balance", "", "", "", "100.00"),
            ("2026-02-02", "Payroll Deposit", "", "", "500.00", "600.00"),
            ("2026-02-03", "Web Bill Payment", "9001", "150.00", "", "450.00"),
        ]
    )
    page2 = _render_statement_image(
        [
            ("2026-02-04", "ATM Withdrawal", "9002", "50.00", "", "400.00"),
            ("2026-02-05", "Interac Refund", "9003", "", "25.00", "425.00"),
        ]
    )
    pdf_path = _create_image_pdf(tmp_path / "multipage_scanned.pdf", [page1, page2])

    parsed = PDFStatementParser(OCRConfig(dpi=200)).parse(pdf_path)
    assert parsed.metadata["extraction_mode"] == "ocr"
    assert parsed.metadata["ocr_pages"] == [1, 2]
    assert parsed.metadata["opening_balance"] == Decimal("100.00")
    assert parsed.metadata["closing_balance"] == Decimal("425.00")
    assert len(parsed.rows) == 4

    normalized, norm_warnings = normalize_transactions(parsed.rows)
    assert norm_warnings == []
    assert [t.transaction_type for t in normalized] == ["credit", "debit", "debit", "credit"]
    assert [t.amount for t in normalized] == [
        Decimal("500.00"),
        Decimal("150.00"),
        Decimal("50.00"),
        Decimal("25.00"),
    ]


def test_mixed_text_and_scanned_pdf_extraction(tmp_path: Path) -> None:
    text_pdf_bytes = build_synthetic_table_pdf(
        pages=[
            [
                ["Date", "Description", "Debit", "Credit", "Balance"],
                ["2026-03-01", "TEXT PAGE SALARY", "", "1000.00", "1000.00"],
            ]
        ]
    )
    scanned_img = _render_statement_image(
        [
            ("2026-03-02", "SCANNED ATM WDL", "77", "200.00", "", "800.00"),
        ]
    )

    mixed_path = tmp_path / "mixed.pdf"
    doc = pymupdf.open(stream=text_pdf_bytes, filetype="pdf")
    try:
        scanned_page = doc.new_page(width=612, height=792)
        scanned_page.insert_image(pymupdf.Rect(18, 40, 594, 480), stream=scanned_img)
        doc.save(str(mixed_path))
    finally:
        doc.close()

    parsed = PDFStatementParser(OCRConfig(dpi=200)).parse(mixed_path)
    assert parsed.metadata["extraction_mode"] == "mixed"
    assert parsed.metadata["text_pages"] == [1]
    assert parsed.metadata["ocr_pages"] == [2]
    assert len(parsed.rows) == 2

    normalized, norm_warnings = normalize_transactions(parsed.rows)
    assert norm_warnings == []
    assert normalized[0].transaction_type == "credit"
    assert normalized[1].transaction_type == "debit"


def test_blank_image_pdf_raises_ocr_processing_error(tmp_path: Path) -> None:
    blank_img = BytesIO()
    Image.new("RGB", (400, 400), color=(255, 255, 255)).save(blank_img, format="PNG")
    pdf_path = _create_image_pdf(tmp_path / "blank.pdf", [blank_img.getvalue()])
    with pytest.raises(OCRProcessingError):
        PDFStatementParser(OCRConfig(dpi=150)).parse(pdf_path)
