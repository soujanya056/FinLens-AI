"""Deterministic normalization of extracted dates, amounts, descriptions, and polarity."""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re
from typing import Any

from app.services.currency.registry import AMOUNT_CURRENCY_TOKENS, UNKNOWN_CURRENCY
from app.services.extraction.base_parser import (
    NormalizedTransaction,
    RawTransactionRow,
    ValidationWarning,
)
from app.services.extraction.validator import compute_transaction_fingerprint

TWO_PLACES = Decimal("0.01")
ZERO = Decimal("0.00")

# Unambiguous formats. Numeric day/month forms are handled by _NUMERIC_DATE_RE.
DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d-%b-%Y",
    "%d %b %Y",
    "%d-%B-%Y",
    "%d %B %Y",
    "%d-%b-%y",
    "%d %b %y",
    "%b %d, %Y",
    "%B %d, %Y",
)
_NUMERIC_DATE_RE = re.compile(r"^(\d{1,2})([-/.])(\d{1,2})\2(\d{4}|\d{2})$")
MIN_YEAR = 1900

# Currency tokens loaded from the central currency registry.
_CURRENCY_TOKENS = AMOUNT_CURRENCY_TOKENS
_TOKEN_PATTERN = "|".join(re.escape(t) for t in sorted(_CURRENCY_TOKENS, key=len, reverse=True))
_LEADING_CURRENCY_RE = re.compile(rf"^(?:{_TOKEN_PATTERN})", re.IGNORECASE)
_TRAILING_CURRENCY_RE = re.compile(rf"(?:{_TOKEN_PATTERN})$", re.IGNORECASE)
_MARKER_RE = re.compile(r"(?<![A-Za-z])(DR|CR)\.?$", re.IGNORECASE)
# Western (1,234,567), Indian (12,34,567), space-grouped (1 234 567) or ungrouped,
# with at most two decimal places. Comma decimals are deliberately not accepted.
_NUMBER_RE = re.compile(
    r"^(?:(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,2}(?:,[0-9]{2})*,[0-9]{3}"
    r"|[0-9]+)(?:\.[0-9]{1,2})?|\.[0-9]{1,2}"
    # Space grouping needs decimals, otherwise "100 200" (two values) would merge.
    r"|[0-9]{1,3}(?: [0-9]{3})+\.[0-9]{1,2})$"
)


def parse_transaction_date(raw_value: Any, *, day_first: bool = True) -> date | None:
    """Parse a statement date. `day_first` only affects numeric day/month forms."""
    if raw_value is None:
        return None
    if isinstance(raw_value, datetime):
        return raw_value.date()
    if isinstance(raw_value, date):
        return raw_value

    text = str(raw_value).strip()
    if not text:
        return None

    # Strip trailing time component if present (e.g. "2026-01-15 10:30:00")
    date_part = text.split("T")[0].strip()
    if " " in date_part and re.match(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}\s", date_part):
        date_part = date_part.split(" ")[0]

    formats: tuple[str, ...] = DATE_FORMATS
    numeric = _NUMERIC_DATE_RE.match(date_part)
    if numeric:
        sep = numeric.group(2)
        year = "%Y" if len(numeric.group(4)) == 4 else "%y"
        order = ("%d", "%m") if day_first else ("%m", "%d")
        formats = (sep.join((*order, year)),)

    for fmt in formats:
        try:
            parsed = datetime.strptime(date_part, fmt).date()
        except ValueError:
            continue
        return parsed if parsed.year >= MIN_YEAR else None

    return None


def _date_readings(raw_value: Any) -> tuple[date | None, date | None]:
    """Return the (DD/MM, MM/DD) readings of a numeric date; (None, None) otherwise."""
    text = str(raw_value or "").strip()
    if not _NUMERIC_DATE_RE.match(text):
        return None, None
    return (
        parse_transaction_date(text, day_first=True),
        parse_transaction_date(text, day_first=False),
    )


