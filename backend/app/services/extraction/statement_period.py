"""Infer the year of year-less transaction dates from the printed statement period.

A year is only filled in when the period is readable and consistent and places the
date exactly once. Otherwise the row is flagged; nothing is taken from today's date.
"""

from datetime import date
import re

from app.services.extraction.base_parser import RawTransactionRow, ValidationWarning

_MONTHS = (
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
)
_MAX_PERIOD_DAYS = 366

_NUMERIC_YEARLESS_RE = re.compile(r"(\d{1,2})[/-](\d{1,2})")
_DAY_MONTH_RE = re.compile(r"(\d{1,2})[\s-]?([A-Za-z]{3,9})\.?")
_MONTH_DAY_RE = re.compile(r"([A-Za-z]{3,9})\.?[\s-]?(\d{1,2})")
YEARLESS_PREFIX_RE = re.compile(
    r"^\s*(\d{1,2}/\d{1,2}(?![\d/.-])"
    r"|(?:\d{1,2}[\s-][A-Za-z]{3}|[A-Za-z]{3}\s\d{1,2})\b(?!\s*,?\s*\d{4}))"
)

_PERIOD_LABEL_RE = re.compile(
    r"(?:statement\s*(?:period|from|dates)|for\s*the\s*period|\bperiod\s*:)\s*:?\s*(?:from)?\s*",
    re.IGNORECASE,
)
_PERIOD_DATE = (
    r"(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/.-]\d{1,2}[/.-](?:\d{4}|\d{2})"
    r"|\d{1,2}[\s-]*[A-Za-z]{3,9}[\s,.-]*\d{4}|[A-Za-z]{3,9}[\s.]*\d{1,2}[\s,]*\d{4})"
)
_PERIOD_RE = re.compile(
    rf"({_PERIOD_DATE})\s*(?:to|through|thru|-|–|—)\s*({_PERIOD_DATE})", re.IGNORECASE
)

Period = tuple[date, date]


def _month_number(name: str) -> int | None:
    name = name.lower().rstrip(".")
    for number, month in enumerate(_MONTHS, start=1):
        if len(name) >= 3 and (month.startswith(name) or (name == "sept" and number == 9)):
            return number
    return None


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def month_day(text: str, day_first: bool) -> tuple[int, int] | None:
    """Read a year-less date as (month, day), or None if it is not one."""
    text = text.strip()
    if match := _NUMERIC_YEARLESS_RE.fullmatch(text):
        first, second = int(match.group(1)), int(match.group(2))
        day, month = (first, second) if day_first else (second, first)
    elif match := _DAY_MONTH_RE.fullmatch(text):
        day, month = int(match.group(1)), _month_number(match.group(2)) or 0
    elif match := _MONTH_DAY_RE.fullmatch(text):
        day, month = int(match.group(2)), _month_number(match.group(1)) or 0
    else:
        return None
    # 2000 is a leap year, so 29 February is accepted here and checked per year later.
    return (month, day) if _safe_date(2000, month, day) else None


def is_yearless_date(text: str) -> bool:
    return any(month_day(text, order) for order in (True, False))


def _parse_period_date(text: str, day_first: bool) -> date | None:
    if match := re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", text):
        return _safe_date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    if match := re.fullmatch(r"(\d{1,2})([/.-])(\d{1,2})\2(\d{4}|\d{2})", text):
        first, second, year = int(match.group(1)), int(match.group(3)), int(match.group(4))
        day, month = (first, second) if day_first else (second, first)
    elif match := re.fullmatch(r"(\d{1,2})[\s-]*([A-Za-z]+)[\s,.-]*(\d{4})", text):
        day, month, year = int(match.group(1)), _month_number(match.group(2)) or 0, int(match.group(3))
    elif match := re.fullmatch(r"([A-Za-z]+)[\s.]*(\d{1,2})[\s,]*(\d{4})", text):
        day, month, year = int(match.group(2)), _month_number(match.group(1)) or 0, int(match.group(3))
    else:
        return None
    return _safe_date(year + 2000 if year < 100 else year, month, day)


