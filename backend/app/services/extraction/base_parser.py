"""Abstract parser interface, shared dataclasses, and extraction exceptions."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any


class ExtractionError(Exception):
    """Base error raised when a statement cannot be parsed."""


class UnsupportedStatementError(ExtractionError):
    """Raised when a statement format requires unsupported capabilities (e.g., OCR)."""


class OCREngineUnavailableError(UnsupportedStatementError):
    """Raised when OCR is required but Tesseract/PyMuPDF is missing or disabled."""


class OCRProcessingError(ExtractionError):
    """Raised when OCR fails or cannot confidently reconstruct transaction rows."""


class CorruptedFileError(ExtractionError):
    """Raised when a file cannot be opened or its structure is corrupted."""


class MissingColumnsError(ExtractionError):
    """Raised when expected transaction columns cannot be detected."""


@dataclass(slots=True)
class ValidationWarning:
    """Structured warning produced during extraction, normalization, or validation."""

    code: str
    message: str
    row_number: int | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "row_number": self.row_number,
            "code": self.code,
            "message": self.message,
        }


@dataclass(slots=True)
class RawTransactionRow:
    """Unnormalized row emitted by a file-format parser."""

    row_number: int
    raw_date: Any = None
    raw_description: Any = None
    raw_reference: Any = None
    raw_debit: Any = None
    raw_credit: Any = None
    raw_amount: Any = None
    raw_balance: Any = None
    raw_currency: Any = None
    raw_type: Any = None
    source_page: int | None = None
    ocr_confidence: float | None = None
    amount_issue: str | None = None  # set when the amount cannot be read safely
    date_issue: ValidationWarning | None = None  # set when the date cannot be completed safely


@dataclass(slots=True)
class ParsedStatementResult:
    """Output returned by any BaseStatementParser implementation."""

    rows: list[RawTransactionRow]
    parser_name: str
    warnings: list[ValidationWarning] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class NormalizedTransaction:
    """Validated, normalized transaction ready for database persistence."""

    row_index: int
    transaction_date: date
    description: str
    reference_number: str | None
    debit: Decimal | None
    credit: Decimal | None
    amount: Decimal
    transaction_type: str  # "debit" | "credit"
    balance: Decimal | None
    currency: str
    fingerprint: str
    is_duplicate: bool = False


class BaseStatementParser(ABC):
    """Common interface for bank statement parsers (CSV, Excel, PDF, future bank-specific)."""

    parser_name: str = "base"

    @abstractmethod
    def parse(self, file_path: Path) -> ParsedStatementResult:
        """Extract raw transaction rows from a statement file."""
