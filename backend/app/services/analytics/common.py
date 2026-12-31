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
from app.services.currency.registry import (
    SUPPORTED_CURRENCIES,
    UNKNOWN_CURRENCY,
    get_currency_info,
    get_decimal_places,
    is_supported_currency,
)

ZERO = Decimal("0.00")
TWO_PLACES = Decimal("0.01")


class AnalyticsValidationError(ValueError):
    """Raised on invalid date ranges or unsupported mixed-currency aggregation."""


class CurrencyFilterValidationError(AnalyticsValidationError):
    """Raised when an unsupported currency code is passed as a query filter (HTTP 422)."""


def quantize_money(value: object) -> Decimal:
    """Convert numeric SQL aggregates cleanly to 2-decimal Decimal without float math."""
    if value is None:
        return ZERO
    return Decimal(str(value)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def quantize_for_currency(value: object, currency: str | None) -> Decimal:
    """Convert numeric SQL aggregates to currency-specific Decimal precision (0 for JPY, 2 else)."""
    places = get_decimal_places(currency)
    quant = Decimal("1") if places == 0 else Decimal(10) ** (-places)
    if value is None:
        return Decimal("0").quantize(quant)
    return Decimal(str(value)).quantize(quant, rounding=ROUND_HALF_UP)


def validate_analytics_currency_filter(currency: str | None) -> str | None:
    """Validate an optional currency query filter against the central registry.

    Accepts all supported ISO currencies plus XXX (unknown) so users can inspect
    unknown-currency transactions. Rejects everything else with HTTP 422.
    """
    if currency is None:
        return None
    cleaned = currency.strip().upper()
    if cleaned == UNKNOWN_CURRENCY or is_supported_currency(cleaned):
        return cleaned
    allowed = ", ".join([*(c.code for c in SUPPORTED_CURRENCIES), UNKNOWN_CURRENCY])
    raise CurrencyFilterValidationError(
        f"Unsupported currency code '{currency}'. Allowed values: {allowed}."
    )


def build_currency_display_meta(currency_code: str) -> dict[str, object]:
    """Return display metadata from the central currency registry."""
    info = get_currency_info(currency_code)
    return {
        "currency": info.code,
        "symbol": info.symbol,
        "name": info.name,
        "decimal_places": info.decimal_places,
        "is_known": info.is_known,
    }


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
    default_currency: str = UNKNOWN_CURRENCY,
) -> tuple[str, list[str]]:
    """Prevent silent mixed-currency aggregation across transactions."""
    validated_request = validate_analytics_currency_filter(requested_currency)
    available = sorted(
        db.scalars(select(Transaction.currency).where(*base_filters).distinct()).all()
    )

    if validated_request is not None:
        return validated_request, available

    if len(available) > 1:
        raise AnalyticsValidationError(
            f"Multiple currencies present ({', '.join(available)}). "
            "Specify the 'currency' query parameter to avoid mixing currencies."
        )

    # Never silently fall back to INR when no matching rows exist.
    resolved = available[0] if available else UNKNOWN_CURRENCY
    return resolved, available


def non_transfer_condition():
    """SQL expression excluding internal/bank transfers from income & expense totals."""
    return func.coalesce(Transaction.category, OTHER_CATEGORY).notin_(list(TRANSFER_CATEGORIES))


def is_transfer_condition():
    """SQL expression matching internal/bank transfers."""
    return func.coalesce(Transaction.category, OTHER_CATEGORY).in_(list(TRANSFER_CATEGORIES))
