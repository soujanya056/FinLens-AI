"""CSV bank statement parser with encoding, delimiter, and header detection."""

import csv
import io
from pathlib import Path

from app.services.currency.detector import detect_statement_currency
from app.services.extraction.base_parser import (
    BaseStatementParser,
    CorruptedFileError,
    MissingColumnsError,
    ParsedStatementResult,
    ValidationWarning,
)
from app.services.extraction.header_utils import (
    find_header_row,
    is_row_empty,
    row_to_raw_transaction,
)

CANDIDATE_ENCODINGS = ("utf-8-sig", "utf-8", "cp1252", "latin-1")
CANDIDATE_DELIMITERS = (",", ";", "\t", "|")


def _decode_csv_bytes(raw_bytes: bytes) -> tuple[str, str]:
    """Decode CSV bytes safely across common encodings, rejecting binary files."""
    if b"\x00" in raw_bytes:
        raise CorruptedFileError("File contains binary data and is not a valid CSV file.")

    for encoding in CANDIDATE_ENCODINGS:
        try:
            return raw_bytes.decode(encoding), encoding
        except UnicodeDecodeError:
            continue

    raise CorruptedFileError("Unable to decode CSV file using supported text encodings.")


def _detect_delimiter(sample: str) -> str:
    """Detect the most likely CSV delimiter from a text sample."""
    lines = [line for line in sample.splitlines() if line.strip()][:15]
    snippet = "\n".join(lines)
    if not snippet:
        return ","

    try:
        dialect = csv.Sniffer().sniff(snippet, delimiters="".join(CANDIDATE_DELIMITERS))
        if dialect.delimiter in CANDIDATE_DELIMITERS:
            return dialect.delimiter
    except csv.Error:
        pass

    counts = {delim: snippet.count(delim) for delim in CANDIDATE_DELIMITERS}
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else ","


class CSVStatementParser(BaseStatementParser):
    """Extracts raw transaction rows from CSV bank statements."""

    parser_name = "csv_parser"

    def parse(self, file_path: Path) -> ParsedStatementResult:
        try:
            raw_bytes = file_path.read_bytes()
        except OSError as exc:
            raise CorruptedFileError("Unable to read uploaded CSV file.") from exc

        if not raw_bytes.strip():
            raise CorruptedFileError("Uploaded CSV file is empty.")

        text, encoding_used = _decode_csv_bytes(raw_bytes)
        delimiter = _detect_delimiter(text)

        try:
            reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
            all_rows = [
                [cell.strip() for cell in row]
                for row in reader
            ]
        except csv.Error as exc:
            raise CorruptedFileError("CSV structure is malformed or corrupted.") from exc

        header_match = find_header_row(all_rows)
        if header_match is None:
            raise MissingColumnsError(
                "Could not detect required transaction columns (date, description, and debit/credit or amount) in CSV."
            )

        header_idx, mapping = header_match
        warnings: list[ValidationWarning] = []
        raw_transactions = []

        for offset, row in enumerate(all_rows[header_idx + 1 :], start=header_idx + 2):
            if is_row_empty(row):
                continue
            raw_transactions.append(row_to_raw_transaction(row, mapping, row_number=offset))

        if encoding_used not in ("utf-8", "utf-8-sig"):
            warnings.append(
                ValidationWarning(
                    code="encoding_fallback",
                    message=f"CSV decoded using fallback encoding '{encoding_used}'.",
                )
            )

        header_and_preamble = [
            " ".join(cell for cell in row if cell)
            for row in all_rows[: header_idx + 1]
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
            warnings=warnings,
            metadata={
                "encoding": encoding_used,
                "delimiter": delimiter,
                "header_row": header_idx + 1,
                "detected_columns": sorted(mapping.keys()),
                "currency_detection": currency_detection.to_metadata(),
            },
        )
