"""Unit tests for the deterministic rule-based transaction categorization engine."""

from decimal import Decimal

import pytest

from app.services.categorization.categorizer import RuleBasedCategorizer, normalize_match_text
from app.services.categorization.category_registry import (
    DEFAULT_CATEGORIES,
    OTHER_CATEGORY,
    is_valid_category,
    resolve_category_name,
)


@pytest.fixture
def categorizer() -> RuleBasedCategorizer:
    return RuleBasedCategorizer()


def test_default_categories_registry_has_expected_entries() -> None:
    names = {c.name for c in DEFAULT_CATEGORIES}
    expected = {
        "Food & Dining",
        "Groceries",
        "Shopping",
        "Transportation",
        "Bills & Utilities",
        "Healthcare",
        "Education",
        "Entertainment",
        "Rent & Housing",
        "Investments",
        "Transfers",
        "Salary & Income",
        "ATM & Cash",
        "Fees & Charges",
        "Other",
    }
    assert expected.issubset(names)
    assert is_valid_category("food & dining")
    assert resolve_category_name("FOOD & DINING") == "Food & Dining"
    assert resolve_category_name("NonExistentCategory") is None


def test_normalize_match_text_cleans_punctuation_and_spaces() -> None:
    assert normalize_match_text("UPI/DR/12345/Swiggy--Food!!!") == "upi dr 12345 swiggy food"
    assert normalize_match_text("  AMAZON___PAY   INDIA  ") == "amazon pay india"


@pytest.mark.parametrize(
    ("description", "tx_type", "expected_category"),
    [
        ("UPI-SWIGGY-ORDER-98123", "debit", "Food & Dining"),
        ("zomato*delivery bangalore", "debit", "Food & Dining"),
        ("POS/BIGBASKET/GROCERY", "debit", "Groceries"),
        ("AMAZON RETAIL INDIA", "debit", "Shopping"),
        ("Flipkart Internet Pvt Ltd", "debit", "Shopping"),
        ("UBER TRIP HELP.UBER.COM", "debit", "Transportation"),
        ("OLA CABS RIDE", "debit", "Transportation"),
        ("BESCOM ELECTRICITY BILL", "debit", "Bills & Utilities"),
        ("APOLLO PHARMACY", "debit", "Healthcare"),
        ("COURSERA ONLINE COURSE", "debit", "Education"),
        ("NETFLIX.COM SUBSCRIPTION", "debit", "Entertainment"),
        ("MONTHLY HOUSE RENT", "debit", "Rent & Housing"),
        ("ZERODHA SIP MUTUAL FUND", "debit", "Investments"),
        ("INTERNAL TRANSFER TO SAVINGS", "debit", "Transfers"),
        ("NEFT/SALARY CREDIT/ACME CORP", "credit", "Salary & Income"),
        ("ATM WDL CASH 1234", "debit", "ATM & Cash"),
        ("BANK SERVICE CHARGE", "debit", "Fees & Charges"),
    ],
)
def test_rule_based_categorization_keywords(
    categorizer: RuleBasedCategorizer,
    description: str,
    tx_type: str,
    expected_category: str,
) -> None:
    result = categorizer.categorize(description=description, transaction_type=tx_type)
    assert result.category == expected_category
    assert result.method == "rule"
    assert Decimal("0.000") < result.confidence <= Decimal("1.000")


def test_word_boundary_prevents_overly_broad_matches(categorizer: RuleBasedCategorizer) -> None:
    # "hola" contains "ola" as a substring but must NOT match Transportation.
    res = categorizer.categorize(description="HOLA STUDIO CONSULTING", transaction_type="debit")
    assert res.category == OTHER_CATEGORY
    assert res.method == "uncategorized"
    assert res.confidence == Decimal("0.000")


def test_direction_sensitivity_prevents_wrong_income_match(
    categorizer: RuleBasedCategorizer,
) -> None:
    # "salary" is credit-only, so a debit mentioning salary stays uncategorized.
    res = categorizer.categorize(description="SALARY ADVANCE ADJUSTMENT", transaction_type="debit")
    assert res.category == OTHER_CATEGORY
    assert res.method == "uncategorized"


def test_merchant_rules_outrank_generic_transfer_keywords(
    categorizer: RuleBasedCategorizer,
) -> None:
    # Merchant-specific rule (Swiggy) must win over generic "IMPS" transfer keyword.
    res = categorizer.categorize(description="IMPS/SWIGGY INSTA ORDER", transaction_type="debit")
    assert res.category == "Food & Dining"
    assert res.method == "rule"


def test_blank_description_is_uncategorized(categorizer: RuleBasedCategorizer) -> None:
    res = categorizer.categorize(description="   ", transaction_type="debit")
    assert res.category == OTHER_CATEGORY
    assert res.method == "uncategorized"
    assert res.confidence == Decimal("0.000")
