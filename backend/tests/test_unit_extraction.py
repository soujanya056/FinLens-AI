"""Unit tests for statement parsers, normalization, validation, and duplicate detection.

Uses ONLY synthetic fixtures generated at test runtime.
"""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.services.extraction.base_parser import (
    CorruptedFileError,
    MissingColumnsError,
    OCRProcessingError,
    RawTransactionRow,
)
from app.services.extraction.csv_parser import CSVStatementParser
from app.services.extraction.excel_parser import ExcelStatementParser
from app.services.extraction.normalizer import (
    normalize_transactions,
    parse_decimal_amount,
    parse_transaction_date,
)
from app.services.extraction.pdf_parser import PDFStatementParser
from app.services.extraction.validator import flag_duplicate_transactions
from tests.fixtures_helper import (
    build_synthetic_image_only_pdf,
    build_synthetic_table_pdf,
    build_synthetic_xlsx,
)


def test_csv_parser_with_banner_semicolon_and_aliases(tmp_path: Path) -> None:
    csv_file = tmp_path / "statement.csv"
    csv_file.write_text(
        "SYNTHETIC BANK STATEMENT\n"
        "\n"
        "Txn Date;Narration;Ref No;Withdrawal;Deposit;Closing Balance\n"
        "15-01-2026;UPI PAYMENT TO CAFE;UTR001;500.00;;12500.00\n"
        ";;;;;\n"
        "16/01/2026;SALARY DEPOSIT;UTR002;;40000.00;52500.00\n",
        encoding="utf-8",
    )

    parsed = CSVStatementParser().parse(csv_file)
    assert parsed.metadata["delimiter"] == ";"
    assert len(parsed.rows) == 2

    normalized, warnings = normalize_transactions(parsed.rows)
    assert warnings == []
    assert normalized[0].transaction_date == date(2026, 1, 15)
    assert normalized[0].transaction_type == "debit"
    assert normalized[0].debit == Decimal("500.00")
    assert normalized[0].credit is None
    assert normalized[0].balance == Decimal("12500.00")
    assert normalized[1].transaction_date == date(2026, 1, 16)
    assert normalized[1].transaction_type == "credit"
    assert normalized[1].credit == Decimal("40000.00")


def test_csv_parser_handles_cp1252_fallback_and_corrupt_binary(tmp_path: Path) -> None:
    cp1252_file = tmp_path / "cp1252.csv"
    cp1252_file.write_bytes(
        "Date,Description,Debit,Credit,Balance\n"
        "2026-01-10,CAF\xe9 PAYMENT,250.00,,9750.00\n".encode("latin-1")
    )
    parsed = CSVStatementParser().parse(cp1252_file)
    assert len(parsed.rows) == 1
    assert any(w.code == "encoding_fallback" for w in parsed.warnings)

    binary_file = tmp_path / "binary.csv"
    binary_file.write_bytes(b"Date,Description\x00\x01\x02")
    with pytest.raises(CorruptedFileError):
        CSVStatementParser().parse(binary_file)


def test_csv_parser_missing_columns_raises(tmp_path: Path) -> None:
    bad_csv = tmp_path / "missing.csv"
    bad_csv.write_text("ColA,ColB,ColC\n1,2,3\n", encoding="utf-8")
    with pytest.raises(MissingColumnsError):
        CSVStatementParser().parse(bad_csv)


def test_excel_parser_xlsx_multi_sheet_precision(tmp_path: Path) -> None:
    xlsx_path = build_synthetic_xlsx(tmp_path / "multi_sheet.xlsx")
    parsed = ExcelStatementParser().parse(xlsx_path)
    assert parsed.metadata["worksheet"] == "Transactions"
    assert len(parsed.rows) == 3

    normalized, warnings = normalize_transactions(parsed.rows)
    assert warnings == []
    assert normalized[0].transaction_date == date(2026, 1, 10)
    assert normalized[0].debit == Decimal("450.75")
    assert normalized[0].balance == Decimal("19549.25")
    assert normalized[1].credit == Decimal("25000.00")
    assert normalized[2].debit == Decimal("1200.50")


def test_excel_parser_corrupted_xlsx_raises(tmp_path: Path) -> None:
    bad_xlsx = tmp_path / "corrupt.xlsx"
    bad_xlsx.write_bytes(b"not a zip archive")
    with pytest.raises(CorruptedFileError):
        ExcelStatementParser().parse(bad_xlsx)


