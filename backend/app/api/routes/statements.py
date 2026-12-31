"""API routes for financial statement upload, extraction, and transaction retrieval."""

from typing import Literal
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.currency import UpdateStatementCurrencyRequest
from app.schemas.statement import (
    DeleteStatementResponse,
    StatementDetailResponse,
    StatementListResponse,
    StatementSummaryResponse,
    StatementUploadItem,
    StatementUploadResponse,
    TransactionListResponse,
)
from app.services.file_storage import (
    FileValidationError,
    read_and_validate_upload,
)
from app.services.statement_service import (
    CurrencyValidationError,
    confirm_statement_currency,
    delete_statement,
    get_statement_by_id,
    get_statement_summary,
    list_statement_transactions,
    list_statements,
    process_validated_statement,
)

router = APIRouter(prefix="/statements", tags=["Statements"])


@router.post(
    "/upload",
    response_model=StatementUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and extract one or more bank statements",
)
async def upload_statements(
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> StatementUploadResponse:
    """Validate, store, extract, normalize, and persist uploaded PDF/CSV/Excel statements."""
    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one statement file must be provided.",
        )

    results: list[StatementUploadItem] = []
    single_file = len(files) == 1

    for upload in files:
        try:
            validated = await read_and_validate_upload(upload, settings)
        except FileValidationError as exc:
            if single_file:
                raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
            results.append(
                StatementUploadItem(
                    statement_id=None,
                    filename=(upload.filename or "unknown")[:255],
                    status="failed",
                    total_transactions=0,
                    warnings_count=0,
                    message="File validation failed.",
                    extraction_error=exc.message,
                )
            )
            continue
        finally:
            await upload.close()

        item = process_validated_statement(db, validated, settings)
        results.append(item)

    succeeded = sum(1 for item in results if item.status in {"completed", "completed_with_warnings"})
    failed = len(results) - succeeded

    return StatementUploadResponse(
        results=results,
        total_files=len(results),
        succeeded=succeeded,
        failed=failed,
    )


@router.get(
    "",
    response_model=StatementListResponse,
    summary="List uploaded statements",
)
def get_statements(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> StatementListResponse:
    """Return a paginated list of uploaded statements ordered by newest first."""
    items, total, total_pages = list_statements(db, page=page, page_size=page_size)
    return StatementListResponse(
        items=[StatementDetailResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get(
    "/{statement_id}",
    response_model=StatementDetailResponse,
    summary="Get statement details",
)
def get_statement(
    statement_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> StatementDetailResponse:
    """Retrieve metadata, extraction status, and validation warnings for a statement."""
    statement = get_statement_by_id(db, statement_id)
    if statement is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Statement not found.",
        )
    return StatementDetailResponse.model_validate(statement)


@router.get(
    "/{statement_id}/transactions",
    response_model=TransactionListResponse,
    summary="List extracted transactions for a statement",
)
def get_statement_transactions(
    statement_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    transaction_type: Literal["debit", "credit"] | None = Query(default=None),
    db: Session = Depends(get_db),
) -> TransactionListResponse:
    """Return paginated normalized transactions for a statement."""
    statement = get_statement_by_id(db, statement_id)
    if statement is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Statement not found.",
        )

    items, total, total_pages = list_statement_transactions(
        db,
        statement_id=statement_id,
        page=page,
        page_size=page_size,
        transaction_type=transaction_type,
    )
    return TransactionListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get(
    "/{statement_id}/summary",
    response_model=StatementSummaryResponse,
    summary="Get extraction-level summary for a statement",
)
def get_statement_extraction_summary(
    statement_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> StatementSummaryResponse:
    """Return extraction-level transaction counts and debit/credit totals."""
    statement = get_statement_by_id(db, statement_id)
    if statement is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Statement not found.",
        )
    return get_statement_summary(db, statement)


@router.patch(
    "/{statement_id}/currency",
    response_model=StatementDetailResponse,
    summary="Manually confirm or correct a statement currency",
)
def update_statement_currency(
    statement_id: uuid.UUID,
    payload: UpdateStatementCurrencyRequest,
    db: Session = Depends(get_db),
) -> StatementDetailResponse:
    """Atomically set a statement's currency and cascade it to all child transactions."""
    statement = get_statement_by_id(db, statement_id)
    if statement is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Statement not found.",
        )
    try:
        updated = confirm_statement_currency(db, statement, payload.currency)
    except CurrencyValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update statement currency.",
        ) from exc
    return StatementDetailResponse.model_validate(updated)


@router.delete(
    "/{statement_id}",
    response_model=DeleteStatementResponse,
    summary="Delete a statement and its transactions",
)
def remove_statement(
    statement_id: uuid.UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DeleteStatementResponse:
    """Delete a statement record, cascaded transactions, and stored file."""
    statement = get_statement_by_id(db, statement_id)
    if statement is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Statement not found.",
        )
    delete_statement(db, statement, settings)
    return DeleteStatementResponse(
        statement_id=statement_id,
        deleted=True,
        message="Statement and associated transactions deleted.",
    )
