"""Phase 4D tests: currency-aware grouped analytics, filtering, precision, and reconciliation."""

from datetime import date
from decimal import Decimal
from pathlib import Path
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings, get_settings
from app.db.session import get_engine, get_session_factory
from app.main import app
from app.models.statement import Transaction
from app.schemas.analytics import (
    AnalyticsOverviewResponse,
    CategoriesByCurrencyResponse,
    CategoryAnalyticsResponse,
    CurrencySummariesResponse,
    CurrencyTrendsResponse,
    IncomeAnalyticsResponse,
    MonthlyAnalyticsResponse,
    MonthlyByCurrencyResponse,
    SpendingInsightsResponse,
)
from app.schemas.categorization import CategorySummaryResponse
from app.services.analytics.common import (
    CurrencyFilterValidationError,
    quantize_for_currency,
    validate_analytics_currency_filter,
)


def _postgres_is_reachable() -> bool:
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except (SQLAlchemyError, OSError):
        return False


def _make_test_settings(tmp_path: Path) -> Settings:
    base = get_settings()
    return Settings(
        _env_file=None,
        database_url=base.database_url,
        upload_dir=str(tmp_path / "uploads"),
        max_upload_size_mb=10,
        default_currency="INR",
    )


# ---------------------------------------------------------------------------
# Unit tests (no live database required)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, None),
        ("INR", "INR"),
        (" usd ", "USD"),
        ("eur", "EUR"),
        ("GBP", "GBP"),
        ("CAD", "CAD"),
        ("AUD", "AUD"),
        ("JPY", "JPY"),
        ("SGD", "SGD"),
        ("xxx", "XXX"),
    ],
)
def test_validate_analytics_currency_filter_accepts_registry_and_xxx(
    raw: str | None,
    expected: str | None,
) -> None:
    assert validate_analytics_currency_filter(raw) == expected


@pytest.mark.parametrize("bad", ["CHF", "BTC", "ZZZ", "CNY", "EURO", "US"])
def test_validate_analytics_currency_filter_rejects_unsupported(bad: str) -> None:
    with pytest.raises(CurrencyFilterValidationError):
        validate_analytics_currency_filter(bad)


def test_quantize_for_currency_precision() -> None:
    assert quantize_for_currency(Decimal("1234.50"), "JPY") == Decimal("1235")
    assert quantize_for_currency(Decimal("1234.00"), "JPY") == Decimal("1234")
    assert quantize_for_currency(None, "JPY") == Decimal("0")
    assert quantize_for_currency(Decimal("1234.5"), "USD") == Decimal("1234.50")
    assert quantize_for_currency(None, "XXX") == Decimal("0.00")


@pytest.mark.parametrize(
    "endpoint",
    [
        "/api/v1/analytics/currencies",
        "/api/v1/analytics/monthly/by-currency",
        "/api/v1/analytics/categories/by-currency",
        "/api/v1/analytics/trends",
        "/api/v1/analytics/overview",
        "/api/v1/analytics/monthly",
        "/api/v1/analytics/categories",
        "/api/v1/analytics/income",
        "/api/v1/analytics/insights",
        "/api/v1/categories/summary",
        "/api/v1/transactions",
    ],
)
def test_endpoints_reject_unsupported_currency_with_422(
    client: TestClient,
    endpoint: str,
) -> None:
    resp = client.get(f"{endpoint}?currency=CHF")
    assert resp.status_code == 422, f"{endpoint} returned {resp.status_code}: {resp.text}"


