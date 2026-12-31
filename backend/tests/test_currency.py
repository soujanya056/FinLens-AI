"""Phase 4B: currency registry, evidence-based detection and normalization."""

from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings, get_settings
from app.main import app
from app.services.currency.detector import detect_statement_currency as detect
from app.services.currency.registry import (
    format_decimal_for_currency,
    get_decimal_places,
    list_supported_currencies,
    normalize_currency_code,
)
from app.services.extraction.base_parser import RawTransactionRow
from app.services.extraction.normalizer import normalize_transactions
from app.services.extraction.reconciliation import find_stated_closing
from app.services.statement_service import resolve_statement_currency

CODES = ["INR", "USD", "EUR", "GBP", "CAD", "AUD", "JPY", "SGD"]
SYMBOLS = [
    ("INR", "₹"), ("INR", "Rs."), ("USD", "US$"), ("EUR", "€"), ("GBP", "£"),
    ("CAD", "CA$"), ("CAD", "C$"), ("AUD", "A$"), ("AUD", "AU$"), ("JPY", "JP¥"),
    ("SGD", "S$"), ("SGD", "SG$"),
]


def test_registry_has_exactly_the_eight_currencies_and_xxx() -> None:
    assert sorted(c.code for c in list_supported_currencies()) == sorted(CODES)
    assert normalize_currency_code("chf") == normalize_currency_code(None) == "XXX"
    assert get_decimal_places("JPY") == 0 and get_decimal_places("SGD") == 2
    assert format_decimal_for_currency(Decimal("1234.00"), "JPY") == "1234"


@pytest.mark.parametrize("code", CODES)
def test_labelled_code_is_detected(code: str) -> None:
    for line in (f"Currency: {code}", f"Date Description Balance ({code})"):
        result = detect([line])
        assert (result.code, result.status) == (code, "detected")


@pytest.mark.parametrize("code", CODES)
def test_column_value_and_amount_adjacent_code_are_detected(code: str) -> None:
    assert detect(row_currencies=[code]).code == code
    assert detect([f"Opening balance {code} 1,000.00"]).status == "detected"
    assert detect(amount_texts=[f"{code} 10.00"]).code == code


@pytest.mark.parametrize(("code", "symbol"), SYMBOLS)
def test_unambiguous_symbol_is_detected(code: str, symbol: str) -> None:
    result = detect(amount_texts=[f"{symbol} 10.00", f"{symbol}2,500.00"])
    assert (result.code, result.status) == (code, "detected")


@pytest.mark.parametrize(("code", "symbol"), SYMBOLS)
def test_symbol_sets_row_currency(code: str, symbol: str) -> None:
    transactions, _ = normalize_transactions(
        [RawTransactionRow(1, "2026-01-02", "Shop", raw_debit=f"{symbol}10.00")]
    )
    assert transactions[0].currency == code


@pytest.mark.parametrize(
    "line",
    [
        "CAD Design Studio LLC",
        "Licence renewal for USD account services",
        "SGD enquiries welcome",
        "EUR",
    ],
)
def test_bare_mention_of_a_code_is_never_confirmed(line: str) -> None:
    assert detect([line]).status != "detected"


@pytest.mark.parametrize(
    ("line", "description"),
    [
        ("2026-01-02 USD TRANSFER 5.00 90.00", "USD TRANSFER"),
        ("06/02 Fee (EUR) 5.00", "Fee (EUR)"),
        ("Currency: GBP 12.00 conversion", "Currency: GBP 12.00 conversion"),
        ("2 Jan 2026 Paid € 4.00 abroad 5.00", "Paid € 4.00 abroad"),
    ],
)
def test_transaction_text_is_not_statement_currency(line: str, description: str) -> None:
    result = detect([line], descriptions=[description])
    assert (result.code, result.status) == ("XXX", "unknown")


@pytest.mark.parametrize(
    ("lines", "kwargs"),
    [
        (["Currency: USD", "Currency: CAD"], {}),
        (["Currency: INR"], {"amount_texts": ["€5.00"]}),
        (["Currency: INR"], {"amount_texts": ["$5.00"]}),
        (["Currency: USD"], {"amount_texts": ["¥500"]}),
        ([], {"row_currencies": ["USD", "SGD"]}),
        ([], {"amount_texts": ["US$1.00", "A$1.00"]}),
    ],
)
def test_conflicting_evidence_is_unknown(lines: list, kwargs: dict) -> None:
    result = detect(lines, **kwargs)
    assert (result.code, result.status) == ("XXX", "uncertain")


@pytest.mark.parametrize("amount", ["$5.00", "-$5.00", "$(5.00)"])
def test_bare_dollar_alone_is_ambiguous(amount: str) -> None:
    result = detect(amount_texts=[amount])
    assert (result.code, result.status) == ("XXX", "uncertain")
    assert set(result.ambiguous_candidates) == {"USD", "CAD", "AUD", "SGD"}


@pytest.mark.parametrize(
    ("clue", "proposed"),
    [
        ("Austin City, Tx 12345-6789", "USD"),
        ("AustinCity,Tx12345-6789", "USD"),
        ("Interac purchase", "CAD"),
        ("BSB 062-000", "AUD"),
        ("PayNow transfer", "SGD"),
    ],
)
def test_bare_dollar_with_regional_clue_stays_uncertain(clue: str, proposed: str) -> None:
    result = detect([clue, "Total $5.00"])
    assert (result.code, result.status) == (proposed, "uncertain")


@pytest.mark.parametrize(
    "noise", ["Invoice paid in 12345", "Account 00005-1234", "Sent to me 54321", "Order or 10001"]
)
def test_digits_after_ordinary_words_are_not_a_us_address(noise: str) -> None:
    assert detect([noise, "Total $5.00"]).code == "XXX"


