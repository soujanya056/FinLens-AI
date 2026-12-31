"""Top-level API v1 router registry."""

from fastapi import APIRouter

from app.api.routes import analytics, categories, currencies, health, statements

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(currencies.router)
api_router.include_router(statements.router)
api_router.include_router(categories.router)
api_router.include_router(analytics.router)
