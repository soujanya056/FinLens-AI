"""Deterministic normalization of extracted dates, amounts, descriptions, and polarity."""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re
from typing import Any

from app.services.extraction.base_parser import (
    NormalizedTransaction,
    RawTransactionRow,
    ValidationWarning,
)
from app.services.extraction.validator import compute_transaction_fingerprint

TWO_PLACES = Decimal("0.01")
ZERO = Decimal("0.00")

# Order matters: Indian DD-MM-YYYY / DD/MM/YYYY formats are prioritized explicitly
DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%d.%m.%Y",
    "%d-%m-%y",
    "%d/%m/%y",
    "%d-%b-%Y",
    "%d %b %Y",
    "%d-%B-%Y",
    "%d %B %Y",
    "%d-%b-%y",
    "%d %b %y",
)

_CURRENCY_MAP = {
    "₹": "INR",
    "RS": "INR",
    "RS.": "INR",
    "INR": "INR",
    "$": "USD",
    "USD": "USD",
    "€": "EUR",
    "EUR": "EUR",
    "£": "GBP",
    "GBP": "GBP",
}


def parse_transaction_date(raw_value: Any) -> date | None:
    """Parse common ISO and Indian bank statement date formats safely."""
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

    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(date_part, fmt).date()
        except ValueError:
            continue

    return None


def parse_decimal_amount(raw_value: Any) -> tuple[Decimal | None, str | None, str | None]:
    """Parse a monetary cell into (Decimal, detected_marker 'debit'|'credit'|None, currency|None).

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

    marker: str | None = None
    currency: str | None = None

    # Detect trailing/leading DR or CR indicator
    marker_match = re.search(r"\b(DR|CR)\b\.?$", text, flags=re.IGNORECASE)
    if marker_match:
        marker = "debit" if marker_match.group(1).upper() == "DR" else "credit"
        text = text[: marker_match.start()].strip()

    # Detect and strip currency symbols/codes safely
    for token, code in _CURRENCY_MAP.items():
        if token.isascii():
            pattern = rf"\b{re.escape(token)}"
            if re.search(pattern, text, flags=re.IGNORECASE):
                currency = code
                text = re.sub(pattern, "", text, flags=re.IGNORECASE).strip()
        elif token in text:
            currency = code
            text = text.replace(token, "").strip()

    # Handle accounting parentheses e.g. "(500.00)" => negative
    is_paren_negative = False
    if text.startswith("(") and text.endswith(")"):
        is_paren_negative = True
        text = text[1:-1].strip()

    # Remove thousands separators and stray spaces
    cleaned = text.replace(",", "").replace(" ", "")
    if not cleaned:
        return None, marker, currency

    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        return Decimal("NaN"), marker, currency

    if not value.is_finite():
        return Decimal("NaN"), marker, currency

    if is_paren_negative:
        value = -abs(value)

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
    text = str(raw_type).strip().lower()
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


def normalize_transactions(
    raw_rows: list[RawTransactionRow],
    default_currency: str = "INR",
) -> tuple[list[NormalizedTransaction], list[ValidationWarning]]:
    """Normalize and validate extracted raw rows into typed NormalizedTransaction records."""
    normalized: list[NormalizedTransaction] = []
    warnings: list[ValidationWarning] = []
    row_index = 0

    for row in raw_rows:
        tx_date = parse_transaction_date(row.raw_date)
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
                detected_ccy = detected_ccy or bal_ccy

        raw_ccy = normalize_optional_text(row.raw_currency, max_length=8)
        currency = (raw_ccy or detected_ccy or default_currency).upper()[:8]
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
