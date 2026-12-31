"""Mandatory regression test against the actual uploaded scanned transaction.pdf.

Locates the uploaded sample statement inside gitignored `uploads/` (never commits
uploaded files into Git) and verifies exact OCR row count, opening/closing balance,
debit/credit counts, totals, and live PostgreSQL persistence.
"""

from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings, get_settings
from app.db.session import get_engine, get_session_factory
from app.main import app
from app.models.statement import Statement
from app.services.extraction.normalizer import normalize_transactions
from app.services.extraction.ocr_service import OCRConfig
from app.services.extraction.pdf_parser import PDFStatementParser

REPO_ROOT = Path(__file__).resolve().parents[2]
KNOWN_UPLOAD_PATH = REPO_ROOT / "uploads" / "4492fb5abf264b3bb84ed38c509b380c.pdf"


def _locate_transaction_pdf() -> Path | None:
    uploads_dir = REPO_ROOT / "uploads"
    for candidate in (
        KNOWN_UPLOAD_PATH,
        uploads_dir / "transaction.pdf",
        REPO_ROOT / "tests" / "fixtures" / "transaction.pdf",
    ):
        if candidate.is_file():
            return candidate

    # Read-only lookup for UUID-named files uploaded via the API.
    if _postgres_is_reachable():
        session = get_session_factory()()
        try:
            stored_names = session.scalars(
                select(Statement.stored_filename)
                .where(Statement.original_filename == "transaction.pdf")
                .order_by(Statement.created_at.desc())
            ).all()
            for name in stored_names:
                path = uploads_dir / Path(name).name
                if path.is_file():
                    return path
        finally:
            session.close()
    return None


def _postgres_is_reachable() -> bool:
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except (SQLAlchemyError, OSError):
        return False


@pytest.mark.integration
def test_actual_uploaded_transaction_pdf_ocr_regression(
    client: TestClient,
    tmp_path: Path,
) -> None:
    pdf_path = _locate_transaction_pdf()
    if pdf_path is None:
        pytest.skip("Uploaded transaction.pdf fixture not present in local uploads/ directory.")

    # 1. Parser-level verification on the actual scanned PDF
    parsed = PDFStatementParser(OCRConfig(dpi=300)).parse(pdf_path)
    assert parsed.metadata["extraction_mode"] == "ocr"
    assert parsed.metadata["ocr_pages"] == [1]
    assert parsed.metadata["opening_balance"] == Decimal("0.55")
    assert parsed.metadata["closing_balance"] == Decimal("-72.47")
    assert len(parsed.rows) == 17

    normalized, warnings = normalize_transactions(parsed.rows, default_currency="CAD")
    assert len(normalized) == 17
    assert warnings == []

    # A dollar default must not come from location or banking terms: no symbol or code is read.
    detection = parsed.metadata["currency_detection"]
    assert (detection["code"], detection["status"]) == ("XXX", "unknown")
    assert {t.currency for t in normalize_transactions(parsed.rows)[0]} == {"XXX"}

    # Ground-truth count verified directly from transaction.pdf:
    # 13 debits (total 1515.63) + 4 credits (total 1442.61)
    # Reconciliation: 0.55 + 1442.61 - 1515.63 == -72.47
    debits = [t for t in normalized if t.transaction_type == "debit"]
    credits = [t for t in normalized if t.transaction_type == "credit"]
    assert len(debits) == 13
    assert len(credits) == 4

    total_debit = sum((t.debit or Decimal("0.00") for t in debits), Decimal("0.00"))
    total_credit = sum((t.credit or Decimal("0.00") for t in credits), Decimal("0.00"))
    assert total_debit == Decimal("1515.63")
    assert total_credit == Decimal("1442.61")
    assert Decimal("0.55") + total_credit - total_debit == Decimal("-72.47")

    # Opening balance row must NOT be present as a transaction
    assert all("previous balance" not in t.description.lower() for t in normalized)

    # Key transaction assertions
    assert normalized[0].transaction_type == "credit"
    assert normalized[0].credit == Decimal("694.81")
    assert normalized[0].balance == Decimal("695.36")
    assert "payroll" in normalized[0].description.lower()

    assert normalized[1].transaction_type == "debit"
    assert normalized[1].debit == Decimal("200.00")
    assert normalized[1].reference_number == "9685"
    assert normalized[1].balance == Decimal("495.36")

    assert normalized[2].transaction_type == "debit"
    assert normalized[2].debit == Decimal("21.25")
    assert normalized[2].reference_number == "3990"

    assert normalized[8].transaction_type == "credit"
    assert normalized[8].credit == Decimal("2.99")
    assert normalized[8].reference_number == "1975"
    assert "refund" in normalized[8].description.lower()

    assert normalized[14].balance == Decimal("-62.47")
    assert normalized[16].balance == Decimal("-72.47")

    # 2. Full upload API + live PostgreSQL persistence check
    if not _postgres_is_reachable():
        pytest.skip("Live PostgreSQL instance is not reachable.")

    base = get_settings()
    test_settings = Settings(
        _env_file=None,
        database_url=base.database_url,
        upload_dir=str(tmp_path / "uploads"),
        max_upload_size_mb=10,
        default_currency="INR",
        ocr_enabled=True,
        ocr_dpi=300,
    )
    app.dependency_overrides[get_settings] = lambda: test_settings
    created_id: str | None = None
    try:
        resp = client.post(
            "/api/v1/statements/upload",
            files=[("files", ("transaction.pdf", pdf_path.read_bytes(), "application/pdf"))],
        )
        assert resp.status_code == 201, resp.text
        item = resp.json()["results"][0]
        created_id = item["statement_id"]
        assert item["status"] in {"completed", "completed_with_warnings"}
        assert item["extraction_mode"] == "ocr"
        assert item["opening_balance"] == "0.55"
        assert item["closing_balance"] == "-72.47"
        assert item["total_transactions"] == 17

        summary = client.get(f"/api/v1/statements/{created_id}/summary")
        assert summary.status_code == 200
        s_data = summary.json()
        assert s_data["total_transactions"] == 17
        assert s_data["debit_count"] == 13
        assert s_data["credit_count"] == 4
        assert s_data["total_debit"] == "1515.63"
        assert s_data["total_credit"] == "1442.61"
    finally:
        if created_id:
            client.delete(f"/api/v1/statements/{created_id}")
        app.dependency_overrides.pop(get_settings, None)
