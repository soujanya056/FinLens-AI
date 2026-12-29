"""FastAPI application entry point for FinLens AI."""

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import get_settings
from app.db.session import dispose_engine
from app.schemas.health import RootResponse

settings = get_settings()

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    """Manage application startup and shutdown resources."""
    logger.info("Starting %s (%s environment)", settings.app_name, settings.app_env)
    yield
    dispose_engine()
    logger.info("Stopped %s", settings.app_name)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    application = FastAPI(
        title=settings.app_name,
        description=(
            "Financial document intelligence platform API. "
            "Phase 1 provides core configuration, health checks, and PostgreSQL integration."
        ),
        version=settings.api_version,
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(api_router, prefix=settings.api_v1_prefix)

    @application.get("/", response_model=RootResponse, tags=["Root"])
    def read_root() -> RootResponse:
        """Return basic API metadata."""
        return RootResponse(
            name=settings.app_name,
            status="running",
            api_version=settings.api_version,
            docs_url="/docs",
        )

    return application


app = create_app()