def find_periods(lines: list[str]) -> tuple[dict[bool, Period], bool]:
    """Return usable readings keyed by day_first, and whether any period label was seen."""
    found: list[tuple[str, str]] = []
    labelled = False
    for line in lines:
        if label := _PERIOD_LABEL_RE.search(line):
            labelled = True
            if match := _PERIOD_RE.match(line, label.end()):
                found.append((match.group(1), match.group(2)))

    readings: dict[bool, Period] = {}
    for day_first in (True, False):
        parsed = {
            (_parse_period_date(a, day_first), _parse_period_date(b, day_first)) for a, b in found
        }
        if len(parsed) != 1:  # none found, or different periods on different pages
            continue
        start, end = next(iter(parsed))
        if start and end and 0 <= (end - start).days <= _MAX_PERIOD_DAYS:
            readings[day_first] = (start, end)
    return readings, labelled


def _dates_in_period(text: str, day_first: bool, period: Period) -> list[date]:
    parts = month_day(text, day_first)
    if not parts:
        return []
    start, end = period
    candidates = (_safe_date(year, *parts) for year in range(start.year, end.year + 1))
    return [d for d in candidates if d and start <= d <= end]


def _choose_order(
    texts: list[str], readings: dict[bool, Period]
) -> tuple[bool, ValidationWarning | None]:
    """Apply the statement-wide DD/MM versus MM/DD rule, constrained by the period."""
    numeric = [t for t in texts if _NUMERIC_YEARLESS_RE.fullmatch(t)]
    day_first = next(iter(readings))
    ambiguous = False
    if len(readings) == 2:
        fits = {
            order: {t for t in numeric if _dates_in_period(t, order, readings[order])}
            for order in (True, False)
        }
        only_day_first = fits[True] - fits[False]
        only_month_first = fits[False] - fits[True]
        day_first = not (len(only_month_first) >= 2 and not only_day_first)
        ambiguous = not (only_day_first and not only_month_first) and any(
            month_day(t, True) != month_day(t, False) for t in fits[True] & fits[False]
        )
        ambiguous = day_first and (ambiguous or bool(only_month_first))

    if numeric and not day_first:
        return day_first, ValidationWarning(
            code="month_first_date_order",
            message="Dates were read as month/day (MM/DD); please check them.",
        )
    if numeric and ambiguous:
        return day_first, ValidationWarning(
            code="ambiguous_date_order",
            message="Dates could be day/month or month/day. They were read as day/month (DD/MM).",
        )
    return day_first, None


def apply_statement_period(
    rows: list[RawTransactionRow], lines: list[str]
) -> list[ValidationWarning]:
    """Replace year-less row dates with full ISO dates, or record why that was not possible."""
    pending = [r for r in rows if r.raw_date and is_yearless_date(str(r.raw_date))]
    if not pending:
        return []

    readings, labelled = find_periods(lines)
    if not readings:
        code = "invalid_statement_period" if labelled else "missing_statement_period"
        problem = (
            "the statement period is unreadable or inconsistent"
            if labelled
            else "no statement period was found"
        )
        for row in pending:
            row.date_issue = ValidationWarning(
                row_number=row.row_number,
                code=code,
                message=f"Date has no year and {problem}; row skipped.",
            )
        return []

    day_first, warning = _choose_order([str(r.raw_date).strip() for r in pending], readings)
    for row in pending:
        matches = _dates_in_period(str(row.raw_date), day_first, readings[day_first])
        if len(matches) == 1:
            row.raw_date = matches[0].isoformat()
            continue
        code = "ambiguous_statement_year" if matches else "date_outside_statement_period"
        row.date_issue = ValidationWarning(
            row_number=row.row_number,
            code=code,
            message=(
                "Date fits the statement period in more than one year; row skipped."
                if matches
                else "Date is outside the statement period; row skipped."
            ),
        )
    return [warning] if warning else []
