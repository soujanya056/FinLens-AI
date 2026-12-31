"""Check OCR rows against the statement balances. Extracted values are never changed."""

from dataclasses import dataclass
from decimal import Decimal
import re

from app.services.extraction.base_parser import RawTransactionRow
from app.services.extraction.normalizer import parse_decimal_amount
from app.services.extraction.statement_period import find_periods, month_day

_MONEY = (
    # Whole numbers are accepted only for yen; otherwise a year or day would read as money.
    r"(?:[(+-]\s*)?(?:(?:JP¥|JPY|¥)\s*-?\s*\d[\d,]*(?:\.\d{1,2})?"
    r"|(?:(?:US\$|CA\$|C\$|AU\$|A\$|SG\$|S\$|Rs\.?|INR|USD|EUR|GBP|CAD|AUD|SGD|[₹$£€])\s*)?-?\s*"
    r"\d[\d,]*\.\d{2})\)?(?:\s*(?:CR|DR)\b)?"
)
_STATED_CLOSING_RE = re.compile(
    r"(?:(?:closing|ending)\s*balance|balance\s*(?:on|as\s*of|as\s*at)\s*"
    r"(?P<on>[A-Za-z]{3,9}\.?\s*\d{1,2}(?:,?\s*\d{4})?|\d{1,2}\s*[A-Za-z]{3,9}(?:\s*\d{4})?"
    r"|\d{1,2}/\d{1,2}(?:/\d{2,4})?))"
    rf"\s*[:-]?\s*(?P<amount>{_MONEY})",
    re.IGNORECASE,
)


def _signed(value: Decimal, marker: str | None) -> Decimal:
    return -abs(value) if marker == "debit" else value


def find_stated_closing(lines: list[str]) -> tuple[Decimal | None, bool]:
    """Return the printed closing balance, and whether printed values contradict each other.

    "Balance on <date>" counts only when the date is the statement period's last day.
    """
    readings, _ = find_periods(lines)
    ends = {(end.month, end.day) for _, end in readings.values()}
    values: set[Decimal] = set()
    for line in lines:
        for match in _STATED_CLOSING_RE.finditer(line):
            if on := match.group("on"):
                without_year = re.sub(r",?\s*(?<!/)\d{4}$", "", on.strip())
                if without_year.count("/") == 2:
                    without_year = without_year.rsplit("/", 1)[0]
                if not ends & {month_day(without_year, order) for order in (True, False)}:
                    continue
            value, marker, _ = parse_decimal_amount(match.group("amount"))
            if value is not None and value.is_finite():
                values.add(_signed(value, marker))
    if len(values) > 1:
        return None, True
    return (next(iter(values)) if values else None), False


def _row_delta(row: RawTransactionRow) -> Decimal | None:
    """Signed effect of a row on the balance, or None when it cannot be read."""
    if row.amount_issue:
        return None
    parsed = [parse_decimal_amount(v) for v in (row.raw_debit, row.raw_credit, row.raw_amount)]
    if any(value is not None and not value.is_finite() for value, _, _ in parsed):
        return None
    (debit, _, _), (credit, _, _), (amount, marker, _) = parsed
    if debit and credit:
        return None
    if debit:
        return -abs(debit)
    if credit:
        return abs(credit)
    if amount and marker:
        return abs(amount) if marker == "credit" else -abs(amount)
    return amount if amount and amount < 0 else None


@dataclass(slots=True)
class Reconciliation:
    reconciled: bool | None  # None: not enough balances to check
    usable_rows: int
    mismatches: int


def reconcile(
    rows: list[RawTransactionRow],
    opening: Decimal | None,
    stated_closing: Decimal | None,
    conflicting_closing: bool = False,
) -> Reconciliation:
    running = opening
    usable = mismatches = 0
    anchored = False
    for row in rows:
        delta = _row_delta(row)
        balance, marker, _ = parse_decimal_amount(row.raw_balance)
        expected = running + delta if running is not None and delta is not None else None
        anchored = balance is not None and balance.is_finite()
        consistent = delta is not None
        if anchored:
            actual = _signed(balance, marker)
            consistent = consistent and (expected is None or expected == actual)
            running = actual
        else:
            running = expected
        if not consistent:
            mismatches += 1
        elif row.raw_date and row.raw_description and not row.date_issue:
            usable += 1

    if opening is None or not rows or (stated_closing is None and not anchored):
        reconciled = None
    else:
        reconciled = (
            mismatches == 0
            and not conflicting_closing
            and (stated_closing is None or running == stated_closing)
        )
    return Reconciliation(reconciled, usable, mismatches)
