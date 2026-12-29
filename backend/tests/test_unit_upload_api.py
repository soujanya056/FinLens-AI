"""Unit tests for upload validation, size limits, and filename sanitization."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings, get_settings
from app.main import app
from app.services.file_storage import FileValidationError, sanitize_original_filename


def test_sanitize_original_filename_prevents_path_traversal() -> None:
    assert sanitize_original_filename("../../etc/passwd.csv") == "passwd.csv"
    assert sanitize_original_filename(r"C:\secret\folder\statement.pdf") == "statement.pdf"
    with pytest.raises(FileValidationError):
        sanitize_original_filename("")


def test_upload_rejects_unsupported_extension(client: TestClient) -> None:
    response = client.post(
        "/api/v1/statements/upload",
        files=[("files", ("malware.exe", b"MZ\x90\x00", "application/octet-stream"))],
    )
    assert response.status_code == 415


def test_upload_rejects_spoofed_pdf_magic_bytes(client: TestClient) -> None:
    response = client.post(
        "/api/v1/statements/upload",
        files=[("files", ("fake.pdf", b"not really a pdf", "application/pdf"))],
    )
    assert response.status_code == 415


def test_upload_rejects_empty_file(client: TestClient) -> None:
    response = client.post(
        "/api/v1/statements/upload",
        files=[("files", ("empty.csv", b"", "text/csv"))],
    )
    assert response.status_code == 400


def test_upload_rejects_oversized_file(client: TestClient, tmp_path: Path) -> None:
    small_settings = Settings(
        _env_file=None,
        upload_dir=str(tmp_path / "uploads"),
        max_upload_size_mb=1,
    )
    app.dependency_overrides[get_settings] = lambda: small_settings
    try:
        oversized = b"a" * (1024 * 1024 + 10)
        response = client.post(
            "/api/v1/statements/upload",
            files=[("files", ("huge.csv", oversized, "text/csv"))],
        )
    finally:
        app.dependency_overrides.pop(get_settings, None)

    assert response.status_code == 413
