"""Add categorization metadata columns and analytics indexes to transactions.

Revision ID: 0003_transaction_categorization
Revises: 0002_statements_and_transactions
Create Date: 2026-12-29 10:45:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003_transaction_categorization"
down_revision: str | None = "0002_statements_and_transactions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "transactions",
        sa.Column(
            "categorization_method",
            sa.String(length=20),
            nullable=False,
            server_default="uncategorized",
        ),
    )
    op.add_column(
        "transactions",
        sa.Column("categorization_confidence", sa.Numeric(precision=4, scale=3), nullable=True),
    )
    op.add_column(
        "transactions",
        sa.Column(
            "is_category_confirmed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )

    op.create_check_constraint(
        "ck_transactions_valid_cat_method",
        "transactions",
        "categorization_method IN ('rule', 'manual', 'ai', 'uncategorized')",
    )
    op.create_check_constraint(
        "ck_transactions_valid_cat_confidence",
        "transactions",
        "categorization_confidence IS NULL OR (categorization_confidence >= 0 AND categorization_confidence <= 1)",
    )

    op.create_index(op.f("ix_transactions_category"), "transactions", ["category"], unique=False)
    op.create_index(
        op.f("ix_transactions_categorization_method"),
        "transactions",
        ["categorization_method"],
        unique=False,
    )
    op.create_index(
        "ix_transactions_category_date",
        "transactions",
        ["category", "transaction_date"],
        unique=False,
    )
    op.create_index(
        "ix_transactions_type_date",
        "transactions",
        ["transaction_type", "transaction_date"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_transactions_type_date", table_name="transactions")
    op.drop_index("ix_transactions_category_date", table_name="transactions")
    op.drop_index(op.f("ix_transactions_categorization_method"), table_name="transactions")
    op.drop_index(op.f("ix_transactions_category"), table_name="transactions")

    op.drop_constraint("ck_transactions_valid_cat_confidence", "transactions", type_="check")
    op.drop_constraint("ck_transactions_valid_cat_method", "transactions", type_="check")

    op.drop_column("transactions", "is_category_confirmed")
    op.drop_column("transactions", "categorization_confidence")
    op.drop_column("transactions", "categorization_method")
