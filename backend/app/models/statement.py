"""SQLAlchemy models for uploaded financial statements and extracted transactions."""

from datetime import date, datetime, timezone
from decimal import Decimal
import uuid

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.services.currency.registry import SUPPORTED_CURRENCIES, UNKNOWN_CURRENCY

_VALID_CURRENCIES_SQL = ", ".join(
    f"'{code}'" for code in (*[c.code for c in SUPPORTED_CURRENCIES], UNKNOWN_CURRENCY)
)
_VALID_CURRENCY_STATUS_SQL = "'detected', 'uncertain', 'unknown', 'confirmed', 'unverified'"


class Statement(Base):
    """Represents an uploaded bank statement document and its extraction status."""

    __tablename__ = "statements"
    __table_args__ = (
        CheckConstraint("file_size >= 0", name="ck_statements_file_size_non_negative"),
        CheckConstraint(
            "total_transactions >= 0",
            name="ck_statements_total_transactions_non_negative",
        ),
        CheckConstraint(
            "warnings_count >= 0",
            name="ck_statements_warnings_count_non_negative",
        ),
        CheckConstraint(
            "status IN ('uploaded', 'processing', 'completed', 'completed_with_warnings', 'failed')",
            name="ck_statements_valid_status",
        ),
        CheckConstraint(
            "file_type IN ('pdf', 'csv', 'xlsx', 'xls')",
            name="ck_statements_valid_file_type",
        ),
        CheckConstraint(
            f"currency IN ({_VALID_CURRENCIES_SQL})",
            name="ck_statements_valid_currency",
        ),
        CheckConstraint(
            f"currency_status IN ({_VALID_CURRENCY_STATUS_SQL})",
            name="ck_statements_valid_currency_status",
        ),
        CheckConstraint(
            "currency_confidence IS NULL OR (currency_confidence >= 0 AND currency_confidence <= 1)",
            name="ck_statements_valid_currency_confidence",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    file_type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    mime_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="uploaded",
        index=True,
    )
    total_transactions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    warnings_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    validation_warnings: Mapped[list[dict[str, object]]] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )
    extraction_mode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    opening_balance: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    closing_balance: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    currency: Mapped[str] = mapped_column(
        String(8),
        nullable=False,
        default=UNKNOWN_CURRENCY,
        server_default=UNKNOWN_CURRENCY,
        index=True,
    )
    currency_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="unknown",
        server_default="unknown",
    )
    currency_source: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="none",
        server_default="none",
    )
    currency_confidence: Mapped[Decimal | None] = mapped_column(
        Numeric(4, 3),
        nullable=True,
    )
    is_currency_confirmed: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    extraction_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    transactions: Mapped[list["Transaction"]] = relationship(
        "Transaction",
        back_populates="statement",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Transaction(Base):
    """Represents a normalized financial transaction extracted from a statement."""

    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint(
            "transaction_type IN ('debit', 'credit')",
            name="ck_transactions_valid_type",
        ),
        CheckConstraint("amount >= 0", name="ck_transactions_amount_non_negative"),
        CheckConstraint(
            "(debit IS NULL OR debit >= 0) AND (credit IS NULL OR credit >= 0)",
            name="ck_transactions_debit_credit_non_negative",
        ),
        CheckConstraint(
            "NOT (debit IS NOT NULL AND credit IS NOT NULL AND debit > 0 AND credit > 0)",
            name="ck_transactions_not_both_debit_and_credit",
        ),
        CheckConstraint(
            "categorization_method IN ('rule', 'manual', 'ai', 'uncategorized')",
            name="ck_transactions_valid_cat_method",
        ),
        CheckConstraint(
            "categorization_confidence IS NULL OR (categorization_confidence >= 0 AND categorization_confidence <= 1)",
            name="ck_transactions_valid_cat_confidence",
        ),
        Index("ix_transactions_statement_date", "statement_id", "transaction_date"),
        Index("ix_transactions_statement_row", "statement_id", "row_index"),
        Index("ix_transactions_category_date", "category", "transaction_date"),
        Index("ix_transactions_type_date", "transaction_type", "transaction_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    statement_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("statements.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    row_index: Mapped[int] = mapped_column(Integer, nullable=False)
    transaction_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    reference_number: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    debit: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    credit: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    transaction_type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    balance: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default=UNKNOWN_CURRENCY)
    category: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    categorization_method: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="uncategorized",
        server_default="uncategorized",
        index=True,
    )
    categorization_confidence: Mapped[Decimal | None] = mapped_column(
        Numeric(4, 3),
        nullable=True,
    )
    is_category_confirmed: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    is_duplicate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False,
    )

    statement: Mapped[Statement] = relationship("Statement", back_populates="transactions")
