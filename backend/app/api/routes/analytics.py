"""API routes for deterministic SQL-backed financial analytics."""

from datetime import date
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.analytics import (
    AnalyticsOverviewResponse,
    CategoryAnalyticsResponse,
    IncomeAnalyticsResponse,
    MonthlyAnalyticsResponse,
    SpendingInsightsResponse,
)
from app.services.analytics.analytics_service import (
    get_analytics_overview,
    get_category_analytics,
    get_income_analytics,
    get_monthly_analytics,
    get_spending_insights,
)
from app.services.analytics.common import AnalyticsValidationError

router = APIRouter(prefix="/analytics", tags=["Analytics"])


def _handle_error(exc: AnalyticsValidationError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get(
    "/overview",
    response_model=AnalyticsOverviewResponse,
    summary="Overall income, expenses, net cash flow, and key stats",
)
def analytics_overview(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    statement_id: uuid.UUID | None = Query(default=None),
    currency: str | None = Query(default=None, min_length=3, max_length=8),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AnalyticsOverviewResponse:
    try:
        data = get_analytics_overview(
            db,
            start_date=start_date,
            end_date=end_date,
            statement_id=statement_id,
            currency=currency,
            default_currency=settings.default_currency,
        )
    except AnalyticsValidationError as exc:
        raise _handle_error(exc) from exc
    return AnalyticsOverviewResponse.model_validate(data)


@router.get(
    "/monthly",
    response_model=MonthlyAnalyticsResponse,
    summary="Monthly income, expense, and net cash flow trends",
)
def analytics_monthly(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    statement_id: uuid.UUID | None = Query(default=None),
    currency: str | None = Query(default=None, min_length=3, max_length=8),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MonthlyAnalyticsResponse:
    try:
        data = get_monthly_analytics(
            db,
            start_date=start_date,
            end_date=end_date,
            statement_id=statement_id,
            currency=currency,
            default_currency=settings.default_currency,
        )
    except AnalyticsValidationError as exc:
        raise _handle_error(exc) from exc
    return MonthlyAnalyticsResponse.model_validate(data)


@router.get(
    "/categories",
    response_model=CategoryAnalyticsResponse,
    summary="Category-wise expense breakdown",
)
def analytics_categories(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    statement_id: uuid.UUID | None = Query(default=None),
    currency: str | None = Query(default=None, min_length=3, max_length=8),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CategoryAnalyticsResponse:
    try:
        data = get_category_analytics(
            db,
            start_date=start_date,
            end_date=end_date,
            statement_id=statement_id,
            currency=currency,
            default_currency=settings.default_currency,
        )
    except AnalyticsValidationError as exc:
        raise _handle_error(exc) from exc
    return CategoryAnalyticsResponse.model_validate(data)


@router.get(
    "/income",
    response_model=IncomeAnalyticsResponse,
    summary="Income breakdown by category and month",
)
def analytics_income(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    statement_id: uuid.UUID | None = Query(default=None),
    currency: str | None = Query(default=None, min_length=3, max_length=8),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> IncomeAnalyticsResponse:
    try:
        data = get_income_analytics(
            db,
            start_date=start_date,
            end_date=end_date,
            statement_id=statement_id,
            currency=currency,
            default_currency=settings.default_currency,
        )
    except AnalyticsValidationError as exc:
        raise _handle_error(exc) from exc
    return IncomeAnalyticsResponse.model_validate(data)


@router.get(
    "/insights",
    response_model=SpendingInsightsResponse,
    summary="Deterministic spending insights grounded in SQL aggregates",
)
def analytics_insights(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    statement_id: uuid.UUID | None = Query(default=None),
    currency: str | None = Query(default=None, min_length=3, max_length=8),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SpendingInsightsResponse:
    try:
        data = get_spending_insights(
            db,
            start_date=start_date,
            end_date=end_date,
            statement_id=statement_id,
            currency=currency,
            default_currency=settings.default_currency,
        )
    except AnalyticsValidationError as exc:
        raise _handle_error(exc) from exc
    return SpendingInsightsResponse.model_validate(data)
