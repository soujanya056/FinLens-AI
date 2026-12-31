"""Add statement-level currency metadata columns, constraints, and legacy backfill.

Revision ID: 0005_statement_currency
Revises: 0004_statement_ocr_metadata
Create Date: 2026-12-31 15:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005_statement_currency"
down_revision: str | None = "0004_statement_ocr_metadata"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

VALID_CURRENCIES_SQL = "'INR', 'USD', 'EUR', 'GBP', 'CAD', 'AUD', 'JPY', 'SGD', 'XXX'"
VALID_CURRENCY_STATUS_SQL = "'detected', 'uncertain', 'unknown', 'confirmed', 'unverified'"

# Safe legacy backfill:
# - Never modifies transaction rows or amounts.
# - Never assumes legacy INR values are genuine INR.
# - Copies a statement's child transaction currency only when all child rows share
#   exactly one valid registry currency; otherwise sets 'XXX'.
# - Marks all existing statements as unverified with source 'legacy_default'.
LEGACY_BACKFILL_SQL = sa.text(
    f"""
    UPDATE statements AS s
    SET
        currency = COALESCE(
            (
                SELECT CASE
                    WHEN COUNT(DISTINCT UPPER(TRIM(t.currency))) = 1
                         AND MIN(UPPER(TRIM(t.currency))) IN ({VALID_CURRENCIES_SQL})
                    THEN MIN(UPPER(TRIM(t.currency)))
                    ELSE 'XXX'
                END
                FROM transactions AS t
                WHERE t.statement_id = s.id
            ),
            'XXX'
        ),
        currency_status = 'unverified',
        currency_source = 'legacy_default',
        currency_confidence = NULL,
        is_currency_confirmed = false
    """
)


def upgrade() -> None:
    op.add_column(
        "statements",
        sa.Column(
            "currency",
            sa.String(length=8),
            nullable=False,
            server_default="XXX",
        ),
    )
    op.add_column(
        "statements",
        sa.Column(
            "currency_status",
            sa.String(length=24),
            nullable=False,
            server_default="unknown",
        ),
    )
    op.add_column(
        "statements",
        sa.Column(
            "currency_source",
            sa.String(length=32),
            nullable=False,
            server_default="none",
        ),
    )
    op.add_column(
        "statements",
        sa.Column(
            "currency_confidence",
            sa.Numeric(precision=4, scale=3),
            nullable=True,
        ),
    )
    op.add_column(
        "statements",
        sa.Column(
            "is_currency_confirmed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )

    op.execute(LEGACY_BACKFILL_SQL)

    op.create_check_constraint(
        "ck_statements_valid_currency",
        "statements",
        f"currency IN ({VALID_CURRENCIES_SQL})",
    )
    op.create_check_constraint(
        "ck_statements_valid_currency_status",
        "statements",
        f"currency_status IN ({VALID_CURRENCY_STATUS_SQL})",
    )
    op.create_check_constraint(
        "ck_statements_valid_currency_confidence",
        "statements",
        "currency_confidence IS NULL OR (currency_confidence >= 0 AND currency_confidence <= 1)",
    )
    op.create_index(op.f("ix_statements_currency"), "statements", ["currency"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_statements_currency"), table_name="statements")
    op.drop_constraint("ck_statements_valid_currency_confidence", "statements", type_="check")
    op.drop_constraint("ck_statements_valid_currency_status", "statements", type_="check")
    op.drop_constraint("ck_statements_valid_currency", "statements", type_="check")

    op.drop_column("statements", "is_currency_confirmed")
    op.drop_column("statements", "currency_confidence")
    op.drop_column("statements", "currency_source")
    op.drop_column("statements", "currency_status")
    op.drop_column("statements", "currency")
