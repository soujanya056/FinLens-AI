"""PDF bank statement parser supporting text, scanned (local OCR), and mixed PDFs."""

from decimal import Decimal
from pathlib import Path
import re
from typing import Any

import pdfplumber

from app.services.currency.detector import detect_statement_currency
from app.services.extraction.base_parser import (
    BaseStatementParser,
    CorruptedFileError,
    MissingColumnsError,
    OCREngineUnavailableError,
    OCRProcessingError,
    ParsedStatementResult,
    RawTransactionRow,
    UnsupportedStatementError,
    ValidationWarning,
)
from app.services.extraction.header_utils import (
    detect_column_mapping,
    is_row_empty,
    is_valid_header_mapping,
    row_to_raw_transaction,
)
from app.services.extraction.normalizer import parse_decimal_amount
from app.services.extraction.ocr_service import (
    OCRConfig,
    extract_transactions_with_ocr,
)

# Regex fallback for text-based PDFs without explicit table borders:
_DATE_PREFIX_RE = re.compile(
    r"^\s*(?P<date>\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{4}[/\-.]\d{1,2}[/\-.]\d{1,2}|\d{1,2}[-\s][A-Za-z]{3}[-\s]\d{2,4})\s+(?P<rest>.+?)\s*$"
)
_MONEY_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9.,/])(?:[-+−]\s?)?(?:(?:US\$|CA\$|C\$|AU\$|A\$|SG\$|S\$|JP¥|₹|Rs\.?|INR|USD|EUR|GBP|CAD|AUD|JPY|SGD|\$|€|£|¥)\s?)?"
    r"\(?-?(?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d{1,2})?\)?"
    r"(?!\d|[.,]\d)(?:-(?!\S))?(?:\s*(?:DR|CR)\b\.?)?",
    re.IGNORECASE,
)
_OPENING_BALANCE_RE = re.compile(
    r"\b(previous\s*balance|opening\s*balance|balance\s*brought\s*forward|balance\s*b\s*/\s*f)\b",
    re.IGNORECASE,
)


def _extract_rows_from_tables(
    tables_by_page: list[tuple[int, list[list[list[Any]]]]],
) -> tuple[list[RawTransactionRow], dict[str, int], Decimal | None, Decimal | None]:
    """Extract transactions across multi-page PDF tables, skipping opening balance rows."""
    active_mapping: dict[str, int] | None = None
    active_col_count = 0
    raw_rows: list[RawTransactionRow] = []
    row_counter = 0
    opening_balance: Decimal | None = None
    closing_balance: Decimal | None = None

    for page_num, page_tables in tables_by_page:
        for table in page_tables:
            if not table:
                continue
            for table_row in table:
                if not table_row or is_row_empty(table_row):
                    continue
                cleaned_row = [
                    re.sub(r"\s+", " ", str(cell)).strip() if cell is not None else ""
                    for cell in table_row
                ]
                candidate_mapping = detect_column_mapping(cleaned_row)
                if is_valid_header_mapping(candidate_mapping):
                    active_mapping = candidate_mapping
                    active_col_count = len(cleaned_row)
                    continue

                if active_mapping is not None:
                    if len(cleaned_row) >= max(active_mapping.values()) + 1:
                        if abs(len(cleaned_row) - active_col_count) <= 1:
                            desc_idx = active_mapping.get("description")
                            bal_idx = active_mapping.get("balance")
                            desc_text = cleaned_row[desc_idx] if desc_idx is not None else ""
                            if _OPENING_BALANCE_RE.search(desc_text):
                                if bal_idx is not None and cleaned_row[bal_idx]:
                                    bal_val, bal_marker, _ = parse_decimal_amount(cleaned_row[bal_idx])
                                    if bal_val is not None and not bal_val.is_nan():
                                        opening_balance = -abs(bal_val) if bal_marker == "debit" else bal_val
                                continue

                            row_counter += 1
                            raw_tx = row_to_raw_transaction(
                                cleaned_row,
                                active_mapping,
                                row_number=row_counter,
                            )
                            raw_tx.source_page = page_num
                            raw_rows.append(raw_tx)
                            if raw_tx.raw_balance:
                                bal_val, bal_marker, _ = parse_decimal_amount(raw_tx.raw_balance)
                                if bal_val is not None and not bal_val.is_nan():
                                    closing_balance = -abs(bal_val) if bal_marker == "debit" else bal_val

    return raw_rows, active_mapping or {}, opening_balance, closing_balance