def _resolve_date_order(raw_rows: list[RawTransactionRow]) -> tuple[bool, ValidationWarning | None]:
    """Choose DD/MM or MM/DD once for the statement. DD/MM unless MM/DD is well supported.

    MM/DD needs at least two different dates that can only be month/day, no date that
    can only be day/month, and rows in ascending or descending date order.
    """
    readings = [_date_readings(row.raw_date) for row in raw_rows]
    day_only = any(dmy and not mdy for dmy, mdy in readings)
    month_only = {mdy for dmy, mdy in readings if mdy and not dmy}
    ambiguous = any(dmy and mdy and dmy != mdy for dmy, mdy in readings)

    as_month_first = [mdy for _, mdy in readings if mdy]
    in_order = as_month_first in (
        sorted(as_month_first),
        sorted(as_month_first, reverse=True),
    )
    if len(month_only) >= 2 and not day_only and in_order:
        return False, ValidationWarning(
            code="month_first_date_order",
            message="Dates were read as month/day (MM/DD); please check them.",
        )

    # A warning is needed whenever ambiguous dates are not clearly day/month.
    if not ambiguous or (day_only and not month_only):
        return True, None
    hint = " Some dates look like month/day, so check every date." if month_only else ""
    return True, ValidationWarning(
        code="ambiguous_date_order",
        message=f"Dates could be day/month or month/day. They were read as day/month (DD/MM).{hint}",
    )


def parse_decimal_amount(raw_value: Any) -> tuple[Decimal | None, str | None, str | None]:
    """Parse a monetary cell into (Decimal, detected_marker 'debit'|'credit'|None, currency|None).

    Returns Decimal("NaN") for anything malformed or ambiguous; never guesses.
    Never uses floating-point arithmetic.
    """
    if raw_value is None:
        return None, None, None
    if isinstance(raw_value, Decimal):
        return raw_value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP), None, None
    if isinstance(raw_value, int) and not isinstance(raw_value, bool):
        return Decimal(raw_value).quantize(TWO_PLACES, rounding=ROUND_HALF_UP), None, None

    text = str(raw_value).strip()
    if not text or text in {"-", "--", "—", "N/A", "n/a", "NA", "nil", "NIL"}:
        return None, None, None
    text = re.sub(r"[\u2212\u2013\u2014]", "-", text)
    text = re.sub(r"\s", " ", text)

    marker: str | None = None
    marker_match = _MARKER_RE.search(text)
    if marker_match:
        marker = "debit" if marker_match.group(1).upper() == "DR" else "credit"
        text = text[: marker_match.start()].strip()
    text = text.removesuffix("/-").strip()  # "Rs. 500/-"

    # Peel currency tokens, signs and accounting parentheses from the outside in.
    currencies: set[str] = set()
    signs: list[str] = []
    while text:
        if match := _LEADING_CURRENCY_RE.match(text) or _TRAILING_CURRENCY_RE.search(text):
            currencies.add(_CURRENCY_TOKENS[match.group(0).upper()])
            text = (text[: match.start()] + text[match.end() :]).strip()
        elif text[0] in "+-":
            signs.append(text[0])
            text = text[1:].strip()
        elif text[-1] == "-":
            signs.append("-")
            text = text[:-1].strip()
        elif text.startswith("(") and text.endswith(")"):
            signs.append("-")
            text = text[1:-1].strip()
        else:
            break

    specific = currencies - {UNKNOWN_CURRENCY}
    currency = next(iter(specific or currencies), None)
    if not text:
        return None, marker, currency

    number = re.sub(r" ?([,.]) ?", r"\1", text).removesuffix(".")
    if len(signs) > 1 or len(specific) > 1 or not _NUMBER_RE.match(number):
        return Decimal("NaN"), marker, currency

    value = Decimal(number.replace(",", "").replace(" ", ""))
    if signs == ["-"]:
        value = -value

    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP), marker, currency


def normalize_description(raw_value: Any) -> str:
    """Preserve original narration text while normalizing excessive whitespace."""
    if raw_value is None:
        return ""
    return re.sub(r"\s+", " ", str(raw_value)).strip()


def normalize_optional_text(raw_value: Any, max_length: int = 128) -> str | None:
    """Normalize optional string fields like reference numbers."""
    if raw_value is None:
        return None
    cleaned = re.sub(r"\s+", " ", str(raw_value)).strip()
    if not cleaned or cleaned in {"-", "--", "N/A", "n/a"}:
        return None
    return cleaned[:max_length]


def _normalize_explicit_type(raw_type: Any) -> str | None:
    if raw_type is None:
        return None
    text = str(raw_type).strip(" .").lower()
    if text in {"dr", "debit", "d", "withdrawal"}:
        return "debit"
    if text in {"cr", "credit", "c", "deposit"}:
        return "credit"
    return None


