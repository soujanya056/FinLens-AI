"""Shared Pytest fixtures for backend tests."""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient without touching real PostgreSQL."""
    with TestClient(app) as test_client:
        yield test_client