def _extract_rows_from_text(page_texts: list[tuple[int, str]]) -> list[RawTransactionRow]:
    """Fallback line-based parser for text-based PDFs without detected table grids."""
    raw_rows: list[RawTransactionRow] = []
    row_counter = 0

    for page_num, text in page_texts:
        if not text:
            continue
        for line in text.splitlines():
            date_match = _DATE_PREFIX_RE.match(line)
            if not date_match:
                continue
            rest = date_match.group("rest")
            if _OPENING_BALANCE_RE.search(rest):
                continue
            money_matches = [
                m for m in _MONEY_TOKEN_RE.finditer(rest) if re.search(r"\d", m.group(0))
            ]
            numeric_tokens = [
                m
                for m in money_matches
                if ("." in m.group(0) or "," in m.group(0) or re.search(r"(?:DR|CR)\s*$", m.group(0), re.I))
            ]
            if not numeric_tokens:
                continue

            row_counter += 1
            first_money_start = numeric_tokens[0].start()
            description = rest[:first_money_start].strip(" -|\t")
            values = [m.group(0).strip() for m in numeric_tokens]

            raw_amount = None
            raw_debit = None
            raw_credit = None
            raw_balance = None

            if len(values) == 1:
                raw_amount = values[0]
            elif len(values) == 2:
                raw_amount = values[0]
                raw_balance = values[1]
            else:
                raw_debit = values[-3]
                raw_credit = values[-2]
                raw_balance = values[-1]

            raw_rows.append(
                RawTransactionRow(
                    row_number=row_counter,
                    raw_date=date_match.group("date"),
                    raw_description=description,
                    raw_debit=raw_debit,
                    raw_credit=raw_credit,
                    raw_amount=raw_amount,
                    raw_balance=raw_balance,
                    source_page=page_num,
                )
            )

    return raw_rows


def _page_has_table_content(tables: list[list[list[Any]]]) -> bool:
    return any(
        cell and str(cell).strip()
        for table in tables
        for row in table
        if row
        for cell in row
    )


def _check_running_balance_reconciliation(
    rows: list[RawTransactionRow],
    opening_balance: Decimal | None,
) -> list[ValidationWarning]:
    """Emit a warning if OCR-extracted running balances fail to reconcile mathematically."""
    if opening_balance is None or not rows:
        return []

    expected = opening_balance
    mismatches = 0
    for row in rows:
        dr, _, _ = parse_decimal_amount(row.raw_debit)
        cr, _, _ = parse_decimal_amount(row.raw_credit)
        bal, bal_marker, _ = parse_decimal_amount(row.raw_balance)
        if bal is None or bal.is_nan():
            return []
        if dr is not None and dr.is_nan():
            mismatches += 1
            continue
        if cr is not None and cr.is_nan():
            mismatches += 1
            continue
        expected = expected + (cr or Decimal("0.00")) - (dr or Decimal("0.00"))
        actual = -abs(bal) if bal_marker == "debit" else bal
        if actual != expected:
            mismatches += 1
            expected = actual

    if mismatches > 0:
        return [
            ValidationWarning(
                code="ocr_balance_mismatch",
                message=(
                    f"Running balance did not reconcile on {mismatches} OCR row(s); "
                    "please review extracted amounts carefully."
                ),
            )
        ]
    return []