def _resolve_direction_and_amounts(
    row: RawTransactionRow,
    warnings: list[ValidationWarning],
) -> tuple[str | None, Decimal | None, Decimal | None, Decimal | None, str | None]:
    """Resolve explicit debit/credit columns or signed amount without guessing ambiguity."""
    debit_val, debit_marker, debit_ccy = parse_decimal_amount(row.raw_debit)
    credit_val, credit_marker, credit_ccy = parse_decimal_amount(row.raw_credit)
    amount_val, amount_marker, amount_ccy = parse_decimal_amount(row.raw_amount)
    explicit_type = _normalize_explicit_type(row.raw_type)
    detected_ccy = debit_ccy or credit_ccy or amount_ccy

    if debit_val is not None and debit_val.is_nan():
        warnings.append(
            ValidationWarning(
                row_number=row.row_number,
                code="invalid_debit_amount",
                message="Invalid debit amount could not be parsed; row skipped.",
            )
        )
        return None, None, None, None, detected_ccy

    if credit_val is not None and credit_val.is_nan():
        warnings.append(
            ValidationWarning(
                row_number=row.row_number,
                code="invalid_credit_amount",
                message="Invalid credit amount could not be parsed; row skipped.",
            )
        )
        return None, None, None, None, detected_ccy

    if amount_val is not None and amount_val.is_nan():
        warnings.append(
            ValidationWarning(
                row_number=row.row_number,
                code="invalid_amount",
                message="Invalid transaction amount could not be parsed; row skipped.",
            )
        )
        return None, None, None, None, detected_ccy

    # Case 1: Separate debit and/or credit columns provided
    has_debit = debit_val is not None and debit_val != ZERO
    has_credit = credit_val is not None and credit_val != ZERO

    if has_debit and has_credit:
        warnings.append(
            ValidationWarning(
                row_number=row.row_number,
                code="debit_credit_conflict",
                message="Both debit and credit contain non-zero values; row skipped to avoid ambiguity.",
            )
        )
        return None, None, None, None, detected_ccy

    if has_debit and debit_val is not None:
        normalized_debit = abs(debit_val)
        return "debit", normalized_debit, None, normalized_debit, detected_ccy

    if has_credit and credit_val is not None:
        normalized_credit = abs(credit_val)
        return "credit", None, normalized_credit, normalized_credit, detected_ccy

    # Case 2: Signed / marked amount column
    if amount_val is not None and amount_val != ZERO:
        marker = amount_marker or explicit_type or debit_marker or credit_marker
        if amount_val < ZERO and marker == "credit":
            warnings.append(
                ValidationWarning(
                    row_number=row.row_number,
                    code="conflicting_transaction_direction",
                    message="Amount is negative but marked as credit; row skipped.",
                )
            )
            return None, None, None, None, detected_ccy
        if amount_val < ZERO:
            normalized_amt = abs(amount_val)
            return "debit", normalized_amt, None, normalized_amt, detected_ccy
        if marker == "debit":
            return "debit", amount_val, None, amount_val, detected_ccy
        if marker == "credit":
            return "credit", None, amount_val, amount_val, detected_ccy

        # Do NOT silently guess unsigned amounts without explicit direction
        warnings.append(
            ValidationWarning(
                row_number=row.row_number,
                code="ambiguous_transaction_direction",
                message=(
                    "Amount is unsigned and no DR/CR marker or transaction type column "
                    "was provided; row skipped rather than guessing direction."
                ),
            )
        )
        return None, None, None, None, detected_ccy

    warnings.append(
        ValidationWarning(
            row_number=row.row_number,
            code="missing_amount",
            message="Transaction row has no non-zero debit, credit, or amount value; row skipped.",
        )
    )
    return None, None, None, None, detected_ccy


def _row_currency(
    row: RawTransactionRow,
    detected_ccy: str | None,
    default_currency: str,
) -> tuple[str, ValidationWarning | None]:
    """Pick a row's currency; `default_currency` is the confirmed statement currency or XXX."""
    raw = normalize_optional_text(row.raw_currency, max_length=8)
    if raw:
        column = _CURRENCY_TOKENS.get(raw.upper(), UNKNOWN_CURRENCY)
        if column != UNKNOWN_CURRENCY:
            return column, None
        if raw not in {"$", "¥"}:
            return UNKNOWN_CURRENCY, ValidationWarning(
                row_number=row.row_number,
                code="unsupported_currency",
                message=f"Currency '{raw}' is not supported; stored as unknown (XXX).",
            )
        detected_ccy = detected_ccy or UNKNOWN_CURRENCY

    default = default_currency.upper()
    if detected_ccy is None:
        return default, None
    if detected_ccy != UNKNOWN_CURRENCY:
        return detected_ccy, None

    # A shared symbol takes the statement currency only if that currency uses it.
    amounts = (row.raw_debit, row.raw_credit, row.raw_amount, row.raw_balance, raw)
    yen = any("¥" in str(value) for value in amounts if value is not None)
    if default in ({"JPY"} if yen else {"USD", "CAD", "AUD", "SGD"}):
        return default, None
    return UNKNOWN_CURRENCY, ValidationWarning(
        row_number=row.row_number,
        code="ambiguous_currency",
        message=f"'{'¥' if yen else '$'}' does not identify the currency; stored as unknown (XXX).",
    )


