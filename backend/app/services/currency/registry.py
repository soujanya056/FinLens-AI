"""Central ISO 4217 currency registry for FinLens AI.

Supports INR, USD, EUR, GBP, CAD, AUD, JPY, and SGD, plus explicit XXX
(unknown/ambiguous currency) so missing or ambiguous currencies never silently
default to INR.
"""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

UNKNOWN_CURRENCY = "XXX"


@dataclass(frozen=True, slots=True)
class CurrencyInfo:
    """Display and precision metadata for a single currency."""

    code: str
    symbol: str
    name: str
    decimal_places: int
    locale: str
    is_known: bool = True


SUPPORTED_CURRENCIES: tuple[CurrencyInfo, ...] = (
    CurrencyInfo(code="INR", symbol="₹", name="Indian Rupee", decimal_places=2, locale="en-IN"),
    CurrencyInfo(code="USD", symbol="$", name="US Dollar", decimal_places=2, locale="en-US"),
    CurrencyInfo(code="EUR", symbol="€", name="Euro", decimal_places=2, locale="de-DE"),
    CurrencyInfo(code="GBP", symbol="£", name="British Pound", decimal_places=2, locale="en-GB"),
    CurrencyInfo(code="CAD", symbol="CA$", name="Canadian Dollar", decimal_places=2, locale="en-CA"),
    CurrencyInfo(code="AUD", symbol="A$", name="Australian Dollar", decimal_places=2, locale="en-AU"),
    CurrencyInfo(code="JPY", symbol="¥", name="Japanese Yen", decimal_places=0, locale="ja-JP"),
    CurrencyInfo(code="SGD", symbol="S$", name="Singapore Dollar", decimal_places=2, locale="en-SG"),
)

UNKNOWN_CURRENCY_INFO = CurrencyInfo(
    code=UNKNOWN_CURRENCY,
    symbol="XXX",
    name="Unknown Currency",
    decimal_places=2,
    locale="en-US",
    is_known=False,
)

_BY_CODE: dict[str, CurrencyInfo] = {c.code: c for c in SUPPORTED_CURRENCIES}
_BY_CODE[UNKNOWN_CURRENCY] = UNKNOWN_CURRENCY_INFO

# Token map ordered cleanly for monetary amount parsing.
# Bare "$" is intentionally mapped to UNKNOWN_CURRENCY (XXX) because it is shared
# across USD, CAD, AUD, SGD, and others.
AMOUNT_CURRENCY_TOKENS: dict[str, str] = {
    "US$": "USD",
    "CA$": "CAD",
    "C$": "CAD",
    "AU$": "AUD",
    "A$": "AUD",
    "SG$": "SGD",
    "S$": "SGD",
    "JP¥": "JPY",
    "RS.": "INR",
    "RS": "INR",
    "INR": "INR",
    "USD": "USD",
    "EUR": "EUR",
    "GBP": "GBP",
    "CAD": "CAD",
    "AUD": "AUD",
    "JPY": "JPY",
    "SGD": "SGD",
    "₹": "INR",
    "€": "EUR",
    "£": "GBP",
    # Shared by JPY and CNY.
    "¥": UNKNOWN_CURRENCY,
    "$": UNKNOWN_CURRENCY,
}


def list_supported_currencies() -> list[CurrencyInfo]:
    """Return all supported known currencies in display order."""
    return list(SUPPORTED_CURRENCIES)


def is_supported_currency(code: str | None) -> bool:
    """Return True if code is one of the registered known ISO currencies."""
    if not code:
        return False
    cleaned = code.strip().upper()
    return cleaned in _BY_CODE and cleaned != UNKNOWN_CURRENCY


def normalize_currency_code(code: str | None) -> str:
    """Normalize a currency code to uppercase ISO code or XXX if missing/unknown."""
    if not code:
        return UNKNOWN_CURRENCY
    cleaned = code.strip().upper()
    return cleaned if cleaned in _BY_CODE else UNKNOWN_CURRENCY


def get_currency_info(code: str | None) -> CurrencyInfo:
    """Return CurrencyInfo for a code, falling back to UNKNOWN_CURRENCY_INFO."""
    return _BY_CODE.get(normalize_currency_code(code), UNKNOWN_CURRENCY_INFO)


def get_decimal_places(code: str | None) -> int:
    """Return standard decimal places for a currency (0 for JPY, 2 otherwise)."""
    return get_currency_info(code).decimal_places


def format_decimal_for_currency(value: Decimal, code: str | None = None) -> str:
    """Serialize a Decimal using the currency's decimal precision without float math."""
    places = get_decimal_places(code)
    quant = Decimal("1") if places == 0 else Decimal(10) ** (-places)
    return str(value.quantize(quant, rounding=ROUND_HALF_UP))