class PDFStatementParser(BaseStatementParser):
    """Extracts raw transaction rows from text, scanned (OCR), and mixed PDFs."""

    parser_name = "pdf_parser"

    def __init__(self, ocr_config: OCRConfig | None = None) -> None:
        self._ocr_config = ocr_config or OCRConfig()

    def parse(self, file_path: Path) -> ParsedStatementResult:
        try:
            with pdfplumber.open(file_path) as pdf:
                page_count = len(pdf.pages)
                if page_count == 0:
                    raise CorruptedFileError("PDF contains zero pages.")

                text_tables_by_page: list[tuple[int, list[list[list[Any]]]]] = []
                text_by_page: list[tuple[int, str]] = []
                scanned_page_indices: list[int] = []
                text_page_numbers: list[int] = []

                for idx, page in enumerate(pdf.pages):
                    page_num = idx + 1
                    extracted_text = (page.extract_text() or "").strip()
                    tables = page.extract_tables() or []
                    has_table = _page_has_table_content(tables)

                    if len(extracted_text) >= self._ocr_config.min_text_chars or has_table:
                        text_page_numbers.append(page_num)
                        text_by_page.append((page_num, extracted_text))
                        text_tables_by_page.append((page_num, tables))
                    else:
                        scanned_page_indices.append(idx)
        except (UnsupportedStatementError, CorruptedFileError):
            raise
        except Exception as exc:
            raise CorruptedFileError(
                "Unable to parse PDF file; it may be corrupted, encrypted, or malformed."
            ) from exc

        # Case 1: Pure scanned / image-only PDF -> run local OCR on all pages
        if not text_page_numbers and scanned_page_indices:
            ocr_result = extract_transactions_with_ocr(
                file_path,
                scanned_page_indices,
                self._ocr_config,
            )
            warnings = list(ocr_result.warnings)
            warnings.extend(
                _check_running_balance_reconciliation(
                    ocr_result.rows,
                    ocr_result.opening_balance,
                )
            )
            currency_detection = detect_statement_currency(
                ocr_result.all_lines,
                row_currencies=(r.raw_currency for r in ocr_result.rows),
                descriptions=(r.raw_description for r in ocr_result.rows),
                amount_texts=(
                    v
                    for r in ocr_result.rows
                    for v in (r.raw_debit, r.raw_credit, r.raw_amount, r.raw_balance)
                ),
            )
            return ParsedStatementResult(
                rows=ocr_result.rows,
                parser_name=self.parser_name,
                warnings=warnings,
                metadata={
                    "page_count": page_count,
                    "extraction_mode": "ocr",
                    "ocr_engine": ocr_result.engine_used,
                    "ocr_average_confidence": ocr_result.average_confidence,
                    "ocr_pages": [i + 1 for i in scanned_page_indices],
                    "text_pages": [],
                    "low_confidence_rows": ocr_result.low_confidence_rows,
                    "opening_balance": ocr_result.opening_balance,
                    "closing_balance": ocr_result.closing_balance,
                    "currency_detection": currency_detection.to_metadata(),
                },
            )

        # Case 2: Text pages exist -> extract via pdfplumber tables first, else text lines
        text_rows, detected_mapping, text_open, text_close = _extract_rows_from_tables(
            text_tables_by_page
        )
        warnings: list[ValidationWarning] = []
        text_mode = "table"

        if not text_rows:
            text_rows = _extract_rows_from_text(text_by_page)
            if text_rows:
                text_mode = "text_fallback"
                warnings.append(
                    ValidationWarning(
                        code="pdf_text_fallback",
                        message=(
                            "No structured table grid detected; transactions were extracted "
                            "using text-line parsing. Please verify extracted rows carefully."
                        ),
                    )
                )

        # Case 3: Pure text-based PDF (no scanned pages)
        if not scanned_page_indices:
            if text_rows:
                all_text_lines = [
                    line for _, page_text in text_by_page for line in page_text.splitlines() if line.strip()
                ]
                currency_detection = detect_statement_currency(
                    all_text_lines,
                    row_currencies=(r.raw_currency for r in text_rows),
                    descriptions=(r.raw_description for r in text_rows),
                    amount_texts=(
                        v
                        for r in text_rows
                        for v in (r.raw_debit, r.raw_credit, r.raw_amount, r.raw_balance)
                    ),
                )
                return ParsedStatementResult(
                    rows=text_rows,
                    parser_name=self.parser_name,
                    warnings=warnings,
                    metadata={
                        "page_count": page_count,
                        "extraction_mode": text_mode,
                        "detected_columns": sorted(detected_mapping.keys()),
                        "text_pages": text_page_numbers,
                        "ocr_pages": [],
                        "opening_balance": text_open,
                        "closing_balance": text_close,
                        "currency_detection": currency_detection.to_metadata(),
                    },
                )
            raise MissingColumnsError(
                "Could not detect transaction tables or recognizable transaction lines in the PDF."
            )

        # Case 4: Mixed PDF (some selectable text pages + some scanned pages)
        ocr_rows: list[RawTransactionRow] = []
        ocr_open: Decimal | None = None
        ocr_close: Decimal | None = None
        ocr_engine = ""
        ocr_avg_conf: float | None = None
        low_conf_rows = 0

        try:
            ocr_result = extract_transactions_with_ocr(
                file_path,
                scanned_page_indices,
                self._ocr_config,
            )
            ocr_rows = ocr_result.rows
            ocr_open = ocr_result.opening_balance
            ocr_close = ocr_result.closing_balance
            ocr_engine = ocr_result.engine_used
            ocr_avg_conf = ocr_result.average_confidence
            low_conf_rows = ocr_result.low_confidence_rows
            warnings.extend(ocr_result.warnings)
        except (OCREngineUnavailableError, OCRProcessingError):
            # Never silently swallow OCR failure on scanned pages of a mixed statement.
            raise

        combined = sorted(
            [*text_rows, *ocr_rows],
            key=lambda r: (r.source_page or 0, r.row_number),
        )
        for idx, row in enumerate(combined, start=1):
            row.row_number = idx

        opening_balance = text_open if text_open is not None else ocr_open
        closing_balance = ocr_close if ocr_close is not None else text_close
        mixed_lines = [
            *(line for _, page_text in text_by_page for line in page_text.splitlines() if line.strip()),
            *ocr_result.all_lines,
        ]
        currency_detection = detect_statement_currency(
            mixed_lines,
            row_currencies=(r.raw_currency for r in combined),
            descriptions=(r.raw_description for r in combined),
            amount_texts=(
                v
                for r in combined
                for v in (r.raw_debit, r.raw_credit, r.raw_amount, r.raw_balance)
            ),
        )

        return ParsedStatementResult(
            rows=combined,
            parser_name=self.parser_name,
            warnings=warnings,
            metadata={
                "page_count": page_count,
                "extraction_mode": "mixed",
                "ocr_engine": ocr_engine,
                "ocr_average_confidence": ocr_avg_conf,
                "text_pages": text_page_numbers,
                "ocr_pages": [i + 1 for i in scanned_page_indices],
                "low_confidence_rows": low_conf_rows,
                "opening_balance": opening_balance,
                "closing_balance": closing_balance,
                "currency_detection": currency_detection.to_metadata(),
            },
        )
