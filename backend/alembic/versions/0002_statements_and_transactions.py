"""Create statements and transactions tables for Phase 2 extraction engine.

Revision ID: 0002_statements_and_transactions
Revises: 0001_initial_system_metadata
Create Date: 2026-12-29 10:35:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002_statements_and_transactions"
down_revision: str | None = "0001_initial_system_metadata"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "statements",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("stored_filename", sa.String(length=255), nullable=False),
        sa.Column("file_type", sa.String(length=16), nullable=False),
        sa.Column("mime_type", sa.String(length=128), nullable=True),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("total_transactions", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("warnings_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("validation_warnings", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("extraction_error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("file_size >= 0", name="ck_statements_file_size_non_negative"),
        sa.CheckConstraint(
            "total_transactions >= 0",
            name="ck_statements_total_transactions_non_negative",
        ),
        sa.CheckConstraint(
            "warnings_count >= 0",
            name="ck_statements_warnings_count_non_negative",
        ),
        sa.CheckConstraint(
            "status IN ('uploaded', 'processing', 'completed', 'completed_with_warnings', 'failed')",
            name="ck_statements_valid_status",
        ),
        sa.CheckConstraint(
            "file_type IN ('pdf', 'csv', 'xlsx', 'xls')",
            name="ck_statements_valid_file_type",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("stored_filename"),
    )
    op.create_index(op.f("ix_statements_content_hash"), "statements", ["content_hash"], unique=False)
    op.create_index(op.f("ix_statements_file_type"), "statements", ["file_type"], unique=False)
    op.create_index(op.f("ix_statements_status"), "statements", ["status"], unique=False)

    op.create_table(
        "transactions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("statement_id", sa.Uuid(), nullable=False),
        sa.Column("row_index", sa.Integer(), nullable=False),
        sa.Column("transaction_date", sa.Date(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("reference_number", sa.String(length=128), nullable=True),
        sa.Column("debit", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("credit", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("transaction_type", sa.String(length=16), nullable=False),
        sa.Column("balance", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="INR"),
        sa.Column("category", sa.String(length=64), nullable=True),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("is_duplicate", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "transaction_type IN ('debit', 'credit')",
            name="ck_transactions_valid_type",
        ),
        sa.CheckConstraint("amount >= 0", name="ck_transactions_amount_non_negative"),
        sa.CheckConstraint(
            "(debit IS NULL OR debit >= 0) AND (credit IS NULL OR credit >= 0)",
            name="ck_transactions_debit_credit_non_negative",
        ),
        sa.CheckConstraint(
            "NOT (debit IS NOT NULL AND credit IS NOT NULL AND debit > 0 AND credit > 0)",
            name="ck_transactions_not_both_debit_and_credit",
        ),
        sa.ForeignKeyConstraint(["statement_id"], ["statements.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_transactions_fingerprint"),
        "transactions",
        ["fingerprint"],
        unique=False,
    )
    op.create_index(
        op.f("ix_transactions_reference_number"),
        "transactions",
        ["reference_number"],
        unique=False,
    )
    op.create_index(
        op.f("ix_transactions_statement_id"),
        "transactions",
        ["statement_id"],
        unique=False,
    )
    op.create_index(
        "ix_transactions_statement_date",
        "transactions",
        ["statement_id", "transaction_date"],
        unique=False,
    )
    op.create_index(
        "ix_transactions_statement_row",
        "transactions",
        ["statement_id", "row_index"],
        unique=False,
    )
    op.create_index(
        op.f("ix_transactions_transaction_date"),
        "transactions",
        ["transaction_date"],
        unique=False,
    )
    op.create_index(
        op.f("ix_transactions_transaction_type"),
        "transactions",
        ["transaction_type"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_transactions_transaction_type"), table_name="transactions")
    op.drop_index(op.f("ix_transactions_transaction_date"), table_name="transactions")
    op.drop_index("ix_transactions_statement_row", table_name="transactions")
    op.drop_index("ix_transactions_statement_date", table_name="transactions")
    op.drop_index(op.f("ix_transactions_statement_id"), table_name="transactions")
    op.drop_index(op.f("ix_transactions_reference_number"), table_name="transactions")
    op.drop_index(op.f("ix_transactions_fingerprint"), table_name="transactions")
    op.drop_table("transactions")

    op.drop_index(op.f("ix_statements_status"), table_name="statements")
    op.drop_index(op.f("ix_statements_file_type"), table_name="statements")
    op.drop_index(op.f("ix_statements_content_hash"), table_name="statements")
    op.drop_table("statements")
