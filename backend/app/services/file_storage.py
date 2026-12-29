"""Secure file validation, sanitization, and local storage for uploaded statements."""

from dataclasses import dataclass
import hashlib
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import uuid
import zipfile
import io

from fastapi import UploadFile

from app.core.config import Settings

ALLOWED_EXTENSIONS: dict[str, set[str]] = {
    "pdf": {"application/pdf", "application/x-pdf", "application/octet-stream"},
    "csv": {
        "text/csv",
        "application/csv",
        "text/plain",
        "application/vnd.ms-excel",
        "application/octet-stream",
    },
    "xlsx": {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/octet-stream",
        "application/zip",
    },
    "xls": {
        "application/vnd.ms-excel",
        "application/octet-stream",
        "application/x-msexcel",
    },
}

_PDF_MAGIC = b"%PDF-"
_XLS_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_ZIP_MAGIC = b"PK\x03\x04"
_READ_CHUNK_SIZE = 64 * 1024  # 64 KiB chunks


class FileValidationError(Exception):
    """Raised when an uploaded file fails security or format validation."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass(slots=True)
class ValidatedUpload:
    """Validated upload payload ready for safe persistence."""

    original_filename: str
    stored_filename: str
    file_type: str
    mime_type: str | None
    file_size: int
    content_hash: str
    content: bytes


def sanitize_original_filename(filename: str | None) -> str:
    """Strip any directory/path traversal segments and control chars from filename."""
    if not filename:
        raise FileValidationError("Uploaded file must include a filename.", status_code=400)

    # Reject Windows and POSIX path components cleanly
    base = PureWindowsPath(PurePosixPath(filename).name).name
    # Remove null bytes and control characters
    cleaned = re.sub(r"[\x00-\x1f\x7f]", "", base).strip()
    cleaned = cleaned.replace("..", "")
    if not cleaned or cleaned in {".", ".."}:
        raise FileValidationError("Invalid filename.", status_code=400)
    return cleaned[:255]


def _extract_file_type(sanitized_filename: str) -> str:
    ext = Path(sanitized_filename).suffix.lower().lstrip(".")
    if ext not in ALLOWED_EXTENSIONS:
        supported = ", ".join(sorted(ALLOWED_EXTENSIONS.keys()))
        raise FileValidationError(
            f"Unsupported file type '.{ext or 'unknown'}'. Supported formats: {supported}.",
            status_code=415,
        )
    return ext


def _validate_file_signature(file_type: str, content: bytes) -> None:
    """Verify actual file bytes match declared extension (never trust extension/MIME alone)."""
    if file_type == "pdf":
        if not content.startswith(_PDF_MAGIC):
            raise FileValidationError(
                "Uploaded file does not have a valid PDF signature.",
                status_code=415,
            )
    elif file_type == "xlsx":
        if not content.startswith(_ZIP_MAGIC):
            raise FileValidationError(
                "Uploaded file does not have a valid XLSX archive signature.",
                status_code=415,
            )
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                names = set(zf.namelist())
                if "[Content_Types].xml" not in names:
                    raise FileValidationError(
                        "Uploaded XLSX file is missing required workbook metadata.",
                        status_code=400,
                    )
        except zipfile.BadZipFile as exc:
            raise FileValidationError(
                "Uploaded XLSX file is corrupted or unreadable.",
                status_code=400,
            ) from exc
    elif file_type == "xls":
        if not content.startswith(_XLS_MAGIC):
            raise FileValidationError(
                "Uploaded file does not have a valid XLS workbook signature.",
                status_code=415,
            )
    elif file_type == "csv":
        if b"\x00" in content:
            raise FileValidationError(
                "Uploaded CSV file contains binary content and is not valid text.",
                status_code=415,
            )


def _validate_mime_type(file_type: str, mime_type: str | None) -> None:
    if not mime_type:
        return
    normalized_mime = mime_type.split(";")[0].strip().lower()
    if normalized_mime and normalized_mime not in ALLOWED_EXTENSIONS[file_type]:
        raise FileValidationError(
            f"Unexpected MIME type '{normalized_mime}' for '.{file_type}' file.",
            status_code=415,
        )


async def read_and_validate_upload(
    upload: UploadFile,
    settings: Settings,
) -> ValidatedUpload:
    """Validate extension, MIME type, size limit, emptiness, and file magic bytes."""
    original_filename = sanitize_original_filename(upload.filename)
    file_type = _extract_file_type(original_filename)
    _validate_mime_type(file_type, upload.content_type)

    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    chunks: list[bytes] = []
    total_size = 0
    hasher = hashlib.sha256()

    while True:
        chunk = await upload.read(_READ_CHUNK_SIZE)
        if not chunk:
            break
        total_size += len(chunk)
        if total_size > max_bytes:
            raise FileValidationError(
                f"File '{original_filename}' exceeds maximum allowed size of {settings.max_upload_size_mb} MB.",
                status_code=413,
            )
        hasher.update(chunk)
        chunks.append(chunk)

    if total_size == 0:
        raise FileValidationError(
            f"File '{original_filename}' is empty.",
            status_code=400,
        )

    content = b"".join(chunks)
    _validate_file_signature(file_type, content)

    stored_filename = f"{uuid.uuid4().hex}.{file_type}"
    return ValidatedUpload(
        original_filename=original_filename,
        stored_filename=stored_filename,
        file_type=file_type,
        mime_type=(upload.content_type or None),
        file_size=total_size,
        content_hash=hasher.hexdigest(),
        content=content,
    )


def get_upload_root(settings: Settings) -> Path:
    """Resolve and ensure the private upload storage directory exists."""
    upload_root = Path(settings.upload_dir)
    if not upload_root.is_absolute():
        upload_root = Path(__file__).resolve().parents[3] / upload_root
    upload_root.mkdir(parents=True, exist_ok=True)
    return upload_root.resolve()


def resolve_safe_storage_path(stored_filename: str, settings: Settings) -> Path:
    """Resolve a stored filename strictly inside upload_dir, preventing path traversal."""
    upload_root = get_upload_root(settings)
    safe_name = Path(stored_filename).name
    target = (upload_root / safe_name).resolve()
    if not target.is_relative_to(upload_root):
        raise FileValidationError("Invalid storage path.", status_code=400)
    return target


def write_upload_safely(validated: ValidatedUpload, settings: Settings) -> Path:
    """Write validated bytes to a unique path under upload_dir."""
    target_path = resolve_safe_storage_path(validated.stored_filename, settings)
    target_path.write_bytes(validated.content)
    return target_path


def delete_stored_file(stored_filename: str, settings: Settings) -> None:
    """Remove a stored statement file if it exists inside upload_dir."""
    try:
        target_path = resolve_safe_storage_path(stored_filename, settings)
        if target_path.exists() and target_path.is_file():
            target_path.unlink()
    except (OSError, FileValidationError):
        # Do not block DB cleanup if an already-missing file cannot be unlinked.
        pass
