"""Pydantic schemas for statement uploads, extraction summaries, and transactions."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, field_serializer

from app.services.currency.detector import CurrencyStatus
from app.services.currency.registry import UNKNOWN_CURRENCY, format_decimal_for_currency


StatementStatus = Literal[
    "uploaded",
    "processing",
    "completed",
    "completed_with_warnings",
    "failed",
]

TransactionType = Literal["debit", "credit"]


class ValidationWarningSchema(BaseModel):
    """Structured validation warning emitted during extraction."""

    row_number: int | None = None
    code: str
    message: str


class StatementUploadItem(BaseModel):
    """Per-file result returned after uploading and processing a statement."""

    statement_id: uuid.UUID | None = None
    filename: str
    status: StatementStatus
    extraction_mode: str | None = None
    opening_balance: Decimal | None = None
    closing_balance: Decimal | None = None
    currency: str = UNKNOWN_CURRENCY
    currency_status: CurrencyStatus = "unknown"
    currency_source: str = "none"
    currency_confidence: Decimal | None = None
    is_currency_confirmed: bool = False
    total_transactions: int = 0
    warnings_count: int = 0
    warnings: list[ValidationWarningSchema] = []
    message: str
    extraction_error: str | None = None

    @field_serializer("opening_balance", "closing_balance")
    def serialize_optional_balance(self, value: Decimal | None) -> str | None:
        if value is None:
            return None
        return format_decimal_for_currency(value, self.currency)

    @field_serializer("currency_confidence")
    def serialize_currency_confidence(self, value: Decimal | None) -> str | None:
        if value is None:
            return None
        return f"{value:.3f}"


class StatementUploadResponse(BaseModel):
    """Response payload for single or multi-file statement uploads."""

    results: list[StatementUploadItem]
    total_files: int
    succeeded: int
    failed: int


class StatementDetailResponse(BaseModel):
    """Statement record metadata and extraction status."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    original_filename: str
    file_type: str
    file_size: int
    status: StatementStatus
    total_transactions: int
    warnings_count: int
    validation_warnings: list[ValidationWarningSchema] = []
    extraction_mode: str | None = None
    opening_balance: Decimal | None = None
    closing_balance: Decimal | None = None
    currency: str = UNKNOWN_CURRENCY
    currency_status: CurrencyStatus = "unknown"
    currency_source: str = "none"
    currency_confidence: Decimal | None = None
    is_currency_confirmed: bool = False
    extraction_error: str | None = None
    created_at: datetime
    updated_at: datetime

    @field_serializer("opening_balance", "closing_balance")
    def serialize_optional_balance(self, value: Decimal | None) -> str | None:
        if value is None:
            return None
        return format_decimal_for_currency(value, self.currency)

    @field_serializer("currency_confidence")
    def serialize_currency_confidence(self, value: Decimal | None) -> str | None:
        if value is None:
            return None
        return f"{value:.3f}"


class StatementListResponse(BaseModel):
    """Paginated list of uploaded statements."""

    items: list[StatementDetailResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class TransactionResponse(BaseModel):
    """Normalized transaction record returned by the API.

    Decimal amounts are serialized as currency-precision strings (e.g. 0 decimals for JPY,
    2 decimals for other currencies) to avoid float rounding.
    """

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    statement_id: uuid.UUID
    row_index: int
    transaction_date: date
    description: str
    reference_number: str | None = None
    debit: Decimal | None = None
    credit: Decimal | None = None
    amount: Decimal
    transaction_type: TransactionType
    balance: Decimal | None = None
    currency: str
    category: str | None = None
    categorization_method: Literal["rule", "manual", "ai", "uncategorized"] = "uncategorized"
    categorization_confidence: Decimal | None = None
    is_category_confirmed: bool = False
    is_duplicate: bool = False
    created_at: datetime

    @field_serializer("debit", "credit", "balance")
    def serialize_optional_decimal(self, value: Decimal | None) -> str | None:
        if value is None:
            return None
        return format_decimal_for_currency(value, self.currency)

    @field_serializer("categorization_confidence")
    def serialize_confidence(self, value: Decimal | None) -> str | None:
        if value is None:
            return None
        return f"{value:.3f}"

    @field_serializer("amount")
    def serialize_amount(self, value: Decimal) -> str:
        return format_decimal_for_currency(value, self.currency)


class TransactionListResponse(BaseModel):
    """Paginated list of extracted transactions for a statement."""

    items: list[TransactionResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class StatementSummaryResponse(BaseModel):
    """Extraction-level summary totals for a statement (computed deterministically via SQL)."""

    statement_id: uuid.UUID
    status: StatementStatus
    total_transactions: int
    debit_count: int
    credit_count: int
    duplicate_count: int
    total_debit: Decimal
    total_credit: Decimal
    net_amount: Decimal
    currency: str
    currency_status: CurrencyStatus = "unknown"
    currency_source: str = "none"
    currency_confidence: Decimal | None = None
    is_currency_confirmed: bool = False
    warnings_count: int

    @field_serializer("total_debit", "total_credit", "net_amount")
    def serialize_summary_decimal(self, value: Decimal) -> str:
        return format_decimal_for_currency(value, self.currency)

    @field_serializer("currency_confidence")
    def serialize_currency_confidence(self, value: Decimal | None) -> str | None:
        if value is None:
            return None
        return f"{value:.3f}"


class DeleteStatementResponse(BaseModel):
    """Confirmation returned after deleting a statement and its transactions."""

    statement_id: uuid.UUID
    deleted: bool
    message: str
