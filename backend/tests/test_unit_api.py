"""Unit tests for API routes, configuration, and DB failure handling.

These tests do NOT claim to verify a live PostgreSQL connection.
See test_integration_db.py for real PostgreSQL integration checks.
"""

from collections.abc import Generator
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError

from app.core.config import DEFAULT_SECRET_KEY, Settings
from app.db.session import get_db
from app.main import app


def test_root_endpoint(client: TestClient) -> None:
    """Root endpoint returns application metadata."""
    response = client.get("/")
    assert response.status_code == 200
    payload = response.json()
    assert payload["name"] == "FinLens AI"
    assert payload["status"] == "running"
    assert "api_version" in payload
    assert payload["docs_url"] == "/docs"


def test_api_health_endpoint(client: TestClient) -> None:
    """API health endpoint returns healthy status metadata."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["app_name"] == "FinLens AI"
    assert payload["status"] == "healthy"
    assert "api_version" in payload
    assert "environment" in payload


def test_db_health_handles_connection_failure(client: TestClient) -> None:
    """Database health endpoint returns 503 and hides credentials on DB failure."""
    failing_session = MagicMock()
    failing_session.execute.side_effect = OperationalError(
        statement="SELECT 1",
        params={},
        orig=Exception("connection refused postgresql://secret:password@db:5432/finlens_ai"),
    )

    def override_get_db() -> Generator[MagicMock, None, None]:
        yield failing_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        response = client.get("/api/v1/health/db")
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 503
    payload = response.json()
    assert payload["status"] == "unhealthy"
    assert payload["database"] == "unavailable"
    assert "secret" not in str(payload)
    assert "password" not in str(payload)
    assert "postgresql://" not in str(payload)


def test_settings_normalizes_postgres_driver_url() -> None:
    """Plain postgresql:// URLs normalize to Psycopg 3 driver syntax."""
    settings = Settings(
        _env_file=None,
        database_url="postgresql://user:pass@localhost:5432/finlens_ai",
    )
    assert settings.sqlalchemy_database_url == (
        "postgresql+psycopg://user:pass@localhost:5432/finlens_ai"
    )


def test_settings_rejects_sqlite_url() -> None:
    """SQLite URLs are explicitly rejected so no silent fallback can occur."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url="sqlite:///./local.db")


def test_settings_parses_cors_origins_csv() -> None:
    """Comma-separated CORS origins parse cleanly and include frontend_url."""
    settings = Settings(
        _env_file=None,
        cors_origins="http://localhost:5173, http://127.0.0.1:5173",
        frontend_url="http://localhost:3000",
    )
    assert settings.cors_origins_list == [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
    ]


def test_settings_rejects_default_or_empty_secret_key_in_production() -> None:
    """Production environment must reject default or blank secret_key values."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="production")

    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="production", secret_key=DEFAULT_SECRET_KEY)

    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="production", secret_key="   ")


def test_settings_allows_custom_secret_key_in_production() -> None:
    """Production environment accepts an explicit non-default secret_key."""
    settings = Settings(
        _env_file=None,
        app_env="production",
        secret_key="explicit-production-secret-value",
    )
    assert settings.secret_key == "explicit-production-secret-value"


@pytest.mark.parametrize("env", ["development", "testing"])
def test_settings_allows_default_secret_key_in_non_production(env: str) -> None:
    """Development and testing remain functional with the default secret_key."""
    settings = Settings(_env_file=None, app_env=env)  # type: ignore[arg-type]
    assert settings.secret_key == DEFAULT_SECRET_KEY


def test_alembic_handles_percent_encoded_password_in_url() -> None:
    """Alembic env.py handles '%' in PostgreSQL passwords without interpolation errors."""
    backend_dir = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env["DATABASE_URL"] = "postgresql://user:p%40ss%25word@localhost:5432/finlens_ai"

    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head", "--sql"],
        cwd=backend_dir,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "CREATE TABLE system_metadata" in result.stdout
