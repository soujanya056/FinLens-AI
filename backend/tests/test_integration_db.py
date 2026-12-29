"""Integration tests that require a real, running PostgreSQL instance.

Run explicitly with:
    pytest -m integration
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.db.session import get_engine


def _postgres_is_reachable() -> bool:
    """Probe the configured PostgreSQL engine without mocking."""
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except (SQLAlchemyError, OSError):
        return False


@pytest.mark.integration
def test_db_health_endpoint_live_postgres(client: TestClient) -> None:
    """Verify /api/v1/health/db against a real PostgreSQL database."""
    if not _postgres_is_reachable():
        pytest.skip("Live PostgreSQL instance is not reachable; start it via docker compose up -d db")

    response = client.get("/api/v1/health/db")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "healthy"
    assert payload["database"] == "connected"
