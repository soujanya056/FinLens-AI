"""Regression against the actual uploaded trans1.pdf (skipped when the file is absent)."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.services.extraction import ocr_service as ocr
from app.services.extraction.normalizer import normalize_transactions
from app.services.extraction.pdf_parser import PDFStatementParser

PDF = Path(__file__).resolve().parents[2] / "uploads" / "trans1.pdf"
SIGNED = (
    "-670.00 740.00 -347.85 -75.45 7245.00 -339.96 3255.00 -88.88 935.00 "
    "-6493.65 -1234.98 18.75 -3.75"
)
DAYS = (1, 3, 8, 13, 15, 18, 24, 25, 28, 29, 30, 30, 30)


@pytest.mark.skipif(not PDF.exists(), reason="trans1.pdf not present in uploads/.")
@pytest.mark.parametrize("engine", ["auto", "rapidocr"])
def test_actual_trans1_pdf(engine: str) -> None:
    pytest.importorskip("rapidocr_onnxruntime")
    result = PDFStatementParser(ocr.OCRConfig(engine=engine)).parse(PDF)
    transactions, warnings = normalize_transactions(result.rows)

    assert [t.transaction_date for t in transactions] == [date(2022, 6, d) for d in DAYS]
    assert [t.credit if t.credit else -t.debit for t in transactions] == [
        Decimal(v) for v in SIGNED.split()
    ]
    running = result.metadata["opening_balance"]
    for t in transactions:
        running += t.credit if t.credit else -t.debit
        assert t.balance == running
    assert running == result.metadata["closing_balance"] == Decimal("37511.46")
    assert {w.code for w in [*result.warnings, *warnings]} == {"month_first_date_order"}
    assert all(t.description and "06/" not in t.description for t in transactions)
