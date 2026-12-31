"""Phase 4C tests: migration 0005, currency registry API, upload persistence, and manual confirmation."""

from datetime import date, datetime, timezone
from decimal import Decimal
import importlib.util
from pathlib import Path
import subprocess
import sys
from unittest.mock import MagicMock
import uuid

from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.core.config import Settings, get_settings
from app.db.session import get_engine
from app.main import app
from app.models.statement import Statement
from app.schemas.statement import (
    StatementDetailResponse,
    StatementSummaryResponse,
    StatementUploadItem,
    TransactionResponse,
)
from app.services.statement_service import (
    CurrencyValidationError,
    _build_currency_metadata,
    confirm_statement_currency,
)

BACKEND_DIR = Path(__file__).resolve().parents[1]
MIGRATION_0005_PATH = BACKEND_DIR / "alembic" / "versions" / "0005_statement_currency.py"
EXPECTED_SUPPORTED = {"INR", "USD", "EUR", "GBP", "CAD", "AUD", "JPY", "SGD"}


def _postgres_is_reachable() -> bool:
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except (SQLAlchemyError, OSError):
        return False


def _load_migration_0005():
    spec = importlib.util.spec_from_file_location("migration_0005", MIGRATION_0005_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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
# Unit / API contract tests (no live DB required)
# ---------------------------------------------------------------------------


def test_currency_registry_api_returns_supported_and_unknown(client: TestClient) -> None:
    response = client.get("/api/v1/currencies")
    assert response.status_code == 200
    items = response.json()
    by_code = {item["code"]: item for item in items}

    assert set(by_code) == EXPECTED_SUPPORTED | {"XXX"}
    assert "CHF" not in by_code
    assert "CNY" not in by_code
    assert "BTC" not in by_code

    for code in EXPECTED_SUPPORTED:
        entry = by_code[code]
        assert entry["supported"] is True
        assert entry["is_known"] is True
        assert entry["symbol"]
        assert entry["name"]
        assert entry["locale"]
        assert entry["decimal_places"] == (0 if code == "JPY" else 2)

    unknown = by_code["XXX"]
    assert unknown["name"] == "Unknown Currency"
    assert unknown["symbol"] == "XXX"
    assert unknown["supported"] is False
    assert unknown["is_known"] is False
    assert unknown["decimal_places"] == 2


def test_currency_decimal_serialization_precision() -> None:
    now = datetime.now(timezone.utc)
    sid = uuid.uuid4()
    tid = uuid.uuid4()

    jpy_upload = StatementUploadItem(
        statement_id=sid,
        filename="jp.csv",
        status="completed",
        opening_balance=Decimal("10000.00"),
        closing_balance=Decimal("12500.00"),
        currency="JPY",
        currency_status="detected",
        currency_source="explicit_code",
        currency_confidence=Decimal("0.980"),
        is_currency_confirmed=False,
        total_transactions=1,
        warnings_count=0,
        message="ok",
    ).model_dump(mode="json")
    assert jpy_upload["opening_balance"] == "10000"
    assert jpy_upload["closing_balance"] == "12500"
    assert jpy_upload["currency_confidence"] == "0.980"

    jpy_detail = StatementDetailResponse(
        id=sid,
        original_filename="jp.csv",
        file_type="csv",
        file_size=128,
        status="completed",
        total_transactions=1,
        warnings_count=0,
        opening_balance=Decimal("10000.00"),
        closing_balance=Decimal("12500.00"),
        currency="JPY",
        currency_status="detected",
        currency_source="explicit_code",
        currency_confidence=Decimal("0.980"),
        is_currency_confirmed=False,
        created_at=now,
        updated_at=now,
    ).model_dump(mode="json")
    assert jpy_detail["opening_balance"] == "10000"
    assert jpy_detail["closing_balance"] == "12500"

    jpy_summary = StatementSummaryResponse(
        statement_id=sid,
        status="completed",
        total_transactions=1,
        debit_count=1,
        credit_count=0,
        duplicate_count=0,
        total_debit=Decimal("500.00"),
        total_credit=Decimal("0.00"),
        net_amount=Decimal("-500.00"),
        currency="JPY",
        currency_status="detected",
        currency_source="explicit_code",
        currency_confidence=Decimal("0.980"),
        is_currency_confirmed=False,
        warnings_count=0,
    ).model_dump(mode="json")
    assert jpy_summary["total_debit"] == "500"
    assert jpy_summary["total_credit"] == "0"
    assert jpy_summary["net_amount"] == "-500"

    jpy_tx = TransactionResponse(
        id=tid,
        statement_id=sid,
        row_index=1,
        transaction_date=date(2026, 1, 2),
        description="TOKYO METRO",
        debit=Decimal("500.00"),
        credit=None,
        amount=Decimal("500.00"),
        transaction_type="debit",
        balance=Decimal("12500.00"),
        currency="JPY",
        created_at=now,
    ).model_dump(mode="json")
    assert jpy_tx["debit"] == "500"
    assert jpy_tx["amount"] == "500"
    assert jpy_tx["balance"] == "12500"

    usd_tx = TransactionResponse(
        id=tid,
        statement_id=sid,
        row_index=1,
        transaction_date=date(2026, 1, 2),
        description="COFFEE SHOP",
        debit=Decimal("5.50"),
        credit=None,
        amount=Decimal("5.50"),
        transaction_type="debit",
        balance=Decimal("94.50"),
        currency="USD",
        created_at=now,
    ).model_dump(mode="json")
    assert usd_tx["debit"] == "5.50"
    assert usd_tx["amount"] == "5.50"
    assert usd_tx["balance"] == "94.50"


@pytest.mark.parametrize(
    ("detection", "applied", "expected"),
    [
        (
            {"code": "INR", "status": "detected", "source": "explicit_code", "confidence": "0.980"},
            "INR",
            ("INR", "detected", "explicit_code", Decimal("0.980"), False),
        ),
        (
            {
                "code": "USD",
                "status": "uncertain",
                "source": "header_symbol_with_region",
                "confidence": "0.800",
            },
            "XXX",
            ("XXX", "uncertain", "header_symbol_with_region", Decimal("0.800"), False),
        ),
        (
            {"code": "XXX", "status": "unknown", "source": "none", "confidence": "0.000"},
            "XXX",
            ("XXX", "unknown", "none", Decimal("0.000"), False),
        ),
        (
            {"code": "XXX", "status": "bogus", "source": "none", "confidence": "2.5"},
            "XXX",
            ("XXX", "unknown", "none", None, False),
        ),
        (None, "XXX", ("XXX", "unknown", "none", None, False)),
    ],
)
def test_build_currency_metadata(detection, applied, expected) -> None:
    assert _build_currency_metadata(detection, applied) == expected


@pytest.mark.parametrize("bad_code", ["XXX", "ZZZ", "BTC", "CHF", "US", "EURO"])
def test_confirm_currency_endpoint_rejects_invalid_codes_with_422(
    client: TestClient,
    bad_code: str,
) -> None:
    response = client.patch(
        f"/api/v1/statements/{uuid.uuid4()}/currency",
        json={"currency": bad_code},
    )
    assert response.status_code == 422


def test_confirm_statement_currency_rolls_back_on_db_failure() -> None:
    db = MagicMock()
    db.commit.side_effect = SQLAlchemyError("simulated commit failure")
    stmt = Statement(
        id=uuid.uuid4(),
        original_filename="test.csv",
        stored_filename="test.csv",
        file_type="csv",
        file_size=10,
        status="completed",
        currency="XXX",
        currency_status="unknown",
        currency_source="none",
        is_currency_confirmed=False,
    )

    with pytest.raises(SQLAlchemyError):
        confirm_statement_currency(db, stmt, "USD")

    db.execute.assert_called_once()
    db.commit.assert_called_once()
    db.rollback.assert_called_once()
    db.refresh.assert_not_called()


def test_confirm_statement_currency_service_rejects_unsupported() -> None:
    db = MagicMock()
    stmt = Statement(
        id=uuid.uuid4(),
        original_filename="test.csv",
        stored_filename="test.csv",
        file_type="csv",
        file_size=10,
        status="completed",
    )
    with pytest.raises(CurrencyValidationError):
        confirm_statement_currency(db, stmt, "XXX")
    db.execute.assert_not_called()


def test_alembic_0005_offline_upgrade_and_downgrade_sql() -> None:
    alembic_exe = Path(sys.executable).with_name("alembic.exe")
    cmd_base = [str(alembic_exe)] if alembic_exe.exists() else [sys.executable, "-m", "alembic"]

    up = subprocess.run(
        [*cmd_base, "upgrade", "0004_statement_ocr_metadata:0005_statement_currency", "--sql"],
        cwd=BACKEND_DIR,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "ALTER TABLE statements ADD COLUMN currency VARCHAR(8)" in up.stdout
    assert "currency_status VARCHAR(24)" in up.stdout
    assert "currency_source VARCHAR(32)" in up.stdout
    assert "currency_confidence NUMERIC(4, 3)" in up.stdout
    assert "is_currency_confirmed BOOLEAN" in up.stdout
    assert "ck_statements_valid_currency" in up.stdout
    assert "ck_statements_valid_currency_status" in up.stdout
    assert "ck_statements_valid_currency_confidence" in up.stdout
    assert "legacy_default" in up.stdout

    down = subprocess.run(
        [*cmd_base, "downgrade", "0005_statement_currency:0004_statement_ocr_metadata", "--sql"],
        cwd=BACKEND_DIR,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "DROP CONSTRAINT ck_statements_valid_currency_confidence" in down.stdout
    assert "DROP CONSTRAINT ck_statements_valid_currency_status" in down.stdout
    assert "DROP CONSTRAINT ck_statements_valid_currency" in down.stdout
    assert "DROP COLUMN currency" in down.stdout
    assert "DROP COLUMN is_currency_confirmed" in down.stdout


# ---------------------------------------------------------------------------
# Live PostgreSQL integration tests (isolated, non-destructive)
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_migration_0005_upgrade_backfill_constraints_and_downgrade_isolated_schema() -> None:
    """Exercise the real 0005 migration inside a temporary PostgreSQL schema.

    Never modifies the live `public` schema or existing statement records.
    """
    if not _postgres_is_reachable():
        pytest.skip("Live PostgreSQL instance is not reachable.")

    mig = _load_migration_0005()
    schema_name = f"test_mig0005_{uuid.uuid4().hex[:12]}"
    engine = get_engine()

    s_inr = uuid.uuid4()
    s_usd = uuid.uuid4()
    s_conflict = uuid.uuid4()
    s_empty = uuid.uuid4()
    s_invalid_tx = uuid.uuid4()
    s_new = uuid.uuid4()

    with engine.connect() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema_name}"))
        conn.commit()
        try:
            conn.execute(text(f"SET search_path TO {schema_name}"))
            # Minimal pre-0005 schema matching 0004_statement_ocr_metadata
            conn.execute(
                text(
                    """
                    CREATE TABLE statements (
                        id UUID PRIMARY KEY,
                        original_filename VARCHAR(255) NOT NULL,
                        stored_filename VARCHAR(255) UNIQUE NOT NULL,
                        file_type VARCHAR(16) NOT NULL,
                        file_size BIGINT NOT NULL,
                        status VARCHAR(32) NOT NULL,
                        total_transactions INTEGER NOT NULL DEFAULT 0
                    );
                    CREATE TABLE transactions (
                        id UUID PRIMARY KEY,
                        statement_id UUID NOT NULL REFERENCES statements(id) ON DELETE CASCADE,
                        amount NUMERIC(18, 2) NOT NULL,
                        currency VARCHAR(8) NOT NULL DEFAULT 'INR'
                    );
                    """
                )
            )
            conn.execute(
                text(
                    """
                    INSERT INTO statements (id, original_filename, stored_filename, file_type, file_size, status, total_transactions)
                    VALUES
                        (:s_inr, 'inr.csv', 'inr.csv', 'csv', 100, 'completed', 2),
                        (:s_usd, 'usd.csv', 'usd.csv', 'csv', 100, 'completed', 1),
                        (:s_conflict, 'mix.csv', 'mix.csv', 'csv', 100, 'completed', 2),
                        (:s_empty, 'empty.csv', 'empty.csv', 'csv', 100, 'failed', 0),
                        (:s_invalid_tx, 'bad.csv', 'bad.csv', 'csv', 100, 'completed', 1)
                    """
                ),
                {
                    "s_inr": s_inr,
                    "s_usd": s_usd,
                    "s_conflict": s_conflict,
                    "s_empty": s_empty,
                    "s_invalid_tx": s_invalid_tx,
                },
            )
            conn.execute(
                text(
                    """
                    INSERT INTO transactions (id, statement_id, amount, currency)
                    VALUES
                        (:t1, :s_inr, 100.50, 'INR'),
                        (:t2, :s_inr, 250.25, ' inr '),
                        (:t3, :s_usd, 49.99, 'USD'),
                        (:t4, :s_conflict, 10.00, 'INR'),
                        (:t5, :s_conflict, 20.00, 'USD'),
                        (:t6, :s_invalid_tx, 99.00, 'ZZZ')
                    """
                ),
                {
                    "t1": uuid.uuid4(),
                    "t2": uuid.uuid4(),
                    "t3": uuid.uuid4(),
                    "t4": uuid.uuid4(),
                    "t5": uuid.uuid4(),
                    "t6": uuid.uuid4(),
                    "s_inr": s_inr,
                    "s_usd": s_usd,
                    "s_conflict": s_conflict,
                    "s_invalid_tx": s_invalid_tx,
                },
            )
            conn.commit()

            # Execute real upgrade()
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                mig.upgrade()
            conn.commit()

            rows = {
                row.id: row
                for row in conn.execute(
                    text(
                        "SELECT id, currency, currency_status, currency_source, currency_confidence, is_currency_confirmed FROM statements"
                    )
                )
            }
            for sid, expected_currency in (
                (s_inr, "INR"),
                (s_usd, "USD"),
                (s_conflict, "XXX"),
                (s_empty, "XXX"),
                (s_invalid_tx, "XXX"),
            ):
                assert rows[sid].currency == expected_currency
                assert rows[sid].currency_status == "unverified"
                assert rows[sid].currency_source == "legacy_default"
                assert rows[sid].currency_confidence is None
                assert rows[sid].is_currency_confirmed is False

            # Transaction rows and amounts must remain completely untouched
            tx_amounts = sorted(
                conn.execute(text("SELECT amount, currency FROM transactions")).all(),
                key=lambda r: r.amount,
            )
            assert [(r.amount, r.currency) for r in tx_amounts] == [
                (Decimal("10.00"), "INR"),
                (Decimal("20.00"), "USD"),
                (Decimal("49.99"), "USD"),
                (Decimal("99.00"), "ZZZ"),
                (Decimal("100.50"), "INR"),
                (Decimal("250.25"), " inr "),
            ]

            # Defaults on newly inserted statement
            conn.execute(
                text(
                    "INSERT INTO statements (id, original_filename, stored_filename, file_type, file_size, status) "
                    "VALUES (:id, 'new.csv', 'new.csv', 'csv', 50, 'uploaded')"
                ),
                {"id": s_new},
            )
            conn.commit()
            new_row = conn.execute(
                text(
                    "SELECT currency, currency_status, currency_source, currency_confidence, is_currency_confirmed "
                    "FROM statements WHERE id = :id"
                ),
                {"id": s_new},
            ).one()
            assert (
                new_row.currency,
                new_row.currency_status,
                new_row.currency_source,
                new_row.currency_confidence,
                new_row.is_currency_confirmed,
            ) == ("XXX", "unknown", "none", None, False)

            # Check constraints reject invalid values
            for bad_sql in (
                "UPDATE statements SET currency = 'ZZZ' WHERE id = :id",
                "UPDATE statements SET currency_status = 'guessed' WHERE id = :id",
                "UPDATE statements SET currency_confidence = 1.500 WHERE id = :id",
                "UPDATE statements SET currency_confidence = -0.100 WHERE id = :id",
            ):
                with pytest.raises(IntegrityError):
                    conn.execute(text(bad_sql), {"id": s_new})
                conn.rollback()
                conn.execute(text(f"SET search_path TO {schema_name}"))

            # Execute real downgrade() and verify only the 5 new columns & constraints were removed
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                mig.downgrade()
            conn.commit()

            cols = set(
                conn.scalars(
                    text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_schema = :schema AND table_name = 'statements'"
                    ),
                    {"schema": schema_name},
                ).all()
            )
            for removed in (
                "currency",
                "currency_status",
                "currency_source",
                "currency_confidence",
                "is_currency_confirmed",
            ):
                assert removed not in cols
            assert "original_filename" in cols
            assert "status" in cols

            tx_count = conn.scalar(text("SELECT COUNT(*) FROM transactions"))
            assert tx_count == 6
        finally:
            conn.rollback()
            conn.execute(text("RESET search_path"))
            conn.execute(text(f"DROP SCHEMA IF EXISTS {schema_name} CASCADE"))
            conn.commit()


@pytest.mark.integration
def test_upload_persists_currency_metadata_and_confirm_endpoint_updates_atomically(
    client: TestClient,
    tmp_path: Path,
) -> None:
    if not _postgres_is_reachable():
        pytest.skip("Live PostgreSQL instance is not reachable.")

    test_settings = _make_test_settings(tmp_path)
    app.dependency_overrides[get_settings] = lambda: test_settings
    created_ids: list[str] = []

    try:
        # 1. Detected INR statement
        inr_csv = (
            "Date,Description,Reference,Debit (INR),Credit,Balance\n"
            "2026-02-01,SWIGGY ORDER,R1,450.25,,9549.75\n"
            "2026-02-02,SALARY CREDIT,R2,,50000.00,59549.75\n"
        ).encode("utf-8")
        r_inr = client.post(
            "/api/v1/statements/upload",
            files=[("files", ("inr_stmt.csv", inr_csv, "text/csv"))],
        )
        assert r_inr.status_code == 201, r_inr.text
        inr_item = r_inr.json()["results"][0]
        inr_id = inr_item["statement_id"]
        created_ids.append(inr_id)

        assert inr_item["currency"] == "INR"
        assert inr_item["currency_status"] == "detected"
        assert inr_item["is_currency_confirmed"] is False
        assert inr_item["currency_confidence"] is not None

        # Verify statement list, detail, and summary all expose currency metadata
        detail = client.get(f"/api/v1/statements/{inr_id}").json()
        assert detail["currency"] == "INR"
        assert detail["currency_status"] == "detected"
        assert detail["is_currency_confirmed"] is False

        listing = client.get("/api/v1/statements?page=1&page_size=20").json()["items"]
        listed = next(item for item in listing if item["id"] == inr_id)
        assert listed["currency"] == "INR"
        assert listed["currency_status"] == "detected"

        summary = client.get(f"/api/v1/statements/{inr_id}/summary").json()
        assert summary["currency"] == "INR"
        assert summary["currency_status"] == "detected"
        assert summary["total_debit"] == "450.25"
        assert summary["total_credit"] == "50000.00"

        # 2. Uncertain bare-dollar CSV statement -> XXX, uncertain, ambiguous_symbol, unconfirmed
        uncertain_csv = (
            "Date,Description,Debit,Credit,Balance\n"
            "2026-02-01,COFFEE SHOP,$12.50,,$987.50\n"
        ).encode("utf-8")
        r_unc = client.post(
            "/api/v1/statements/upload",
            files=[("files", ("bare_dollar.csv", uncertain_csv, "text/csv"))],
        )
        assert r_unc.status_code == 201, r_unc.text
        unc_item = r_unc.json()["results"][0]
        unc_id = unc_item["statement_id"]
        created_ids.append(unc_id)

        assert unc_item["currency"] == "XXX"
        assert unc_item["currency_status"] == "uncertain"
        assert unc_item["currency_source"] == "ambiguous_symbol"
        assert unc_item["currency_confidence"] == "0.000"
        assert unc_item["is_currency_confirmed"] is False

        txs_before = client.get(f"/api/v1/statements/{unc_id}/transactions").json()["items"]
        assert {t["currency"] for t in txs_before} == {"XXX"}

        # Confirm USD manually and verify statement + child transactions update together
        confirm_usd = client.patch(
            f"/api/v1/statements/{unc_id}/currency",
            json={"currency": "usd"},
        )
        assert confirm_usd.status_code == 200, confirm_usd.text
        c_data = confirm_usd.json()
        assert c_data["currency"] == "USD"
        assert c_data["currency_status"] == "confirmed"
        assert c_data["currency_source"] == "manual"
        assert c_data["currency_confidence"] == "1.000"
        assert c_data["is_currency_confirmed"] is True

        txs_after = client.get(f"/api/v1/statements/{unc_id}/transactions").json()["items"]
        assert {t["currency"] for t in txs_after} == {"USD"}
        # Amounts, dates, descriptions, categories, references must be unchanged
        for before, after in zip(txs_before, txs_after, strict=True):
            assert after["amount"] == before["amount"]
            assert after["debit"] == before["debit"]
            assert after["credit"] == before["credit"]
            assert after["balance"] == before["balance"]
            assert after["transaction_date"] == before["transaction_date"]
            assert after["description"] == before["description"]
            assert after["category"] == before["category"]
            assert after["reference_number"] == before["reference_number"]

        # Summary reflects confirmed USD
        unc_summary = client.get(f"/api/v1/statements/{unc_id}/summary").json()
        assert unc_summary["currency"] == "USD"
        assert unc_summary["currency_status"] == "confirmed"
        assert unc_summary["is_currency_confirmed"] is True

        # 3. Manual correction INR -> USD -> INR works
        corr_inr = client.patch(
            f"/api/v1/statements/{unc_id}/currency",
            json={"currency": "INR"},
        )
        assert corr_inr.status_code == 200
        assert corr_inr.json()["currency"] == "INR"
        assert corr_inr.json()["currency_status"] == "confirmed"
        assert {
            t["currency"]
            for t in client.get(f"/api/v1/statements/{unc_id}/transactions").json()["items"]
        } == {"INR"}

        # 4. Unknown currency statement -> XXX -> manually corrected to CAD
        unk_csv = (
            "Date,Description,Debit,Credit,Balance\n"
            "2026-02-05,CORNER STORE,25.00,,500.00\n"
            "2026-02-06,REFUND,,5.00,505.00\n"
        ).encode("utf-8")
        r_unk = client.post(
            "/api/v1/statements/upload",
            files=[("files", ("unknown_stmt.csv", unk_csv, "text/csv"))],
        )
        assert r_unk.status_code == 201, r_unk.text
        unk_item = r_unk.json()["results"][0]
        unk_id = unk_item["statement_id"]
        created_ids.append(unk_id)

        assert unk_item["currency"] == "XXX"
        assert unk_item["currency_status"] == "unknown"
        assert unk_item["is_currency_confirmed"] is False

        corr_cad = client.patch(
            f"/api/v1/statements/{unk_id}/currency",
            json={"currency": "CAD"},
        )
        assert corr_cad.status_code == 200
        assert corr_cad.json()["currency"] == "CAD"
        assert corr_cad.json()["currency_status"] == "confirmed"
        assert corr_cad.json()["currency_source"] == "manual"
        assert corr_cad.json()["currency_confidence"] == "1.000"
        assert corr_cad.json()["is_currency_confirmed"] is True
        cad_txs = client.get(f"/api/v1/statements/{unk_id}/transactions").json()["items"]
        assert {t["currency"] for t in cad_txs} == {"CAD"}
        assert [t["amount"] for t in cad_txs] == ["25.00", "5.00"]

        # 5. JPY statement serializes with 0 decimal places
        jpy_csv = (
            "Date,Description,Debit (JPY),Credit,Balance\n"
            "2026-02-10,TOKYO METRO,500,,12500\n"
        ).encode("utf-8")
        r_jpy = client.post(
            "/api/v1/statements/upload",
            files=[("files", ("jpy_stmt.csv", jpy_csv, "text/csv"))],
        )
        assert r_jpy.status_code == 201, r_jpy.text
        jpy_item = r_jpy.json()["results"][0]
        jpy_id = jpy_item["statement_id"]
        created_ids.append(jpy_id)
        assert jpy_item["currency"] == "JPY"
        assert jpy_item["closing_balance"] == "12500"
        jpy_summary = client.get(f"/api/v1/statements/{jpy_id}/summary").json()
        assert jpy_summary["total_debit"] == "500"
        assert jpy_summary["total_credit"] == "0"
        assert jpy_summary["net_amount"] == "-500"
        jpy_tx = client.get(f"/api/v1/statements/{jpy_id}/transactions").json()["items"][0]
        assert jpy_tx["debit"] == "500"
        assert jpy_tx["amount"] == "500"
        assert jpy_tx["balance"] == "12500"

        # 6. Missing statement returns 404
        missing = client.patch(
            f"/api/v1/statements/{uuid.uuid4()}/currency",
            json={"currency": "EUR"},
        )
        assert missing.status_code == 404
    finally:
        for sid in created_ids:
            client.delete(f"/api/v1/statements/{sid}")
        app.dependency_overrides.pop(get_settings, None)
