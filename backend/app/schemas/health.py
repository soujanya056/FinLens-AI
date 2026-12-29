"""Health check and root metadata response schemas."""

from typing import Literal

from pydantic import BaseModel


class RootResponse(BaseModel):
    """Response schema for the root endpoint."""

    name: str
    status: Literal["running"]
    api_version: str
    docs_url: str


class HealthResponse(BaseModel):
    """Response schema for the API health endpoint."""

    app_name: str
    status: Literal["healthy"]
    api_version: str
    environment: str


class DatabaseHealthResponse(BaseModel):
    """Response schema for the PostgreSQL health endpoint."""

    app_name: str
    status: Literal["healthy", "unhealthy"]
    database: Literal["connected", "unavailable"]
    api_version: str
    detail: str | None = None
