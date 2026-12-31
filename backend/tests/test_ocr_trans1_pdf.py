"""Regression against the actual uploaded trans1.pdf (skipped when the file is absent)."""

from datetime import date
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
from app.services.extraction import ocr_service as ocr
from app.services.extraction.normalizer import normalize_transactions
from app.services.extraction.pdf_parser import PDFStatementParser

REPO_ROOT = Path(__file__).resolve().parents[2]
SIGNED = (
    "-670.00 740.00 -347.85 -75.45 7245.00 -339.96 3255.00 -88.88 935.00 "
    "-6493.65 -1234.98 18.75 -3.75"
)
DAYS = (1, 3, 8, 13, 15, 18, 24, 25, 28, 29, 30, 30, 30)


def _postgres_is_reachable() -> bool:
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except (SQLAlchemyError, OSError):
        return False


def _locate_trans1_pdf() -> Path | None:
    uploads_dir = REPO_ROOT / "uploads"
    for candidate in (
        uploads_dir / "trans1.pdf",
        REPO_ROOT / "tests" / "fixtures" / "trans1.pdf",
    ):
        if candidate.is_file():
            return candidate

    # Read-only lookup for UUID-named files uploaded via the API.
    if _postgres_is_reachable():
        session = get_session_factory()()
        try:
            stored_names = session.scalars(
                select(Statement.stored_filename)
                .where(Statement.original_filename == "trans1.pdf")
                .order_by(Statement.created_at.desc())
            ).all()
            for name in stored_names:
                path = uploads_dir / Path(name).name
                if path.is_file():
                    return path
        finally:
            session.close()
    return None


@pytest.mark.parametrize("engine", ["auto", "rapidocr"])
def test_actual_trans1_pdf(engine: str) -> None:
    pytest.importorskip("rapidocr_onnxruntime")
    pdf_path = _locate_trans1_pdf()
    if pdf_path is None:
        pytest.skip("trans1.pdf not present in uploads/.")

    result = PDFStatementParser(ocr.OCRConfig(engine=engine)).parse(pdf_path)
    transactions, warnings = normalize_transactions(result.rows)

    assert len(transactions) == 13
    assert [t.transaction_date for t in transactions] == [date(2022, 6, d) for d in DAYS]
    assert [t.credit if t.credit else -t.debit for t in transactions] == [
        Decimal(v) for v in SIGNED.split()
    ]
    debits = [t for t in transactions if t.transaction_type == "debit"]
    credits = [t for t in transactions if t.transaction_type == "credit"]
    assert len(debits) == 8
    assert len(credits) == 5
    assert sum((t.debit or Decimal("0.00") for t in debits), Decimal("0.00")) == Decimal("9254.52")
    assert sum((t.credit or Decimal("0.00") for t in credits), Decimal("0.00")) == Decimal(
        "12193.75"
    )

    running = result.metadata["opening_balance"]
    assert running == Decimal("34572.23")
    for t in transactions:
        running += t.credit if t.credit else -t.debit
        assert t.balance == running
    assert running == result.metadata["closing_balance"] == Decimal("37511.46")
    assert {w.code for w in [*result.warnings, *warnings]} == {"month_first_date_order"}
    assert all(t.description and "06/" not in t.description for t in transactions)
    detection = result.metadata["currency_detection"]
    assert (detection["code"], detection["status"]) == ("USD", "uncertain")
    assert {t.currency for t in transactions} == {"XXX"}


@pytest.mark.integration
def test_actual_trans1_pdf_upload_and_persist(client: TestClient, tmp_path: Path) -> None:
    """Verify full API upload -> OCR -> period inference -> persistence for trans1.pdf.

    Uses an isolated tmp_path upload directory and deletes only the test row it creates;
    existing database statements (e.g. 9f188628-203d-4936-9912-7550cb41151c) are never modified.
    """
    pytest.importorskip("rapidocr_onnxruntime")
    pdf_path = _locate_trans1_pdf()
    if pdf_path is None:
        pytest.skip("trans1.pdf not present in uploads/.")
    if not _postgres_is_reachable():
        pytest.skip("Live PostgreSQL instance is not reachable.")

    base = get_settings()
    test_settings = Settings(
        _env_file=None,
        database_url=base.database_url,
        upload_dir=str(tmp_path / "uploads"),
        max_upload_size_mb=10,
        default_currency=base.default_currency,
        ocr_enabled=True,
        ocr_engine=base.ocr_engine,
        ocr_dpi=300,
    )
    app.dependency_overrides[get_settings] = lambda: test_settings
    created_id: str | None = None
    try:
        resp = client.post(
            "/api/v1/statements/upload",
            files=[("files", ("trans1.pdf", pdf_path.read_bytes(), "application/pdf"))],
        )
        assert resp.status_code == 201, resp.text
        item = resp.json()["results"][0]
        created_id = item["statement_id"]

        assert item["status"] == "completed_with_warnings"
        assert item["extraction_mode"] == "ocr"
        assert item["total_transactions"] == 13
        assert item["opening_balance"] == "34572.23"
        assert item["closing_balance"] == "37511.46"
        # A copy of this statement may already be stored, which adds duplicate warnings.
        assert {w["code"] for w in item["warnings"]} - {"duplicate_transaction"} == {
            "month_first_date_order",
            "currency_needs_confirmation",
        }

        tx_resp = client.get(f"/api/v1/statements/{created_id}/transactions?page=1&page_size=25")
        assert tx_resp.status_code == 200
        txs = tx_resp.json()["items"]
        assert len(txs) == 13
        assert {t["currency"] for t in txs} == {"XXX"}
        assert [t["transaction_date"] for t in txs] == [
            date(2022, 6, d).isoformat() for d in DAYS
        ]

        summary = client.get(f"/api/v1/statements/{created_id}/summary")
        assert summary.status_code == 200
        s_data = summary.json()
        assert s_data["total_transactions"] == 13
        assert s_data["debit_count"] == 8
        assert s_data["credit_count"] == 5
        assert s_data["total_debit"] == "9254.52"
        assert s_data["total_credit"] == "12193.75"
    finally:
        if created_id:
            client.delete(f"/api/v1/statements/{created_id}")
        app.dependency_overrides.pop(get_settings, None)
