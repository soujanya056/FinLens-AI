"""Top-level API v1 router registry."""

from fastapi import APIRouter

from app.api.routes import health, statements

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(statements.router)
