"""Evidence-based statement currency detector.

Rules:
- Never silently default to INR.
- Never assume bare '$' means USD without explicit corroborating evidence.
- Never guess currency solely from a city/country name when no currency code or symbol
  is printed on the statement (e.g. transaction.pdf has no currency code/symbol -> XXX).
- Conflicting currency codes never pick one silently; they return XXX (uncertain).
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal
import re
from typing import Literal

from app.services.currency.registry import (
    AMOUNT_CURRENCY_TOKENS,
    SUPPORTED_CURRENCIES,
    UNKNOWN_CURRENCY,
    is_supported_currency,
)

CurrencyStatus = Literal["detected", "uncertain", "unknown", "confirmed", "unverified"]

_SUPPORTED_CODES = tuple(c.code for c in SUPPORTED_CURRENCIES)
_CODES_PATTERN = "|".join(_SUPPORTED_CODES)

# High-confidence labelled ISO currency declarations in statement headers/columns
# e.g. "Currency: USD", "Account Currency: EUR", "Amounts in SGD", "Balance (JPY)"
_LABELLED_ISO_RE = re.compile(
    rf"(?:\b(?:account\s*)?(?:currency|ccy|curr|denominated\s*in|amounts?\s*in)\s*[:=\-]?\s*\(?({_CODES_PATTERN})\b\)?"
    rf"|\(\s*({_CODES_PATTERN})\s*\))",
    re.IGNORECASE,
)

# Standalone uppercase ISO codes appearing in text lines (whole-word)
_STANDALONE_ISO_RE = re.compile(rf"\b({_CODES_PATTERN})\b")
# A code written against a money value, e.g. "USD 1,000.00" or "1,000.00 SGD"
_MONEY_VALUE = r"\d[\d,]*\.\d{2}"
_AMOUNT_ISO_RE = re.compile(
    rf"(?<![A-Za-z])(?:({_CODES_PATTERN})\s*[-+(]?\s*{_MONEY_VALUE}|{_MONEY_VALUE}\s*\)?\s*({_CODES_PATTERN})(?![A-Za-z]))"
)
# Lines that start with a date are transaction rows, not statement headers
_TRANSACTION_LINE_RE = re.compile(
    r"^\s*(?:\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[/-]\d{1,2}(?![\d.])"
    r"|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|\d{1,2}[\s-][A-Za-z]{3}\b)"
)

# Unambiguous currency symbols/prefixed dollar signs. The look-behind keeps
# "US$" from also matching "S$", and "CA$" from also matching "A$".
_UNAMBIGUOUS_SYMBOLS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(("(?<![A-Za-z])" if token[0].isalpha() else "") + re.escape(token)), code)
    for token, code in (
        ("US$", "USD"),
        ("CA$", "CAD"),
        ("AU$", "AUD"),
        ("SG$", "SGD"),
        ("JP¥", "JPY"),
        ("C$", "CAD"),
        ("A$", "AUD"),
        ("S$", "SGD"),
        ("₹", "INR"),
        ("€", "EUR"),
        ("£", "GBP"),
    )
)
_RS_RE = re.compile(r"(?<![A-Za-z])Rs\.?(?=\s*\d)", re.IGNORECASE)
_YUAN_CONFLICT_RE = re.compile(r"\b(CNY|RMB)\b|CN¥", re.IGNORECASE)

# Bare '$' NOT preceded by US/CA/AU/SG/C/A/S/HK/NZ/MX/NT
_BARE_DOLLAR_RE = re.compile(r"(?<![A-Za-z])\$(?=\s*[-+(]?\s*\d)|\(\s*\$\s*\)")
_BARE_YEN_RE = re.compile(r"(?<![A-Za-z])¥")
_DOLLAR_CURRENCIES = ("USD", "CAD", "AUD", "SGD")

# Matches spaced or OCR-squashed US state + 5-digit (or ZIP+4) postal code after a comma,
# e.g. ", Tx 12345-6789". The comma and capitalisation keep words such as "in" out.
_US_STATE_CODES = (
    "AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|"
    "MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|"
    "SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|DC"
).split("|")
_US_STATE_PATTERN = "|".join([*_US_STATE_CODES, *(s.title() for s in _US_STATE_CODES)])
_US_ADDRESS_ZIP_RE = re.compile(rf",\s*(?:{_US_STATE_PATTERN})\.?\s*\d{{5}}(?:-\d{{4}})?\b")

# Corroborating region tokens for bare '$' ONLY (never used without a printed '$')
_NON_US_DOLLAR_CLUES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("CAD", re.compile(r"\b(interac|chequing)\b|[ABCEGHJ-NPRSTVXY]\d[ABCEGHJ-NPRSTV-Z]\s*\d[ABCEGHJ-NPRSTV-Z]\d", re.IGNORECASE)),
    ("AUD", re.compile(r"\b(bsb|eftpos|bpay|abn)\b", re.IGNORECASE)),
    ("SGD", re.compile(r"\b(paynow|nets|cpf|uob|dbs|ocbc)\b", re.IGNORECASE)),
)


@dataclass(frozen=True, slots=True)
class CurrencyDetectionResult:
    """Result of evidence-based currency detection for a statement."""

    code: str
    status: CurrencyStatus
    source: str
    confidence: Decimal
    evidence: str | None = None
    ambiguous_candidates: tuple[str, ...] = ()

    def to_metadata(self) -> dict[str, object]:
        return {
            "code": self.code,
            "status": self.status,
            "source": self.source,
            "confidence": str(self.confidence),
            "evidence": self.evidence,
            "ambiguous_candidates": list(self.ambiguous_candidates),
        }


def _find_labelled_iso_codes(lines: Sequence[str]) -> set[str]:
    found: set[str] = set()
    for line in lines:
        for match in _LABELLED_ISO_RE.finditer(line):
            code = (match.group(1) or match.group(2) or "").upper()
            if is_supported_currency(code):
                found.add(code)
    return found


def _find_codes(pattern: re.Pattern[str], texts: Sequence[str]) -> set[str]:
    return {
        next(group for group in match.groups() if group)
        for text in texts
        for match in pattern.finditer(text)
    }


def _find_unambiguous_symbols(texts: Sequence[str]) -> set[str]:
    found = {
        code for text in texts for pattern, code in _UNAMBIGUOUS_SYMBOLS if pattern.search(text)
    }
    if any(_RS_RE.search(text) for text in texts):
        found.add("INR")
    return found


def _has_bare_yen(texts: Sequence[str]) -> bool:
    return any(_BARE_YEN_RE.search(t) and not _YUAN_CONFLICT_RE.search(t) for t in texts)


def _has_bare_dollar(texts: Sequence[str]) -> bool:
    return any(_BARE_DOLLAR_RE.search(t) for t in texts)


def _header_lines(lines: Sequence[str], descriptions: Sequence[str]) -> list[str]:
    """Drop transaction rows and their wrapped descriptions; they can mention any currency."""
    joined = " ".join(descriptions)
    return [
        line
        for line in lines
        if not _TRANSACTION_LINE_RE.match(line)
        and not any(line == d for d in descriptions)
        and not (len(line) >= 6 and line in joined)
    ]


def _conflict_result(codes: set[str], source: str) -> CurrencyDetectionResult:
    ordered = tuple(sorted(codes))
    return CurrencyDetectionResult(
        code=UNKNOWN_CURRENCY,
        status="uncertain",
        source=source,
        confidence=Decimal("0.000"),
        evidence=f"Conflicting currency indicators detected: {', '.join(ordered)}",
        ambiguous_candidates=ordered,
    )


def detect_statement_currency(
    lines: Sequence[str] = (),
    *,
    row_currencies: Iterable[str | None] = (),
    amount_texts: Iterable[str | None] = (),
    descriptions: Iterable[str | None] = (),
) -> CurrencyDetectionResult:
    """Detect statement currency strictly from actual statement evidence.

    Only labels, currency columns, codes written against amounts and unambiguous
    symbols give "detected". Everything else is at most a proposal to confirm.
    """
    cleaned_lines = [line.strip() for line in lines if line and line.strip()]
    cells = [t.strip() for t in amount_texts if t and t.strip()]
    header = _header_lines(
        cleaned_lines, [d.strip() for d in descriptions if d and d.strip()]
    )
    texts = [*header, *cells]

    column_codes = {
        AMOUNT_CURRENCY_TOKENS.get(c.strip().upper(), UNKNOWN_CURRENCY)
        for c in row_currencies
        if c and c.strip()
    } - {UNKNOWN_CURRENCY}

    # All strong evidence is collected before deciding, so disagreements are not hidden.
    strong: tuple[tuple[str, str, str, set[str]], ...] = (
        ("explicit_code", "0.980", "statement header/label", _find_labelled_iso_codes(header)),
        ("transaction_column", "0.960", "transaction currency column", column_codes),
        (
            "header_currency",
            "0.920",
            "code written against an amount",
            _find_codes(_AMOUNT_ISO_RE, header) | _find_codes(_STANDALONE_ISO_RE, cells),
        ),
        ("header_symbol", "0.900", "currency symbol", _find_unambiguous_symbols(texts)),
    )
    codes = set().union(*(found for *_, found in strong))
    if len(codes) > 1:
        return _conflict_result(codes, "conflict")

    has_dollar = _has_bare_dollar(texts)
    has_yen = _has_bare_yen(texts)
    if codes:
        code = next(iter(codes))
        if (has_dollar and code not in _DOLLAR_CURRENCIES) or (has_yen and code != "JPY"):
            return _conflict_result(
                codes | ({"$"} if has_dollar else set()) | ({"¥"} if has_yen else set()),
                "conflict",
            )
        source, confidence, origin, _ = next(item for item in strong if item[3])
        return CurrencyDetectionResult(
            code=code,
            status="detected",
            source=source,
            confidence=Decimal(confidence),
            evidence=f"Currency '{code}' from {origin}.",
        )

    # A bare mention such as "CAD Design Studio" is only a proposal.
    mentioned = _find_codes(_STANDALONE_ISO_RE, header)
    if has_dollar:
        mentioned &= set(_DOLLAR_CURRENCIES)
    if len(mentioned) > 1:
        return _conflict_result(mentioned, "conflict")
    if mentioned:
        code = next(iter(mentioned))
        return CurrencyDetectionResult(
            code=code,
            status="uncertain",
            source="header_mention",
            confidence=Decimal("0.500"),
            evidence=f"'{code}' is mentioned on the statement but not as its currency; please confirm.",
            ambiguous_candidates=(code,),
        )

    # Bare '¥' is shared by JPY and CNY: propose JPY for confirmation.
    if has_yen:
        return CurrencyDetectionResult(
            code="JPY",
            status="uncertain",
            source="ambiguous_symbol",
            confidence=Decimal("0.700"),
            evidence="Symbol '¥' detected without ISO code (shared by JPY/CNY); please confirm.",
            ambiguous_candidates=("JPY",),
        )

    # Bare '$' is shared by USD, CAD, AUD, SGD and others.
    if has_dollar:
        joined = "\n".join(cleaned_lines)
        regions = {code for code, pattern in _NON_US_DOLLAR_CLUES if pattern.search(joined)}
        if _US_ADDRESS_ZIP_RE.search(joined):
            regions.add("USD")
        if len(regions) == 1:
            code = next(iter(regions))
            return CurrencyDetectionResult(
                code=code,
                status="uncertain",
                source="header_symbol_with_region",
                confidence=Decimal("0.800"),
                evidence=(
                    f"Symbol '$' corroborated by {code} statement region/banking indicators; "
                    "please confirm currency."
                ),
                ambiguous_candidates=_DOLLAR_CURRENCIES,
            )
        return CurrencyDetectionResult(
            code=UNKNOWN_CURRENCY,
            status="uncertain",
            source="ambiguous_symbol",
            confidence=Decimal("0.000"),
            evidence="Symbol '$' is shared by multiple currencies (USD, CAD, AUD, SGD); please select currency.",
            ambiguous_candidates=_DOLLAR_CURRENCIES,
        )

    # No currency code or symbol: explicit UNKNOWN (never guess from location alone).
    return CurrencyDetectionResult(
        code=UNKNOWN_CURRENCY,
        status="unknown",
        source="none",
        confidence=Decimal("0.000"),
        evidence="No currency code or currency symbol found on statement.",
    )