def test_jpy_zero_decimal_serialization_across_analytics_schemas() -> None:
    summaries = CurrencySummariesResponse(
        transfers_excluded=True,
        currency_summaries=[
            {
                "currency": "JPY",
                "symbol": "¥",
                "name": "Japanese Yen",
                "decimal_places": 0,
                "is_known": True,
                "total_debit": Decimal("1500.00"),
                "total_credit": Decimal("5000.00"),
                "net_amount": Decimal("3500.00"),
                "debit_count": 2,
                "credit_count": 1,
                "transaction_count": 3,
                "all_transactions_count": 4,
                "excluded_transfer_count": 1,
                "excluded_transfer_amount": Decimal("2000.00"),
            }
        ],
    ).model_dump(mode="json")
    s0 = summaries["currency_summaries"][0]
    assert s0["total_debit"] == "1500"
    assert s0["total_credit"] == "5000"
    assert s0["net_amount"] == "3500"
    assert s0["excluded_transfer_amount"] == "2000"

    monthly_bc = MonthlyByCurrencyResponse(
        transfers_excluded=True,
        series=[
            {
                "currency": "JPY",
                "symbol": "¥",
                "name": "Japanese Yen",
                "decimal_places": 0,
                "is_known": True,
                "months": [
                    {
                        "month": "2099-01",
                        "total_debit": Decimal("1500"),
                        "total_credit": Decimal("5000"),
                        "net_amount": Decimal("3500"),
                        "transaction_count": 2,
                        "all_transactions_count": 2,
                        "excluded_transfer_count": 0,
                        "excluded_transfer_amount": Decimal("0"),
                    }
                ],
            }
        ],
    ).model_dump(mode="json")
    assert monthly_bc["series"][0]["months"][0]["total_debit"] == "1500"
    assert monthly_bc["series"][0]["months"][0]["excluded_transfer_amount"] == "0"

    cat_bc = CategoriesByCurrencyResponse(
        transfers_excluded=True,
        income_categories_excluded_from_expenses=True,
        currency_groups=[
            {
                "currency": "JPY",
                "symbol": "¥",
                "name": "Japanese Yen",
                "decimal_places": 0,
                "is_known": True,
                "total_expenses": Decimal("1500"),
                "total_income": Decimal("0"),
                "transaction_count": 1,
                "all_transactions_count": 1,
                "excluded_transfer_count": 0,
                "excluded_transfer_amount": Decimal("0"),
                "categories": [
                    {
                        "category": "Food & Dining",
                        "color": "#f97316",
                        "kind": "expense",
                        "total_debit": Decimal("1500"),
                        "total_credit": Decimal("0"),
                        "transaction_count": 1,
                        "excluded_from_totals": False,
                        "percentage": Decimal("100.00"),
                    }
                ],
            }
        ],
    ).model_dump(mode="json")
    assert cat_bc["currency_groups"][0]["total_expenses"] == "1500"
    assert cat_bc["currency_groups"][0]["categories"][0]["total_debit"] == "1500"
    assert cat_bc["currency_groups"][0]["categories"][0]["percentage"] == "100.00"

    trends = CurrencyTrendsResponse(
        granularity="daily",
        transfers_excluded=True,
        series=[
            {
                "currency": "JPY",
                "symbol": "¥",
                "name": "Japanese Yen",
                "decimal_places": 0,
                "is_known": True,
                "points": [
                    {
                        "period": "2099-01-05",
                        "total_debit": Decimal("800"),
                        "total_credit": Decimal("0"),
                        "net_amount": Decimal("-800"),
                        "transaction_count": 1,
                        "all_transactions_count": 1,
                        "excluded_transfer_count": 0,
                        "excluded_transfer_amount": Decimal("0"),
                    }
                ],
            }
        ],
    ).model_dump(mode="json")
    assert trends["series"][0]["points"][0]["total_debit"] == "800"
    assert trends["series"][0]["points"][0]["net_amount"] == "-800"

    ov = AnalyticsOverviewResponse(
        currency="JPY",
        available_currencies=["JPY"],
        transfers_excluded=True,
        total_income=Decimal("5000.00"),
        total_expenses=Decimal("1500.00"),
        net_cash_flow=Decimal("3500.00"),
        total_transactions=2,
        all_transactions_count=2,
        excluded_transfer_count=0,
        excluded_transfer_amount=Decimal("0.00"),
        average_transaction_value=Decimal("3250.00"),
        largest_debit=Decimal("1500.00"),
        largest_credit=Decimal("5000.00"),
    ).model_dump(mode="json")
    assert ov["total_income"] == "5000"
    assert ov["largest_debit"] == "1500"

    m_single = MonthlyAnalyticsResponse(
        currency="JPY",
        transfers_excluded=True,
        months=[
            {
                "month": "2099-01",
                "income": Decimal("5000.00"),
                "expenses": Decimal("1500.00"),
                "net_cash_flow": Decimal("3500.00"),
                "transaction_count": 2,
            }
        ],
    ).model_dump(mode="json")
    assert m_single["months"][0]["income"] == "5000"

    c_single = CategoryAnalyticsResponse(
        currency="JPY",
        total_expenses=Decimal("1500.00"),
        transfers_excluded=True,
        income_categories_excluded=True,
        categories=[
            {
                "category": "Food & Dining",
                "color": "#f97316",
                "total_amount": Decimal("1500.00"),
                "transaction_count": 1,
                "percentage": Decimal("100.00"),
            }
        ],
    ).model_dump(mode="json")
    assert c_single["total_expenses"] == "1500"
    assert c_single["categories"][0]["total_amount"] == "1500"
    assert c_single["categories"][0]["percentage"] == "100.00"

    inc_single = IncomeAnalyticsResponse(
        currency="JPY",
        transfers_excluded=True,
        total_income=Decimal("5000.00"),
        income_transaction_count=1,
        categories=[
            {
                "category": "Salary & Income",
                "color": "#10b981",
                "total_amount": Decimal("5000.00"),
                "transaction_count": 1,
                "percentage": Decimal("100.00"),
            }
        ],
        monthly=[{"month": "2099-01", "income": Decimal("5000.00"), "transaction_count": 1}],
    ).model_dump(mode="json")
    assert inc_single["total_income"] == "5000"
    assert inc_single["monthly"][0]["income"] == "5000"

    ins_single = SpendingInsightsResponse(
        currency="JPY",
        has_sufficient_history=True,
        highest_spending_category="Food & Dining",
        highest_spending_category_amount=Decimal("1500.00"),
        highest_expense_month="2099-02",
        highest_expense_month_amount=Decimal("1500.00"),
        average_monthly_expenses=Decimal("1250.00"),
        top_category_increase={
            "category": "Food & Dining",
            "previous_month": "2099-01",
            "current_month": "2099-02",
            "previous_amount": Decimal("1000.00"),
            "current_amount": Decimal("1500.00"),
            "increase_amount": Decimal("500.00"),
        },
        insights=[],
    ).model_dump(mode="json")
    assert ins_single["highest_spending_category_amount"] == "1500"
    assert ins_single["top_category_increase"]["increase_amount"] == "500"

    cat_sum = CategorySummaryResponse(
        currency="JPY",
        items=[
            {
                "category": "Food & Dining",
                "kind": "expense",
                "color": "#f97316",
                "transaction_count": 1,
                "total_amount": Decimal("1500.00"),
            }
        ],
        total_transactions=1,
        total_amount=Decimal("1500.00"),
    ).model_dump(mode="json")
    assert cat_sum["total_amount"] == "1500"
    assert cat_sum["items"][0]["total_amount"] == "1500"


