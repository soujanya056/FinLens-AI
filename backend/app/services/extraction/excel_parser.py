"""Excel (XLSX and XLS) bank statement parser preserving date and numeric precision."""

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
import zipfile

import openpyxl
from openpyxl.utils.exceptions import InvalidFileException
import xlrd
from xlrd.biffh import XLRDError

from app.services.currency.detector import detect_statement_currency
from app.services.extraction.base_parser import (
    BaseStatementParser,
    CorruptedFileError,
    MissingColumnsError,
    ParsedStatementResult,
)
from app.services.extraction.header_utils import (
    find_header_row,
    is_row_empty,
    row_to_raw_transaction,
)


def _cell_to_precise_value(value: Any) -> Any:
    """Convert Excel cell values while avoiding float precision drift on numbers."""
    if value is None:
        return None
    if isinstance(value, (date, datetime)):
        return value
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, (int, Decimal)):
        return value
    if isinstance(value, float):
        # Use Python's shortest round-trip repr to avoid binary float artifacts like 10.100000000000001
        return Decimal(repr(value))
    return str(value).strip()


def _load_xlsx_sheets(file_path: Path) -> list[tuple[str, list[list[Any]]]]:
    try:
        workbook = openpyxl.load_workbook(
            filename=file_path,
            read_only=True,
            data_only=True,
        )
    except (InvalidFileException, zipfile.BadZipFile, OSError, ValueError, KeyError) as exc:
        raise CorruptedFileError("Unable to open XLSX workbook; file may be corrupted.") from exc

    sheets: list[tuple[str, list[list[Any]]]] = []
    try:
        for name in workbook.sheetnames:
            sheet = workbook[name]
            rows = [
                [_cell_to_precise_value(cell) for cell in row]
                for row in sheet.iter_rows(values_only=True)
            ]
            sheets.append((name, rows))
    finally:
        workbook.close()
    return sheets


def _load_xls_sheets(file_path: Path) -> list[tuple[str, list[list[Any]]]]:
    try:
        workbook = xlrd.open_workbook(filename=str(file_path))
    except (XLRDError, OSError, ValueError) as exc:
        raise CorruptedFileError("Unable to open XLS workbook; file may be corrupted.") from exc

    sheets: list[tuple[str, list[list[Any]]]] = []
    for sheet in workbook.sheets():
        rows: list[list[Any]] = []
        for row_idx in range(sheet.nrows):
            row_values: list[Any] = []
            for col_idx in range(sheet.ncols):
                cell = sheet.cell(row_idx, col_idx)
                if cell.ctype == xlrd.XL_CELL_DATE:
                    try:
                        dt = xlrd.xldate_as_datetime(cell.value, workbook.datemode)
                        row_values.append(dt.date())
                    except ValueError:
                        row_values.append(None)
                elif cell.ctype == xlrd.XL_CELL_NUMBER:
                    row_values.append(Decimal(repr(cell.value)))
                elif cell.ctype == xlrd.XL_CELL_EMPTY:
                    row_values.append(None)
                else:
                    row_values.append(str(cell.value).strip())
            rows.append(row_values)
        sheets.append((sheet.name, rows))
    return sheets


class ExcelStatementParser(BaseStatementParser):
    """Extracts raw transaction rows from XLSX and XLS bank statements."""

    parser_name = "excel_parser"

    def parse(self, file_path: Path) -> ParsedStatementResult:
        suffix = file_path.suffix.lower()
        if suffix == ".xlsx":
            sheets = _load_xlsx_sheets(file_path)
        elif suffix == ".xls":
            sheets = _load_xls_sheets(file_path)
        else:
            raise CorruptedFileError(f"Unsupported Excel extension: {suffix}")

        best_sheet_name = ""
        best_rows: list[list[Any]] = []
        best_header_idx = -1
        best_mapping: dict[str, int] = {}

        for sheet_name, rows in sheets:
            header_match = find_header_row(rows)
            if header_match is None:
                continue
            header_idx, mapping = header_match
            if len(mapping) > len(best_mapping):
                best_sheet_name = sheet_name
                best_rows = rows
                best_header_idx = header_idx
                best_mapping = mapping

        if best_header_idx < 0:
            raise MissingColumnsError(
                "Could not locate a worksheet with recognizable transaction columns "
                "(date, description, and debit/credit or amount)."
            )

        raw_transactions = []
        for offset, row in enumerate(
            best_rows[best_header_idx + 1 :],
            start=best_header_idx + 2,
        ):
            if is_row_empty(row):
                continue
            raw_transactions.append(
                row_to_raw_transaction(row, best_mapping, row_number=offset)
            )

        header_and_preamble = [
            " ".join(str(cell) for cell in row if cell is not None and str(cell).strip())
            for row in best_rows[: best_header_idx + 1]
            if not is_row_empty(row)
        ]
        currency_detection = detect_statement_currency(
            header_and_preamble,
            row_currencies=(r.raw_currency for r in raw_transactions),
            amount_texts=(
                str(v)
                for r in raw_transactions
                for v in (r.raw_debit, r.raw_credit, r.raw_amount, r.raw_balance)
                if v is not None
            ),
        )

        return ParsedStatementResult(
            rows=raw_transactions,
            parser_name=self.parser_name,
            metadata={
                "worksheet": best_sheet_name,
                "header_row": best_header_idx + 1,
                "detected_columns": sorted(best_mapping.keys()),
                "sheet_count": len(sheets),
                "currency_detection": currency_detection.to_metadata(),
            },
        )
