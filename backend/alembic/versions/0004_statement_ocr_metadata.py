"""Add extraction_mode, opening_balance, and closing_balance to statements.

Revision ID: 0004_statement_ocr_metadata
Revises: 0003_transaction_categorization
Create Date: 2026-12-30 03:30:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004_statement_ocr_metadata"
down_revision: str | None = "0003_transaction_categorization"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("statements", sa.Column("extraction_mode", sa.String(length=32), nullable=True))
    op.add_column(
        "statements",
        sa.Column("opening_balance", sa.Numeric(precision=18, scale=2), nullable=True),
    )
    op.add_column(
        "statements",
        sa.Column("closing_balance", sa.Numeric(precision=18, scale=2), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("statements", "closing_balance")
    op.drop_column("statements", "opening_balance")
    op.drop_column("statements", "extraction_mode")
