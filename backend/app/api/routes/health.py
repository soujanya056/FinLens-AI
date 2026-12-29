"""Health check endpoints for API and PostgreSQL readiness."""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.health import DatabaseHealthResponse, HealthResponse
from app.services.health_service import check_database_connection

router = APIRouter(prefix="/health", tags=["Health"])


@router.get(
    "",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="API health check",
)
def get_health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Return basic application status metadata."""
    return HealthResponse(
        app_name=settings.app_name,
        status="healthy",
        api_version=settings.api_version,
        environment=settings.app_env,
    )


@router.get(
    "/db",
    response_model=DatabaseHealthResponse,
    summary="Database health check",
)
def get_database_health(
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DatabaseHealthResponse:
    """Test an actual PostgreSQL connection without exposing credentials."""
    is_connected = check_database_connection(db)

    if is_connected:
        return DatabaseHealthResponse(
            app_name=settings.app_name,
            status="healthy",
            database="connected",
            api_version=settings.api_version,
        )

    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return DatabaseHealthResponse(
        app_name=settings.app_name,
        status="unhealthy",
        database="unavailable",
        api_version=settings.api_version,
        detail="Database connection check failed.",
    )