def test_bare_yen_is_only_a_proposal() -> None:
    result = detect(amount_texts=["¥500"])
    assert (result.code, result.status) == ("JPY", "uncertain")
    rows = [RawTransactionRow(1, "2026-01-02", "Shop", raw_debit="¥500")]
    assert normalize_transactions(rows)[0][0].currency == "XXX"
    assert normalize_transactions(rows, default_currency="JPY")[0][0].currency == "JPY"


@pytest.mark.parametrize("lines", [["JOHN JONES", "TORONTO ON M6K 1V2", "Chequing Interac"], []])
def test_no_symbol_or_code_is_unknown_whatever_the_location(lines: list) -> None:
    result = detect(lines, amount_texts=["10.00"])
    assert (result.code, result.status) == ("XXX", "unknown")


def _row(**kwargs) -> RawTransactionRow:
    return RawTransactionRow(1, "2026-01-02", "Shop", **{"raw_debit": "10.00", **kwargs})


def test_missing_currency_is_never_inr_and_adds_no_row_warning() -> None:
    transactions, warnings = normalize_transactions([_row()])
    assert transactions[0].currency == "XXX" and warnings == []


@pytest.mark.parametrize(("value", "stored"), [("₹", "INR"), ("Rs.", "INR"), ("sgd", "SGD"), ("CHF", "XXX"), ("$", "XXX")])
def test_currency_column_values(value: str, stored: str) -> None:
    transactions, _ = normalize_transactions([_row(raw_currency=value)], default_currency="INR")
    assert transactions[0].currency == stored


def test_confirmed_dollar_statement_applies_to_dollar_rows_only() -> None:
    rows = [_row(raw_debit="$10.00")]
    assert normalize_transactions(rows, default_currency="SGD")[0][0].currency == "SGD"
    transactions, warnings = normalize_transactions(rows, default_currency="INR")
    assert transactions[0].currency == "XXX"
    assert [w.code for w in warnings] == ["ambiguous_currency"]


@pytest.mark.parametrize(
    ("status", "code", "default", "warning"),
    [
        ("detected", "INR", "INR", None),
        ("uncertain", "USD", "XXX", "currency_needs_confirmation"),
        ("uncertain", "XXX", "XXX", "unknown_currency"),
        ("unknown", "XXX", "XXX", "unknown_currency"),
    ],
)
def test_only_detected_currency_is_applied(status, code, default, warning) -> None:
    applied, notice = resolve_statement_currency({"status": status, "code": code})
    assert applied == default and (notice.code if notice else None) == warning
    if code == "USD":
        assert "USD" in notice.message and "confirm" in notice.message.lower()


def test_date_after_closing_balance_label_is_not_the_amount() -> None:
    assert find_stated_closing(["Closing Balance: 30/06/2022 1,234.00"])[0] is None
    assert find_stated_closing(["Closing Balance as of 2022"])[0] is None
    assert find_stated_closing(["Closing Balance JPY 12,500"])[0] == Decimal("12500")


def test_trans1_shape_proposes_usd_without_confirming_it() -> None:
    result = detect(
        [
            "Austin City, Tx 12345-6789 Statement Period: 06/01/2022 to 06/30/2022",
            "Balance on June 1: $34,572.23",
            "06/01 Rent Bill 670.00 33,902.23",
        ],
        amount_texts=["670.00", "33,902.23"],
        descriptions=["Rent Bill"],
    )
    assert (result.code, result.status) == ("USD", "uncertain")


def test_transaction_pdf_shape_stays_unknown() -> None:
    result = detect(
        [
            "VICTORIA BC V8X 3X4 CHEQUING ACCOUNT STATEMENT",
            "TORONTO ON M6K1V2",
            "2003-10-16 ATM Withdrawal - INTERAC 3990 21.25 474.11",
        ],
        amount_texts=["21.25", "474.11"],
        descriptions=["ATM Withdrawal - INTERAC"],
    )
    assert (result.code, result.status) == ("XXX", "unknown")


def test_line_starting_with_an_amount_is_not_treated_as_a_date() -> None:
    assert detect(["1.50 USD service fee total"]).status == "detected"


@pytest.mark.integration
@pytest.mark.parametrize(
    ("header", "amount", "stored", "warnings"),
    [
        ("Debit (INR)", "10.00", "INR", set()),
        ("Debit", "10.00", "XXX", {"unknown_currency"}),
        ("Debit", "$10.00", "XXX", {"unknown_currency", "ambiguous_currency"}),
        ("Debit (SGD)", "$10.00", "SGD", set()),
    ],
)
def test_upload_stores_only_detected_currency(
    client: TestClient, tmp_path: Path, header: str, amount: str, stored: str, warnings: set[str]
) -> None:
    base = get_settings()
    settings = Settings(
        _env_file=None,
        database_url=base.database_url,
        upload_dir=str(tmp_path),
        default_currency="INR",
    )
    app.dependency_overrides[get_settings] = lambda: settings
    created_id = None
    try:
        csv = f"Date,Description,{header},Credit,Balance\n2026-01-02,Shop,{amount},,90.00\n"
        response = client.post(
            "/api/v1/statements/upload",
            files=[("files", ("currency.csv", csv.encode(), "text/csv"))],
        )
        item = response.json()["results"][0]
        created_id = item["statement_id"]
        rows = client.get(f"/api/v1/statements/{created_id}/transactions").json()["items"]
        assert [r["currency"] for r in rows] == [stored]
        assert {w["code"] for w in item["warnings"]} - {"duplicate_transaction"} == warnings
    finally:
        if created_id:
            client.delete(f"/api/v1/statements/{created_id}")
        app.dependency_overrides.pop(get_settings, None)
