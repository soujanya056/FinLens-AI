"""PDF bank statement parser using pdfplumber with multi-page and scanned-PDF detection."""

from pathlib import Path
import re
from typing import Any

import pdfplumber

from app.services.extraction.base_parser import (
    BaseStatementParser,
    CorruptedFileError,
    MissingColumnsError,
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

# Regex fallback for text-based PDFs without explicit table borders:
# Matches: <date> <description> <amount> [optional second amount / balance]
_DATE_PREFIX_RE = re.compile(
    r"^\s*(?P<date>\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{4}[/\-.]\d{1,2}[/\-.]\d{1,2}|\d{1,2}[-\s][A-Za-z]{3}[-\s]\d{2,4})\s+(?P<rest>.+?)\s*$"
)
_MONEY_TOKEN_RE = re.compile(
    r"(?:₹|Rs\.?|INR|USD|\$|€|£)?\s*\(?-?\d{1,3}(?:,\d{2,3})*(?:\.\d{1,2})?|-?\d+(?:\.\d{1,2})\)?(?:\s*(?:DR|CR|Dr|Cr))?"
)


def _extract_rows_from_tables(
    tables_by_page: list[list[list[list[Any]]]],
) -> tuple[list[RawTransactionRow], dict[str, int]]:
    """Extract transactions across multi-page PDF tables, reusing active column mapping."""
    active_mapping: dict[str, int] | None = None
    active_col_count = 0
    raw_rows: list[RawTransactionRow] = []
    row_counter = 0

    for page_tables in tables_by_page:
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
                    # Continue reading rows across subsequent pages with matching structure
                    if len(cleaned_row) >= max(active_mapping.values()) + 1:
                        if abs(len(cleaned_row) - active_col_count) <= 1:
                            row_counter += 1
                            raw_rows.append(
                                row_to_raw_transaction(
                                    cleaned_row,
                                    active_mapping,
                                    row_number=row_counter,
                                )
                            )

    return raw_rows, active_mapping or {}


def _extract_rows_from_text(page_texts: list[str]) -> list[RawTransactionRow]:
    """Fallback line-based parser for text-based PDFs without detected table grids."""
    raw_rows: list[RawTransactionRow] = []
    row_counter = 0

    for text in page_texts:
        if not text:
            continue
        for line in text.splitlines():
            date_match = _DATE_PREFIX_RE.match(line)
            if not date_match:
                continue
            rest = date_match.group("rest")
            money_matches = [
                m for m in _MONEY_TOKEN_RE.finditer(rest) if re.search(r"\d", m.group(0))
            ]
            # Filter to tokens that look like real monetary amounts (decimal or comma-separated or trailing)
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
                # Commonly: <signed/marked amount> <balance>
                raw_amount = values[0]
                raw_balance = values[1]
            else:
                # Commonly: <debit/credit> <credit/debit> <balance> — only if one is blank/0 handled safely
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
                )
            )

    return raw_rows


class PDFStatementParser(BaseStatementParser):
    """Extracts raw transaction rows from text-based and tabular multi-page PDFs."""

    parser_name = "pdf_parser"

    def parse(self, file_path: Path) -> ParsedStatementResult:
        try:
            with pdfplumber.open(file_path) as pdf:
                page_count = len(pdf.pages)
                if page_count == 0:
                    raise CorruptedFileError("PDF contains zero pages.")

                tables_by_page: list[list[list[list[Any]]]] = []
                page_texts: list[str] = []
                has_any_images = False

                for page in pdf.pages:
                    if page.images:
                        has_any_images = True
                    page_texts.append(page.extract_text() or "")
                    tables = page.extract_tables() or []
                    tables_by_page.append(tables)
        except UnsupportedStatementError:
            raise
        except CorruptedFileError:
            raise
        except Exception as exc:
            raise CorruptedFileError(
                "Unable to parse PDF file; it may be corrupted, encrypted, or malformed."
            ) from exc

        total_text = "".join(t.strip() for t in page_texts)
        has_any_table_cells = any(
            cell and str(cell).strip()
            for page_tables in tables_by_page
            for table in page_tables
            for row in table
            if row
            for cell in row
        )

        # Detect scanned/image-only PDFs clearly rather than silently returning 0 rows
        if len(total_text) < 20 and not has_any_table_cells:
            if has_any_images:
                raise UnsupportedStatementError(
                    "PDF appears to be scanned or image-only. OCR is not supported in Phase 2."
                )
            raise UnsupportedStatementError(
                "PDF contains no extractable text or tables. OCR may be required."
            )

        table_rows, detected_mapping = _extract_rows_from_tables(tables_by_page)
        warnings: list[ValidationWarning] = []

        if table_rows:
            return ParsedStatementResult(
                rows=table_rows,
                parser_name=self.parser_name,
                warnings=warnings,
                metadata={
                    "page_count": page_count,
                    "extraction_mode": "table",
                    "detected_columns": sorted(detected_mapping.keys()),
                },
            )

        # Fallback: line-based text extraction for borderless PDFs
        text_rows = _extract_rows_from_text(page_texts)
        if text_rows:
            warnings.append(
                ValidationWarning(
                    code="pdf_text_fallback",
                    message=(
                        "No structured table grid detected; transactions were extracted "
                        "using text-line parsing. Please verify extracted rows carefully."
                    ),
                )
            )
            return ParsedStatementResult(
                rows=text_rows,
                parser_name=self.parser_name,
                warnings=warnings,
                metadata={
                    "page_count": page_count,
                    "extraction_mode": "text_fallback",
                },
            )

        raise MissingColumnsError(
            "Could not detect transaction tables or recognizable transaction lines in the PDF."
        )