def test_pdf_parser_multi_page_table_extraction(tmp_path: Path) -> None:
    pdf_bytes = build_synthetic_table_pdf(
        pages=[
            [
                ["Date", "Description", "Debit", "Credit", "Balance"],
                ["01/02/2026", "GROCERIES STORE", "1,250.50", "", "8,749.50"],
                ["02/02/2026", "FREELANCE PAYOUT", "", "15,000.00", "23,749.50"],
            ],
            [
                ["Date", "Description", "Debit", "Credit", "Balance"],
                ["03/02/2026", "INTERNET BILL", "999.00", "", "22,750.50"],
            ],
        ]
    )
    pdf_path = tmp_path / "multipage.pdf"
    pdf_path.write_bytes(pdf_bytes)

    parsed = PDFStatementParser().parse(pdf_path)
    assert parsed.metadata["page_count"] == 2
    assert parsed.metadata["extraction_mode"] == "table"
    assert len(parsed.rows) == 3

    normalized, warnings = normalize_transactions(parsed.rows)
    # Every date here has day and month <= 12, so the order is flagged.
    assert [w.code for w in warnings] == ["ambiguous_date_order"]
    assert [tx.amount for tx in normalized] == [
        Decimal("1250.50"),
        Decimal("15000.00"),
        Decimal("999.00"),
    ]
    assert [tx.transaction_type for tx in normalized] == ["debit", "credit", "debit"]


def test_pdf_parser_detects_scanned_image_only_pdf(tmp_path: Path) -> None:
    scanned_path = tmp_path / "scanned.pdf"
    scanned_path.write_bytes(build_synthetic_image_only_pdf())
    with pytest.raises(OCRProcessingError, match="OCR"):
        PDFStatementParser().parse(scanned_path)


def test_pdf_parser_corrupted_pdf_raises(tmp_path: Path) -> None:
    corrupt_path = tmp_path / "corrupt.pdf"
    corrupt_path.write_bytes(b"%PDF-1.4\ncorrupted-content")
    with pytest.raises(CorruptedFileError):
        PDFStatementParser().parse(corrupt_path)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026-01-15", date(2026, 1, 15)),
        ("15-01-2026", date(2026, 1, 15)),
        ("15/01/2026", date(2026, 1, 15)),
        ("15.01.2026", date(2026, 1, 15)),
        ("15-Jan-2026", date(2026, 1, 15)),
        ("15 Jan 2026", date(2026, 1, 15)),
        ("invalid", None),
        ("", None),
    ],
)
def test_parse_transaction_date_formats(raw: str, expected: date | None) -> None:
    assert parse_transaction_date(raw) == expected


def test_parse_decimal_amount_markers_and_symbols() -> None:
    val, marker, ccy = parse_decimal_amount("₹ 1,250.50 DR")
    assert val == Decimal("1250.50")
    assert marker == "debit"
    assert ccy == "INR"

    val2, marker2, ccy2 = parse_decimal_amount("(42.10)")
    assert val2 == Decimal("-42.10")
    assert marker2 is None
    assert ccy2 is None


def test_normalization_warnings_for_ambiguous_and_invalid_rows() -> None:
    rows = [
        RawTransactionRow(row_number=1, raw_date="", raw_description="NO DATE", raw_debit="100"),
        RawTransactionRow(row_number=2, raw_date="15/01/2026", raw_description="", raw_debit="100"),
        RawTransactionRow(row_number=3, raw_date="15/01/2026", raw_description="UNSIGNED", raw_amount="250.00"),
        RawTransactionRow(row_number=4, raw_date="15/01/2026", raw_description="BOTH", raw_debit="10", raw_credit="20"),
        RawTransactionRow(row_number=5, raw_date="15/01/2026", raw_description="SIGNED DEBIT", raw_amount="-75.25", raw_balance="bad"),
        RawTransactionRow(row_number=6, raw_date="15/01/2026", raw_description="MARKED CREDIT", raw_amount="500.00 CR"),
    ]
    normalized, warnings = normalize_transactions(rows)
    assert len(normalized) == 2
    assert normalized[0].transaction_type == "debit"
    assert normalized[0].amount == Decimal("75.25")
    assert normalized[0].balance is None
    assert normalized[1].transaction_type == "credit"
    assert normalized[1].amount == Decimal("500.00")

    codes = {w.code for w in warnings}
    assert {
        "missing_date",
        "missing_description",
        "ambiguous_transaction_direction",
        "debit_credit_conflict",
        "invalid_balance",
    }.issubset(codes)


def test_duplicate_detection_preserves_distinct_repeated_transactions() -> None:
    rows = [
        RawTransactionRow(row_number=1, raw_date="15/01/2026", raw_description="COFFEE", raw_debit="100.00", raw_reference="R1", raw_balance="900.00"),
        RawTransactionRow(row_number=2, raw_date="15/01/2026", raw_description="COFFEE", raw_debit="100.00", raw_reference="R2", raw_balance="800.00"),
        RawTransactionRow(row_number=3, raw_date="15/01/2026", raw_description="COFFEE", raw_debit="100.00", raw_reference="R1", raw_balance="900.00"),
    ]
    normalized, _ = normalize_transactions(rows)
    dup_warnings = flag_duplicate_transactions(normalized)

    assert len(normalized) == 3  # never deletes rows
    assert normalized[0].is_duplicate is False
    assert normalized[1].is_duplicate is False  # distinct ref & balance
    assert normalized[2].is_duplicate is True  # exact match
    assert len(dup_warnings) == 1
    assert dup_warnings[0].code == "duplicate_transaction"
