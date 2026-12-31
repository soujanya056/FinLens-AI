"""Live PostgreSQL integration tests for Phase 3 categorization & financial analytics.

NO mocks are used for database operations. Run via:
    pytest -m integration
"""

from datetime import date
from decimal import Decimal
from pathlib import Path
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.core.config import Settings, get_settings
from app.db.session import get_engine, get_session_factory
from app.main import app
from app.models.statement import Statement, Transaction


def _postgres_is_reachable() -> bool:
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except (SQLAlchemyError, OSError):
        return False


@pytest.mark.integration
def test_phase3_categorization_analytics_and_constraints(
    client: TestClient,
    tmp_path: Path,
) -> None:
    if not _postgres_is_reachable():
        pytest.skip("Live PostgreSQL instance is not reachable.")

    base = get_settings()
    test_settings = Settings(
        _env_file=None,
        database_url=base.database_url,
        upload_dir=str(tmp_path / "uploads"),
        max_upload_size_mb=10,
        default_currency="INR",
    )
    app.dependency_overrides[get_settings] = lambda: test_settings
    created_ids: list[str] = []

    try:
        # Statement 1: Multi-month INR synthetic data (income, expenses, internal transfer, unknown)
        csv_inr = (
            "Date,Description,Reference,Debit (INR),Credit,Balance\n"
            "01-01-2026,NEFT SALARY ACME,SAL-JAN,,50000.00,50000.00\n"
            "05-01-2026,SWIGGY DINNER ORDER,SWG-1,800.00,,49200.00\n"
            "10-01-2026,INTERNAL TRANSFER TO SAVINGS,TRF-1,10000.00,,39200.00\n"
            "15-01-2026,MYSTERY VENDOR XYZ,UNK-1,400.00,,38800.00\n"
            "01-02-2026,NEFT SALARY ACME,SAL-FEB,,55000.00,93800.00\n"
            "06-02-2026,ZOMATO LUNCH ORDER,ZOM-1,1500.00,,92300.00\n"
            "08-02-2026,AMAZON INDIA ORDER,AMZ-1,2000.00,,90300.00\n"
        ).encode("utf-8")

        resp_inr = client.post(
            "/api/v1/statements/upload",
            files=[("files", ("phase3_inr.csv", csv_inr, "text/csv"))],
        )
        assert resp_inr.status_code == 201, resp_inr.text
        inr_id = resp_inr.json()["results"][0]["statement_id"]
        created_ids.append(inr_id)

        # Verify categories list endpoint
        cats_resp = client.get("/api/v1/categories")
        assert cats_resp.status_code == 200
        assert len(cats_resp.json()) >= 15

        # Verify transactions filtered search & auto-categorization metadata
        tx_resp = client.get(f"/api/v1/transactions?statement_id={inr_id}&search=SWIGGY")
        assert tx_resp.status_code == 200
        swiggy_items = tx_resp.json()["items"]
        assert len(swiggy_items) == 1
        swiggy_tx = swiggy_items[0]
        assert swiggy_tx["category"] == "Food & Dining"
        assert swiggy_tx["categorization_method"] == "rule"
        assert swiggy_tx["is_category_confirmed"] is False

        # Verify unknown transaction stayed uncategorized ('Other')
        unk_resp = client.get(f"/api/v1/transactions?statement_id={inr_id}&search=MYSTERY")
        assert unk_resp.status_code == 200
        unk_tx = unk_resp.json()["items"][0]
        assert unk_tx["category"] == "Other"
        assert unk_tx["categorization_method"] == "uncategorized"

        # Manual override + confirmation
        patch_resp = client.patch(
            f"/api/v1/transactions/{unk_tx['id']}/category",
            json={"category": "Shopping", "confirmed": True},
        )
        assert patch_resp.status_code == 200
        patched = patch_resp.json()
        assert patched["category"] == "Shopping"
        assert patched["categorization_method"] == "manual"
        assert patched["categorization_confidence"] == "1.000"
        assert patched["is_category_confirmed"] is True

        # Reject invalid category name
        bad_patch = client.patch(
            f"/api/v1/transactions/{unk_tx['id']}/category",
            json={"category": "InvalidCategory"},
        )
        assert bad_patch.status_code == 400

        # Batch recategorization must preserve the manual override
        batch_resp = client.post(
            "/api/v1/transactions/categorize",
            json={"statement_id": inr_id, "only_uncategorized": False},
        )
        assert batch_resp.status_code == 200
        assert batch_resp.json()["skipped_manual"] == 1

        # Verify overview excludes the 10,000.00 internal transfer
        overview_resp = client.get(f"/api/v1/analytics/overview?statement_id={inr_id}")
        assert overview_resp.status_code == 200
        ov = overview_resp.json()
        assert ov["currency"] == "INR"
        assert ov["transfers_excluded"] is True
        assert ov["total_income"] == "105000.00"
        assert ov["total_expenses"] == "4700.00"  # 800 + 400 + 1500 + 2000 (transfer excluded!)
        assert ov["net_cash_flow"] == "100300.00"
        assert ov["excluded_transfer_count"] == 1
        assert ov["excluded_transfer_amount"] == "10000.00"
        assert ov["largest_debit"] == "2000.00"
        assert ov["largest_credit"] == "55000.00"

        # Verify monthly trends
        monthly_resp = client.get(f"/api/v1/analytics/monthly?statement_id={inr_id}")
        assert monthly_resp.status_code == 200
        months = monthly_resp.json()["months"]
        assert len(months) == 2
        assert months[0]["month"] == "2026-01"
        assert months[0]["income"] == "50000.00"
        assert months[0]["expenses"] == "1200.00"  # 800 + 400
        assert months[1]["month"] == "2026-02"
        assert months[1]["income"] == "55000.00"
        assert months[1]["expenses"] == "3500.00"  # 1500 + 2000

        # Verify category breakdown excludes income & transfers
        cat_analytics = client.get(f"/api/v1/analytics/categories?statement_id={inr_id}")
        assert cat_analytics.status_code == 200
        cat_data = cat_analytics.json()
        cat_names = {c["category"] for c in cat_data["categories"]}
        assert "Salary & Income" not in cat_names
        assert "Transfers" not in cat_names
        assert cat_data["total_expenses"] == "4700.00"

        # Verify insights detect MoM increase in Food & Dining (800 -> 1500)
        insights_resp = client.get(f"/api/v1/analytics/insights?statement_id={inr_id}")
        assert insights_resp.status_code == 200
        ins = insights_resp.json()
        assert ins["has_sufficient_history"] is True
        assert ins["highest_expense_month"] == "2026-02"
        assert ins["top_category_increase"]["category"] == "Shopping"  # 400 -> 2000 (+1600)
        assert ins["top_category_increase"]["increase_amount"] == "1600.00"

        # Verify date filtering scopes results to January only
        jan_ov = client.get(
            f"/api/v1/analytics/overview?statement_id={inr_id}&start_date=2026-01-01&end_date=2026-01-31"
        )
        assert jan_ov.status_code == 200
        assert jan_ov.json()["total_income"] == "50000.00"
        assert jan_ov.json()["total_expenses"] == "1200.00"

        # Verify invalid date range rejected
        invalid_range = client.get(
            f"/api/v1/analytics/overview?statement_id={inr_id}&start_date=2026-02-01&end_date=2026-01-01"
        )
        assert invalid_range.status_code == 400

        # Verify empty date range returns zeroed empty state
        empty_ov = client.get(
            f"/api/v1/analytics/overview?statement_id={inr_id}&start_date=2020-01-01&end_date=2020-01-31"
        )
        assert empty_ov.status_code == 200
        assert empty_ov.json()["total_transactions"] == 0
        assert empty_ov.json()["total_income"] == "0.00"

        # Verify reset to automatic recategorization works
        reset_resp = client.post(f"/api/v1/transactions/{unk_tx['id']}/recategorize")
        assert reset_resp.status_code == 200
        reset_data = reset_resp.json()
        assert reset_data["category"] == "Other"
        assert reset_data["categorization_method"] == "uncategorized"
        assert reset_data["is_category_confirmed"] is False

        # Statement 2: USD statement to verify mixed-currency protection
        csv_usd = (
            "Date,Description,Currency,Debit,Credit,Balance\n"
            "01-02-2026,AMAZON STORE,USD,50.00,,950.00\n"
        ).encode("utf-8")
        resp_usd = client.post(
            "/api/v1/statements/upload",
            files=[("files", ("phase3_usd.csv", csv_usd, "text/csv"))],
        )
        assert resp_usd.status_code == 201
        usd_id = resp_usd.json()["results"][0]["statement_id"]
        created_ids.append(usd_id)

        # Unfiltered analytics across INR + USD must reject silent mixing
        mixed_resp = client.get("/api/v1/analytics/overview")
        assert mixed_resp.status_code == 400
        assert "Multiple currencies" in mixed_resp.json()["detail"]

        # Filtering by explicit currency succeeds
        usd_only = client.get("/api/v1/analytics/overview?currency=USD")
        assert usd_only.status_code == 200
        assert usd_only.json()["currency"] == "USD"
        assert usd_only.json()["total_expenses"] == "50.00"

        # Verify DB check constraint rejects invalid categorization_method
        session = get_session_factory()()
        try:
            stmt_uuid = uuid.UUID(inr_id)
            bad_tx = Transaction(
                statement_id=stmt_uuid,
                row_index=999,
                transaction_date=date(2026, 2, 10),
                description="BAD METHOD",
                debit=Decimal("10.00"),
                credit=None,
                amount=Decimal("10.00"),
                transaction_type="debit",
                currency="INR",
                categorization_method="bogus_method",
                fingerprint="f" * 64,
            )
            session.add(bad_tx)
            with pytest.raises(IntegrityError):
                session.flush()
            session.rollback()
        finally:
            session.close()
    finally:
        for sid in created_ids:
            client.delete(f"/api/v1/statements/{sid}")
        app.dependency_overrides.pop(get_settings, None)
