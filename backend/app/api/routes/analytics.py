"""API routes for deterministic SQL-backed financial analytics."""

from datetime import date
from typing import Literal
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.analytics import (
    AnalyticsOverviewResponse,
    CategoriesByCurrencyResponse,
    CategoryAnalyticsResponse,
    CurrencySummariesResponse,
    CurrencyTrendsResponse,
    IncomeAnalyticsResponse,
    MonthlyAnalyticsResponse,
    MonthlyByCurrencyResponse,
    SpendingInsightsResponse,
)
from app.services.analytics.analytics_service import (
    get_analytics_overview,
    get_categories_by_currency,
    get_category_analytics,
    get_currency_summaries,
    get_currency_trends,
    get_income_analytics,
    get_monthly_analytics,
    get_monthly_by_currency,
    get_spending_insights,
)
from app.services.analytics.common import (
    AnalyticsValidationError,
    CurrencyFilterValidationError,
)

router = APIRouter(prefix="/analytics", tags=["Analytics"])


def _handle_error(exc: AnalyticsValidationError) -> HTTPException:
    if isinstance(exc, CurrencyFilterValidationError):
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        )
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


# ---------------------------------------------------------------------------
# Phase 4D: Currency-aware grouped analytics endpoints
# ---------------------------------------------------------------------------


@router.get(
    "/currencies",
    response_model=CurrencySummariesResponse,
    summary="Currency-wise financial summaries (never mixes currencies)",
)
def analytics_currencies(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    statement_id: uuid.UUID | None = Query(default=None),
    currency: str | None = Query(default=None, min_length=3, max_length=8),
    db: Session = Depends(get_db),
) -> CurrencySummariesResponse:
    try:
        data = get_currency_summaries(
            db,
            start_date=start_date,
            end_date=end_date,
            statement_id=statement_id,
            currency=currency,
        )
    except AnalyticsValidationError as exc:
        raise _handle_error(exc) from exc
    return CurrencySummariesResponse.model_validate(data)


@router.get(
    "/monthly/by-currency",
    response_model=MonthlyByCurrencyResponse,
    summary="Monthly debit, credit, and net totals grouped separately by currency",
)
def analytics_monthly_by_currency(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    statement_id: uuid.UUID | None = Query(default=None),
    currency: str | None = Query(default=None, min_length=3, max_length=8),
    db: Session = Depends(get_db),
) -> MonthlyByCurrencyResponse:
    try:
        data = get_monthly_by_currency(
            db,
            start_date=start_date,
            end_date=end_date,
            statement_id=statement_id,
            currency=currency,
        )
    except AnalyticsValidationError as exc:
        raise _handle_error(exc) from exc
    return MonthlyByCurrencyResponse.model_validate(data)


@router.get(
    "/categories/by-currency",
    response_model=CategoriesByCurrencyResponse,
    summary="Category-wise debit and credit breakdowns grouped separately by currency",
)
def analytics_categories_by_currency(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    statement_id: uuid.UUID | None = Query(default=None),
    currency: str | None = Query(default=None, min_length=3, max_length=8),
    db: Session = Depends(get_db),
) -> CategoriesByCurrencyResponse:
    try:
        data = get_categories_by_currency(
            db,
            start_date=start_date,
            end_date=end_date,
            statement_id=statement_id,
            currency=currency,
        )
    except AnalyticsValidationError as exc:
        raise _handle_error(exc) from exc
    return CategoriesByCurrencyResponse.model_validate(data)


@router.get(
    "/trends",
    response_model=CurrencyTrendsResponse,
    summary="Daily or monthly trend series grouped separately by currency",
)
def analytics_trends(
    granularity: Literal["daily", "monthly"] = Query(default="monthly"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    statement_id: uuid.UUID | None = Query(default=None),
    currency: str | None = Query(default=None, min_length=3, max_length=8),
    db: Session = Depends(get_db),
) -> CurrencyTrendsResponse:
    try:
        data = get_currency_trends(
            db,
            start_date=start_date,
            end_date=end_date,
            statement_id=statement_id,
            currency=currency,
            granularity=granularity,
        )
    except AnalyticsValidationError as exc:
        raise _handle_error(exc) from exc
    return CurrencyTrendsResponse.model_validate(data)


# ---------------------------------------------------------------------------
# Existing single-currency endpoints (preserved for backward compatibility)
# ---------------------------------------------------------------------------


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
) -> AnalyticsOverviewResponse:
    try:
        data = get_analytics_overview(
            db,
            start_date=start_date,
            end_date=end_date,
            statement_id=statement_id,
            currency=currency,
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
) -> MonthlyAnalyticsResponse:
    try:
        data = get_monthly_analytics(
            db,
            start_date=start_date,
            end_date=end_date,
            statement_id=statement_id,
            currency=currency,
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
) -> CategoryAnalyticsResponse:
    try:
        data = get_category_analytics(
            db,
            start_date=start_date,
            end_date=end_date,
            statement_id=statement_id,
            currency=currency,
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
) -> IncomeAnalyticsResponse:
    try:
        data = get_income_analytics(
            db,
            start_date=start_date,
            end_date=end_date,
            statement_id=statement_id,
            currency=currency,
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
) -> SpendingInsightsResponse:
    try:
        data = get_spending_insights(
            db,
            start_date=start_date,
            end_date=end_date,
            statement_id=statement_id,
            currency=currency,
        )
    except AnalyticsValidationError as exc:
        raise _handle_error(exc) from exc
    return SpendingInsightsResponse.model_validate(data)
