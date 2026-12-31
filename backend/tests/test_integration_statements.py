"""Live PostgreSQL integration tests for Phase 2 statement upload & extraction.

NO mocks are used for database operations. Run via:
    pytest -m integration
"""

from pathlib import Path
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings, get_settings
from app.db.session import get_engine
from app.main import app
from tests.fixtures_helper import (
    build_synthetic_image_only_pdf,
    build_synthetic_table_pdf,
    build_synthetic_xlsx,
)


def _postgres_is_reachable() -> bool:
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except (SQLAlchemyError, OSError):
        return False


@pytest.mark.integration
def test_statement_upload_persist_paginate_summary_and_delete(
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
        csv_content = (
            "Date,Description,Reference,Debit (INR),Credit,Balance\n"
            "01-03-2026,SYNTH CAFE,TX-1,150.25,,9849.75\n"
            "02-03-2026,SYNTH SALARY,TX-2,,10000.00,19849.75\n"
            "03-03-2026,SYNTH RENT,TX-3,4500.00,,15349.75\n"
            "03-03-2026,SYNTH RENT,TX-3,4500.00,,15349.75\n"  # exact duplicate
        ).encode("utf-8")

        pdf_bytes = build_synthetic_table_pdf(
            pages=[
                [
                    ["Date", "Description", "Debit", "Credit", "Balance"],
                    ["05/03/2026", "PDF GROCERY", "300.00", "", "5000.00"],
                ]
            ]
        )
        xlsx_path = build_synthetic_xlsx(tmp_path / "synth.xlsx")
        xlsx_bytes = xlsx_path.read_bytes()

        upload_resp = client.post(
            "/api/v1/statements/upload",
            files=[
                ("files", ("march.csv", csv_content, "text/csv")),
                ("files", ("march.pdf", pdf_bytes, "application/pdf")),
                (
                    "files",
                    (
                        "march.xlsx",
                        xlsx_bytes,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    ),
                ),
            ],
        )
        assert upload_resp.status_code == 201, upload_resp.text
        payload = upload_resp.json()
        assert payload["total_files"] == 3
        assert payload["succeeded"] == 3
        assert payload["failed"] == 0

        csv_item = payload["results"][0]
        csv_id = csv_item["statement_id"]
        created_ids.extend([r["statement_id"] for r in payload["results"] if r["statement_id"]])
        assert csv_item["status"] == "completed_with_warnings"
        assert csv_item["total_transactions"] == 4
        # One duplicate row, plus the statement-level ambiguous date order notice.
        assert csv_item["warnings_count"] == 2

        # Pagination check
        page1 = client.get(f"/api/v1/statements/{csv_id}/transactions?page=1&page_size=2")
        assert page1.status_code == 200
        p1 = page1.json()
        assert p1["total"] == 4
        assert p1["total_pages"] == 2
        assert len(p1["items"]) == 2
        assert p1["items"][0]["debit"] == "150.25"
        assert p1["items"][1]["credit"] == "10000.00"

        # Debit-only filter check
        debits = client.get(
            f"/api/v1/statements/{csv_id}/transactions?transaction_type=debit"
        )
        assert debits.status_code == 200
        assert debits.json()["total"] == 3

        # Extraction summary check (exact Decimal SQL math)
        summary_resp = client.get(f"/api/v1/statements/{csv_id}/summary")
        assert summary_resp.status_code == 200
        summary = summary_resp.json()
        assert summary["total_transactions"] == 4
        assert summary["debit_count"] == 3
        assert summary["credit_count"] == 1
        assert summary["duplicate_count"] == 1
        assert summary["total_debit"] == "9150.25"
        assert summary["total_credit"] == "10000.00"
        assert summary["net_amount"] == "849.75"

        # Failed scanned PDF leaves 0 orphan transactions and marks status failed
        scanned_resp = client.post(
            "/api/v1/statements/upload",
            files=[("files", ("scanned.pdf", build_synthetic_image_only_pdf(), "application/pdf"))],
        )
        assert scanned_resp.status_code == 201
        scanned_item = scanned_resp.json()["results"][0]
        assert scanned_item["status"] == "failed"
        assert scanned_item["total_transactions"] == 0
        assert "OCR" in (scanned_item["extraction_error"] or "")
        if scanned_item["statement_id"]:
            created_ids.append(scanned_item["statement_id"])
            tx_check = client.get(f"/api/v1/statements/{scanned_item['statement_id']}/transactions")
            assert tx_check.status_code == 200
            assert tx_check.json()["total"] == 0

        # Non-existent statement returns 404
        missing_resp = client.get(f"/api/v1/statements/{uuid.uuid4()}")
        assert missing_resp.status_code == 404
    finally:
        for sid in created_ids:
            client.delete(f"/api/v1/statements/{sid}")
        app.dependency_overrides.pop(get_settings, None)
