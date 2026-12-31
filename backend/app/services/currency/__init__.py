"""Centralized multi-currency registry and evidence-based detection."""

from app.services.currency.detector import (
    CurrencyDetectionResult,
    CurrencyStatus,
    detect_statement_currency,
)
from app.services.currency.registry import (
    CurrencyInfo,
    SUPPORTED_CURRENCIES,
    UNKNOWN_CURRENCY,
    UNKNOWN_CURRENCY_INFO,
    format_decimal_for_currency,
    get_currency_info,
    get_decimal_places,
    is_supported_currency,
    list_supported_currencies,
    normalize_currency_code,
)

__all__ = [
    "CurrencyDetectionResult",
    "CurrencyInfo",
    "CurrencyStatus",
    "SUPPORTED_CURRENCIES",
    "UNKNOWN_CURRENCY",
    "UNKNOWN_CURRENCY_INFO",
    "detect_statement_currency",
    "format_decimal_for_currency",
    "get_currency_info",
    "get_decimal_places",
    "is_supported_currency",
    "list_supported_currencies",
    "normalize_currency_code",
]
