"""API routes for transaction search, categorization, and category metadata."""

from datetime import date
from typing import Literal
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.statement import Transaction
from app.schemas.categorization import (
    CategorizeTransactionsRequest,
    CategorizeTransactionsResponse,
    CategoryMetadataResponse,
    CategorySummaryResponse,
    UpdateTransactionCategoryRequest,
)
from app.schemas.statement import TransactionListResponse, TransactionResponse
from app.services.analytics.common import CurrencyFilterValidationError
from app.services.categorization.category_registry import list_categories
from app.services.categorization_service import (
    CategoryValidationError,
    categorize_transactions_batch,
    get_categories_summary,
    list_transactions_filtered,
    reset_transaction_category,
    update_transaction_category_manual,
)

router = APIRouter(tags=["Categorization & Transactions"])


@router.get(
    "/categories",
    response_model=list[CategoryMetadataResponse],
    summary="List supported transaction categories",
)
def get_categories() -> list[CategoryMetadataResponse]:
    """Return all configured transaction categories with metadata."""
    return [
        CategoryMetadataResponse(
            name=cat.name,
            slug=cat.slug,
            kind=cat.kind,
            color=cat.color,
            description=cat.description,
        )
        for cat in list_categories()
    ]


@router.get(
    "/categories/summary",
    response_model=CategorySummaryResponse,
    summary="Get transaction counts and totals grouped by category",
)
def get_category_summary_route(
    statement_id: uuid.UUID | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    transaction_type: Literal["debit", "credit"] | None = Query(default=None),
    currency: str | None = Query(default=None, min_length=3, max_length=8),
    db: Session = Depends(get_db),
) -> CategorySummaryResponse:
    """Return SQL-aggregated counts and totals per category."""
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="start_date must be less than or equal to end_date.",
        )
    try:
        return get_categories_summary(
            db,
            statement_id=statement_id,
            start_date=start_date,
            end_date=end_date,
            transaction_type=transaction_type,
            currency=currency,
        )
    except CurrencyFilterValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except CategoryValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get(
    "/transactions",
    response_model=TransactionListResponse,
    summary="Search, filter, sort, and paginate transactions",
)
def search_transactions(
    statement_id: uuid.UUID | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    category: str | None = Query(default=None, max_length=64),
    transaction_type: Literal["debit", "credit"] | None = Query(default=None),
    currency: str | None = Query(default=None, min_length=3, max_length=8),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    sort_by: Literal["date", "amount"] = Query(default="date"),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    db: Session = Depends(get_db),
) -> TransactionListResponse:
    """Return paginated transactions across statements with filters and search."""
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="start_date must be less than or equal to end_date.",
        )
    try:
        items, total, total_pages = list_transactions_filtered(
            db,
            statement_id=statement_id,
            search=search,
            category=category,
            transaction_type=transaction_type,
            currency=currency,
            start_date=start_date,
            end_date=end_date,
            sort_by=sort_by,
            sort_order=sort_order,
            page=page,
            page_size=page_size,
        )
    except CurrencyFilterValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except CategoryValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return TransactionListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post(
    "/transactions/categorize",
    response_model=CategorizeTransactionsResponse,
    summary="Run rule-based categorization on transactions",
)
def categorize_transactions_route(
    payload: CategorizeTransactionsRequest,
    db: Session = Depends(get_db),
) -> CategorizeTransactionsResponse:
    """Categorize transactions deterministically without overwriting manual overrides."""
    return categorize_transactions_batch(
        db,
        statement_id=payload.statement_id,
        only_uncategorized=payload.only_uncategorized,
    )


@router.patch(
    "/transactions/{transaction_id}/category",
    response_model=TransactionResponse,
    summary="Manually update a transaction category",
)
def update_transaction_category_route(
    transaction_id: uuid.UUID,
    payload: UpdateTransactionCategoryRequest,
    db: Session = Depends(get_db),
) -> TransactionResponse:
    """Assign and optionally confirm a manual category on a transaction."""
    tx = db.get(Transaction, transaction_id)
    if tx is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found.",
        )
    try:
        updated = update_transaction_category_manual(
            db,
            tx,
            category=payload.category,
            confirmed=payload.confirmed,
        )
    except CategoryValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return TransactionResponse.model_validate(updated)


@router.post(
    "/transactions/{transaction_id}/recategorize",
    response_model=TransactionResponse,
    summary="Reset a transaction to automatic rule-based categorization",
)
def recategorize_transaction_route(
    transaction_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> TransactionResponse:
    """Clear manual confirmation and re-run automatic rule-based categorization."""
    tx = db.get(Transaction, transaction_id)
    if tx is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found.",
        )
    updated = reset_transaction_category(db, tx)
    return TransactionResponse.model_validate(updated)