def normalize_transactions(
    raw_rows: list[RawTransactionRow],
    default_currency: str = UNKNOWN_CURRENCY,
) -> tuple[list[NormalizedTransaction], list[ValidationWarning]]:
    """Normalize and validate extracted raw rows into typed NormalizedTransaction records."""
    normalized: list[NormalizedTransaction] = []
    warnings: list[ValidationWarning] = []
    row_index = 0

    # Decide day/month order once for the whole statement, not row by row.
    day_first, order_warning = _resolve_date_order(raw_rows)
    if order_warning:
        warnings.append(order_warning)

    for row in raw_rows:
        if row.amount_issue:
            warnings.append(
                ValidationWarning(
                    row_number=row.row_number,
                    code="ocr_ambiguous_amount",
                    message=f"{row.amount_issue} Row skipped; please check the statement.",
                )
            )
            continue

        if row.date_issue:
            warnings.append(row.date_issue)
            continue

        tx_date = parse_transaction_date(row.raw_date, day_first=day_first)
        if tx_date is None and any(_date_readings(row.raw_date)):
            warnings.append(
                ValidationWarning(
                    row_number=row.row_number,
                    code="conflicting_date_order",
                    message=(
                        f"Date does not fit the {'DD/MM' if day_first else 'MM/DD'} order "
                        "used for this statement; row skipped."
                    ),
                )
            )
            continue
        if tx_date is None:
            raw_date_str = "" if row.raw_date is None else str(row.raw_date).strip()
            code = "missing_date" if not raw_date_str else "invalid_date"
            warnings.append(
                ValidationWarning(
                    row_number=row.row_number,
                    code=code,
                    message=f"Row skipped due to {code.replace('_', ' ')}.",
                )
            )
            continue

        description = normalize_description(row.raw_description)
        if not description:
            warnings.append(
                ValidationWarning(
                    row_number=row.row_number,
                    code="missing_description",
                    message="Row skipped due to missing description.",
                )
            )
            continue

        tx_type, debit, credit, amount, detected_ccy = _resolve_direction_and_amounts(
            row,
            warnings,
        )
        if tx_type is None or amount is None:
            continue

        balance: Decimal | None = None
        if row.raw_balance is not None and str(row.raw_balance).strip() != "":
            parsed_bal, bal_marker, bal_ccy = parse_decimal_amount(row.raw_balance)
            if parsed_bal is not None and parsed_bal.is_nan():
                warnings.append(
                    ValidationWarning(
                        row_number=row.row_number,
                        code="invalid_balance",
                        message="Balance value could not be parsed; stored as null.",
                    )
                )
            else:
                if parsed_bal is not None and bal_marker == "debit":
                    balance = -abs(parsed_bal)
                else:
                    balance = parsed_bal
                if detected_ccy in (None, UNKNOWN_CURRENCY):
                    detected_ccy = bal_ccy or detected_ccy

        currency, currency_warning = _row_currency(row, detected_ccy, default_currency)
        if currency_warning:
            warnings.append(currency_warning)
        reference_number = normalize_optional_text(row.raw_reference, max_length=128)

        fingerprint = compute_transaction_fingerprint(
            transaction_date=tx_date,
            description=description,
            transaction_type=tx_type,
            amount=amount,
            reference_number=reference_number,
            balance=balance,
        )

        row_index += 1
        normalized.append(
            NormalizedTransaction(
                row_index=row_index,
                transaction_date=tx_date,
                description=description,
                reference_number=reference_number,
                debit=debit,
                credit=credit,
                amount=amount,
                transaction_type=tx_type,
                balance=balance,
                currency=currency,
                fingerprint=fingerprint,
                is_duplicate=False,
            )
        )

    return normalized, warnings
