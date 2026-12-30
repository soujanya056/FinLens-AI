"""Shared SQL filter, currency validation, and Decimal formatting helpers for analytics."""

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.statement import Transaction
from app.services.categorization.category_registry import (
    OTHER_CATEGORY,
    TRANSFER_CATEGORIES,
)

ZERO = Decimal("0.00")
TWO_PLACES = Decimal("0.01")


class AnalyticsValidationError(ValueError):
    """Raised on invalid date ranges or unsupported mixed-currency aggregation."""


def quantize_money(value: object) -> Decimal:
    """Convert numeric SQL aggregates cleanly to 2-decimal Decimal without float math."""
    if value is None:
        return ZERO
    return Decimal(str(value)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def build_base_filters(
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    statement_id: uuid.UUID | None = None,
) -> list:
    if start_date and end_date and start_date > end_date:
        raise AnalyticsValidationError("start_date must be less than or equal to end_date.")
    filters = []
    if start_date is not None:
        filters.append(Transaction.transaction_date >= start_date)
    if end_date is not None:
        filters.append(Transaction.transaction_date <= end_date)
    if statement_id is not None:
        filters.append(Transaction.statement_id == statement_id)
    return filters


def resolve_analytics_currency(
    db: Session,
    *,
    base_filters: list,
    requested_currency: str | None,
    default_currency: str,
) -> tuple[str, list[str]]:
    """Prevent silent mixed-currency aggregation across transactions."""
    available = sorted(
        db.scalars(select(Transaction.currency).where(*base_filters).distinct()).all()
    )

    if requested_currency:
        cleaned = requested_currency.strip().upper()
        return cleaned, available

    if len(available) > 1:
        raise AnalyticsValidationError(
            f"Multiple currencies present ({', '.join(available)}). "
            "Specify the 'currency' query parameter to avoid mixing currencies."
        )

    resolved = available[0] if available else default_currency.upper()
    return resolved, available


def non_transfer_condition():
    """SQL expression excluding internal/bank transfers from income & expense totals."""
    return func.coalesce(Transaction.category, OTHER_CATEGORY).notin_(list(TRANSFER_CATEGORIES))


def is_transfer_condition():
    """SQL expression matching internal/bank transfers."""
    return func.coalesce(Transaction.category, OTHER_CATEGORY).in_(list(TRANSFER_CATEGORIES))
