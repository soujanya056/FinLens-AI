"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve repository root .env (FinLens-AI/.env) as well as backend/.env
REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_SECRET_KEY = "change-me-in-local-env"


class Settings(BaseSettings):
    """Typed application settings validated via Pydantic."""

    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = Field(default="FinLens AI")
    app_env: Literal["development", "staging", "production", "testing"] = Field(
        default="development"
    )
    debug: bool = Field(default=False)
    log_level: str = Field(default="INFO")
    api_version: str = Field(default="1.0.0")
    api_v1_prefix: str = Field(default="/api/v1")

    # Security (must be overridden in production)
    secret_key: str = Field(default=DEFAULT_SECRET_KEY)

    # Database — PostgreSQL only (no silent SQLite fallback)
    database_url: str = Field(
        default="postgresql://postgres:postgres@localhost:5432/finlens_ai",
        description="PostgreSQL connection URL.",
    )

    # CORS origins as comma-separated string
    cors_origins: str = Field(default="http://localhost:5173")
    frontend_url: str = Field(default="http://localhost:5173")

    # Optional future integrations
    gemini_api_key: str | None = Field(default=None)
    upload_dir: str = Field(default="./uploads")
    max_upload_size_mb: int = Field(default=10, ge=1, le=100)
    default_currency: str = Field(default="INR", min_length=3, max_length=8)

    # Local OCR settings (Tesseract + PyMuPDF + optional RapidOCR — strictly local)
    ocr_enabled: bool = Field(default=True)
    ocr_engine: Literal["auto", "tesseract", "rapidocr"] = Field(default="auto")
    ocr_dpi: int = Field(default=300, ge=150, le=600)
    ocr_language: str = Field(default="eng", min_length=2, max_length=32)
    ocr_min_text_chars: int = Field(default=25, ge=5, le=500)
    ocr_low_confidence_threshold: int = Field(default=70, ge=0, le=100)
    tesseract_cmd: str | None = Field(default=None)

    @field_validator("database_url")
    @classmethod
    def validate_postgres_url(cls, value: str) -> str:
        """Ensure the configured database URL targets PostgreSQL."""
        cleaned = value.strip()
        allowed_prefixes = (
            "postgresql://",
            "postgresql+psycopg://",
            "postgres://",
        )
        if not cleaned.startswith(allowed_prefixes):
            raise ValueError(
                "DATABASE_URL must be a PostgreSQL URL "
                "(postgresql:// or postgresql+psycopg://). SQLite fallback is disabled."
            )
        return cleaned

    @model_validator(mode="after")
    def validate_production_secret_key(self) -> "Settings":
        """Reject default or empty secret keys when running in production."""
        if self.app_env == "production":
            cleaned = self.secret_key.strip()
            if not cleaned or cleaned == DEFAULT_SECRET_KEY:
                raise ValueError(
                    "SECRET_KEY must be set to a strong non-default value when APP_ENV=production."
                )
        return self

    @property
    def sqlalchemy_database_url(self) -> str:
        """Normalize PostgreSQL URLs to explicitly use the Psycopg 3 driver."""
        if self.database_url.startswith("postgres://"):
            return self.database_url.replace("postgres://", "postgresql+psycopg://", 1)
        if self.database_url.startswith("postgresql://"):
            return self.database_url.replace("postgresql://", "postgresql+psycopg://", 1)
        return self.database_url

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        origins = [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]
        if self.frontend_url.strip() and self.frontend_url.strip() not in origins:
            origins.append(self.frontend_url.strip())
        return origins


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