# ---------------------------------------------------------------------------
# Live PostgreSQL integration tests (isolated 2099 date window, cleaned up)
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_phase4d_currency_grouped_analytics_live_postgres(
    client: TestClient,
    tmp_path: Path,
) -> None:
    if not _postgres_is_reachable():
        pytest.skip("Live PostgreSQL instance is not reachable.")

    app.dependency_overrides[get_settings] = lambda: _make_test_settings(tmp_path)
    created_ids: list[str] = []
    date_qs = "start_date=2099-01-01&end_date=2099-03-31"

    try:
        # 1. Empty range check — must NOT fall back to INR!
        empty_qs = "start_date=2098-01-01&end_date=2098-01-31"
        assert client.get(f"/api/v1/analytics/currencies?{empty_qs}").json() == {
            "transfers_excluded": True,
            "currency_summaries": [],
        }
        assert client.get(f"/api/v1/analytics/monthly/by-currency?{empty_qs}").json() == {
            "transfers_excluded": True,
            "series": [],
        }
        assert client.get(f"/api/v1/analytics/categories/by-currency?{empty_qs}").json() == {
            "transfers_excluded": True,
            "income_categories_excluded_from_expenses": True,
            "currency_groups": [],
        }
        assert client.get(f"/api/v1/analytics/trends?granularity=daily&{empty_qs}").json() == {
            "granularity": "daily",
            "transfers_excluded": True,
            "series": [],
        }
        empty_ov = client.get(f"/api/v1/analytics/overview?{empty_qs}").json()
        assert empty_ov["currency"] == "XXX"
        assert empty_ov["total_transactions"] == 0
        empty_cs = client.get(f"/api/v1/categories/summary?{empty_qs}").json()
        assert empty_cs["currency"] == "XXX"
        assert empty_cs["total_transactions"] == 0

        # 2. Upload 4 isolated synthetic statements in 2099: INR, USD, JPY, XXX
        inr_csv = (
            "Date,Description,Reference,Debit (INR),Credit,Balance\n"
            "2099-01-05,SWIGGY ORDER,I1,1000.00,,49000.00\n"
            "2099-01-05,AMAZON INDIA,I2,3000.00,,46000.00\n"
            "2099-01-10,NEFT SALARY ACME,I3,,50000.00,96000.00\n"
            "2099-01-15,INTERNAL TRANSFER TO SAVINGS,I4,5000.00,,91000.00\n"
            "2099-02-04,ZOMATO LUNCH,I5,1000.00,,90000.00\n"
            "2099-03-01,INTERNAL TRANSFER TO FD,I6,2500.00,,87500.00\n"
        ).encode("utf-8")
        usd_csv = (
            "Date,Description,Reference,Debit (USD),Credit,Balance\n"
            "2099-01-05,SWIGGY US,U1,100.00,,900.00\n"
            "2099-01-12,UBER RIDE,U2,100.00,,800.00\n"
            "2099-01-20,SALARY DEPOSIT,U3,,500.00,1300.00\n"
        ).encode("utf-8")
        jpy_csv = (
            "Date,Description,Reference,Debit (JPY),Credit,Balance\n"
            "2099-01-08,TOKYO CAFE,J1,1200,,8800\n"
            "2099-02-08,SWIGGY JAPAN,J2,1800,,7000\n"
            "2099-02-15,SALARY CREDIT,J3,,10000,17000\n"
        ).encode("utf-8")
        xxx_csv = (
            "Date,Description,Reference,Debit,Credit,Balance\n"
            "2099-01-09,CORNER STORE,X1,75.50,,424.50\n"
            "2099-02-09,REFUND CREDIT,X2,,25.50,450.00\n"
        ).encode("utf-8")

        upload = client.post(
            "/api/v1/statements/upload",
            files=[
                ("files", ("p4d_inr.csv", inr_csv, "text/csv")),
                ("files", ("p4d_usd.csv", usd_csv, "text/csv")),
                ("files", ("p4d_jpy.csv", jpy_csv, "text/csv")),
                ("files", ("p4d_xxx.csv", xxx_csv, "text/csv")),
            ],
        )
        assert upload.status_code == 201, upload.text
        results = upload.json()["results"]
        inr_id, usd_id, jpy_id, xxx_id = [r["statement_id"] for r in results]
        created_ids.extend([inr_id, usd_id, jpy_id, xxx_id])

        # 3. Single-statement INR-only & USD-only checks
        inr_only = client.get(f"/api/v1/analytics/currencies?statement_id={inr_id}").json()
        assert len(inr_only["currency_summaries"]) == 1
        assert inr_only["currency_summaries"][0]["currency"] == "INR"
        assert inr_only["currency_summaries"][0]["total_debit"] == "5000.00"
        assert inr_only["currency_summaries"][0]["total_credit"] == "50000.00"
        assert inr_only["currency_summaries"][0]["excluded_transfer_count"] == 2
        assert inr_only["currency_summaries"][0]["excluded_transfer_amount"] == "7500.00"

        usd_only = client.get(f"/api/v1/analytics/currencies?statement_id={usd_id}").json()
        assert len(usd_only["currency_summaries"]) == 1
        assert usd_only["currency_summaries"][0]["currency"] == "USD"
        assert usd_only["currency_summaries"][0]["total_debit"] == "200.00"
        assert usd_only["currency_summaries"][0]["total_credit"] == "500.00"

        # 4. Multi-currency summaries across all 4 currencies — never combined!
        curr_resp = client.get(f"/api/v1/analytics/currencies?{date_qs}")
        assert curr_resp.status_code == 200
        curr_data = curr_resp.json()
        assert curr_data["transfers_excluded"] is True
        by_curr = {item["currency"]: item for item in curr_data["currency_summaries"]}
        assert list(by_curr.keys()) == ["INR", "JPY", "USD", "XXX"]

        assert by_curr["INR"]["total_debit"] == "5000.00"
        assert by_curr["INR"]["total_credit"] == "50000.00"
        assert by_curr["INR"]["net_amount"] == "45000.00"
        assert by_curr["INR"]["debit_count"] == 3
        assert by_curr["INR"]["credit_count"] == 1
        assert by_curr["INR"]["transaction_count"] == 4
        assert by_curr["INR"]["all_transactions_count"] == 6
        assert by_curr["INR"]["excluded_transfer_count"] == 2
        assert by_curr["INR"]["excluded_transfer_amount"] == "7500.00"
        assert by_curr["INR"]["is_known"] is True

        assert by_curr["JPY"]["total_debit"] == "3000"
        assert by_curr["JPY"]["total_credit"] == "10000"
        assert by_curr["JPY"]["net_amount"] == "7000"
        assert by_curr["JPY"]["decimal_places"] == 0
        assert by_curr["JPY"]["excluded_transfer_amount"] == "0"

        assert by_curr["USD"]["total_debit"] == "200.00"
        assert by_curr["USD"]["total_credit"] == "500.00"
        assert by_curr["USD"]["net_amount"] == "300.00"
        assert by_curr["USD"]["transaction_count"] == 3

        assert by_curr["XXX"]["total_debit"] == "75.50"
        assert by_curr["XXX"]["total_credit"] == "25.50"
        assert by_curr["XXX"]["net_amount"] == "-50.00"
        assert by_curr["XXX"]["is_known"] is False
        assert by_curr["XXX"]["symbol"] == "XXX"

        # 5. Monthly by currency (multiple currencies in Jan, transfer-only Mar for INR, missing Mar for others)
        monthly_resp = client.get(f"/api/v1/analytics/monthly/by-currency?{date_qs}")
        assert monthly_resp.status_code == 200
        m_by_curr = {s["currency"]: s["months"] for s in monthly_resp.json()["series"]}
        assert list(m_by_curr.keys()) == ["INR", "JPY", "USD", "XXX"]

        inr_months = {m["month"]: m for m in m_by_curr["INR"]}
        assert set(inr_months) == {"2099-01", "2099-02", "2099-03"}
        assert inr_months["2099-01"]["total_debit"] == "4000.00"
        assert inr_months["2099-01"]["total_credit"] == "50000.00"
        assert inr_months["2099-01"]["transaction_count"] == 3
        assert inr_months["2099-01"]["all_transactions_count"] == 4
        assert inr_months["2099-01"]["excluded_transfer_count"] == 1
        assert inr_months["2099-01"]["excluded_transfer_amount"] == "5000.00"
        assert inr_months["2099-03"]["total_debit"] == "0.00"
        assert inr_months["2099-03"]["transaction_count"] == 0
        assert inr_months["2099-03"]["all_transactions_count"] == 1
        assert inr_months["2099-03"]["excluded_transfer_count"] == 1
        assert inr_months["2099-03"]["excluded_transfer_amount"] == "2500.00"

        jpy_months = {m["month"]: m for m in m_by_curr["JPY"]}
        assert set(jpy_months) == {"2099-01", "2099-02"}
        assert jpy_months["2099-01"]["total_debit"] == "1200"
        assert jpy_months["2099-02"]["total_credit"] == "10000"

        # 6. Categories by currency — same category stays separate & percentages sum to 100% per currency
        cat_resp = client.get(f"/api/v1/analytics/categories/by-currency?{date_qs}")
        assert cat_resp.status_code == 200
        c_by_curr = {g["currency"]: g for g in cat_resp.json()["currency_groups"]}
        assert list(c_by_curr.keys()) == ["INR", "JPY", "USD", "XXX"]

        inr_cats = {c["category"]: c for c in c_by_curr["INR"]["categories"]}
        assert inr_cats["Food & Dining"]["total_debit"] == "2000.00"
        assert inr_cats["Food & Dining"]["percentage"] == "40.00"  # 2000 / 5000
        assert inr_cats["Shopping"]["total_debit"] == "3000.00"
        assert inr_cats["Shopping"]["percentage"] == "60.00"  # 3000 / 5000
        assert inr_cats["Transfers"]["excluded_from_totals"] is True
        assert inr_cats["Transfers"]["percentage"] == "0.00"
        assert inr_cats["Salary & Income"]["percentage"] == "0.00"
        assert c_by_curr["INR"]["total_expenses"] == "5000.00"
        assert c_by_curr["INR"]["total_income"] == "50000.00"
        assert c_by_curr["INR"]["transaction_count"] == 4
        assert c_by_curr["INR"]["all_transactions_count"] == 6

        usd_cats = {c["category"]: c for c in c_by_curr["USD"]["categories"]}
        assert usd_cats["Food & Dining"]["total_debit"] == "100.00"
        assert usd_cats["Food & Dining"]["percentage"] == "50.00"  # 100 / 200 (strictly USD!)
        assert usd_cats["Transportation"]["percentage"] == "50.00"
        assert c_by_curr["USD"]["total_expenses"] == "200.00"

        jpy_cats = {c["category"]: c for c in c_by_curr["JPY"]["categories"]}
        assert jpy_cats["Food & Dining"]["total_debit"] == "3000"  # TOKYO CAFE 1200 + SWIGGY JAPAN 1800
        assert jpy_cats["Food & Dining"]["percentage"] == "100.00"
        assert c_by_curr["JPY"]["total_expenses"] == "3000"

        # 7. Daily & monthly trends endpoints
        daily_resp = client.get(f"/api/v1/analytics/trends?granularity=daily&{date_qs}")
        assert daily_resp.status_code == 200
        daily_data = daily_resp.json()
        assert daily_data["granularity"] == "daily"
        daily_by_curr = {s["currency"]: s["points"] for s in daily_data["series"]}
        inr_jan5 = next(p for p in daily_by_curr["INR"] if p["period"] == "2099-01-05")
        assert inr_jan5["total_debit"] == "4000.00"
        assert inr_jan5["transaction_count"] == 2
        usd_jan5 = next(p for p in daily_by_curr["USD"] if p["period"] == "2099-01-05")
        assert usd_jan5["total_debit"] == "100.00"
        assert usd_jan5["transaction_count"] == 1

        monthly_trends = client.get(f"/api/v1/analytics/trends?granularity=monthly&{date_qs}")
        assert monthly_trends.status_code == 200
        assert monthly_trends.json()["granularity"] == "monthly"

        # 8. Currency filter checks (valid, lowercase, XXX, valid-but-empty EUR)
        xxx_filtered = client.get(f"/api/v1/analytics/currencies?currency=xxx&{date_qs}").json()
        assert [s["currency"] for s in xxx_filtered["currency_summaries"]] == ["XXX"]

        eur_empty = client.get(f"/api/v1/analytics/currencies?currency=EUR&{date_qs}").json()
        assert eur_empty["currency_summaries"] == []

        tx_xxx = client.get(f"/api/v1/transactions?currency=XXX&{date_qs}").json()
        assert tx_xxx["total"] == 2
        assert {t["currency"] for t in tx_xxx["items"]} == {"XXX"}

        # 9. Preserved single-currency endpoints: HTTP 400 on mixed currencies, 0-decimal JPY when filtered
        mixed = client.get(f"/api/v1/analytics/overview?{date_qs}")
        assert mixed.status_code == 400
        assert "Multiple currencies" in mixed.json()["detail"]

        jpy_ov = client.get(f"/api/v1/analytics/overview?currency=JPY&{date_qs}").json()
        assert jpy_ov["total_debit"] if "total_debit" in jpy_ov else jpy_ov["total_expenses"] == "3000"
        assert jpy_ov["total_income"] == "10000"
        assert jpy_ov["net_cash_flow"] == "7000"

        jpy_ins = client.get(f"/api/v1/analytics/insights?currency=JPY&{date_qs}").json()
        assert jpy_ins["highest_expense_month_amount"] == "1800"
        assert any("JPY 1800" in i["description"] and "1800.00" not in i["description"] for i in jpy_ins["insights"])

        jpy_cs = client.get(f"/api/v1/categories/summary?currency=JPY&{date_qs}").json()
        assert jpy_cs["currency"] == "JPY"
        assert jpy_cs["total_amount"] == "13000"

        # Single-currency /monthly omits transfer-only 2099-03 month (preserves legacy behavior)
        inr_monthly_single = client.get(f"/api/v1/analytics/monthly?currency=INR&{date_qs}").json()
        assert [m["month"] for m in inr_monthly_single["months"]] == ["2099-01", "2099-02"]

        # Invalid date range returns HTTP 400
        bad_dates = client.get(
            "/api/v1/analytics/currencies?start_date=2099-03-01&end_date=2099-01-01"
        )
        assert bad_dates.status_code == 400

        # 10. Authoritative currency test: Transaction.currency wins even if Statement.currency is XXX
        session = get_session_factory()()
        try:
            session.add(
                Transaction(
                    statement_id=uuid.UUID(xxx_id),
                    row_index=99,
                    transaction_date=date(2099, 1, 25),
                    description="EXPLICIT EUR ROW",
                    debit=Decimal("10.00"),
                    credit=None,
                    amount=Decimal("10.00"),
                    transaction_type="debit",
                    currency="EUR",
                    category="Shopping",
                    categorization_method="rule",
                    fingerprint="e" * 64,
                )
            )
            session.commit()
        finally:
            session.close()

        auth_resp = client.get(f"/api/v1/analytics/currencies?statement_id={xxx_id}").json()
        auth_by_curr = {s["currency"]: s for s in auth_resp["currency_summaries"]}
        assert list(auth_by_curr.keys()) == ["EUR", "XXX"]
        assert auth_by_curr["EUR"]["total_debit"] == "10.00"
        assert auth_by_curr["XXX"]["total_debit"] == "75.50"
    finally:
        for sid in created_ids:
            client.delete(f"/api/v1/statements/{sid}")
        app.dependency_overrides.pop(get_settings, None)
