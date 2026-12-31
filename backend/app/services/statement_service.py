"""Statement upload, extraction orchestration, and PostgreSQL persistence service."""

from decimal import Decimal, InvalidOperation
import logging
import math
import uuid

from sqlalchemy import case, func, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.statement import Statement, Transaction
from app.schemas.statement import (
    StatementSummaryResponse,
    StatementUploadItem,
    ValidationWarningSchema,
)
from app.services.categorization.categorizer import get_default_categorizer
from app.services.currency.detector import CurrencyStatus
from app.services.currency.registry import UNKNOWN_CURRENCY, is_supported_currency
from app.services.extraction.base_parser import ExtractionError, ValidationWarning
from app.services.extraction.normalizer import normalize_transactions
from app.services.extraction.ocr_service import OCRConfig
from app.services.extraction.parser_factory import get_parser
from app.services.extraction.validator import flag_duplicate_transactions
from app.services.file_storage import (
    ValidatedUpload,
    delete_stored_file,
    write_upload_safely,
)

logger = logging.getLogger(__name__)
ZERO = Decimal("0.00")
_VALID_CURRENCY_STATUSES: set[str] = {
    "detected",
    "uncertain",
    "unknown",
    "confirmed",
    "unverified",
}


class CurrencyValidationError(ValueError):
    """Raised when an invalid or unsupported currency code is supplied."""


def _parse_confidence(raw_value: object) -> Decimal | None:
    if raw_value is None:
        return None
    try:
        conf = Decimal(str(raw_value)).quantize(Decimal("0.001"))
    except (InvalidOperation, ValueError, TypeError):
        return None
    if Decimal("0.000") <= conf <= Decimal("1.000"):
        return conf
    return None


def _build_currency_metadata(
    detection: dict[str, object] | None,
    applied_currency: str,
) -> tuple[str, CurrencyStatus, str, Decimal | None, bool]:
    """Derive persisted statement currency metadata from Phase 4B detection output."""
    detection = detection or {}
    raw_status = str(detection.get("status") or "unknown")
    status: CurrencyStatus = (
        raw_status if raw_status in _VALID_CURRENCY_STATUSES else "unknown"  # type: ignore[assignment]
    )
    source = str(detection.get("source") or "none")[:32]
    confidence = _parse_confidence(detection.get("confidence"))

    if applied_currency != UNKNOWN_CURRENCY and status == "detected":
        return applied_currency, "detected", source, confidence, False
    if status == "uncertain":
        return UNKNOWN_CURRENCY, "uncertain", source, confidence, False
    return UNKNOWN_CURRENCY, "unknown", source, confidence, False


def resolve_statement_currency(
    detection: dict[str, object] | None,
) -> tuple[str, ValidationWarning | None]:
    """Apply only a detected currency. A proposal is reported for confirmation, not applied."""
    detection = detection or {}
    code = str(detection.get("code") or UNKNOWN_CURRENCY)
    if detection.get("status") == "detected":
        return code, None
    if code != UNKNOWN_CURRENCY:
        return UNKNOWN_CURRENCY, ValidationWarning(
            code="currency_needs_confirmation",
            message=(
                f"Currency looks like {code} but is not confirmed; please confirm. "
                "Stored as unknown (XXX)."
            ),
        )
    return UNKNOWN_CURRENCY, ValidationWarning(
        code="unknown_currency",
        message="The statement currency could not be determined; stored as unknown (XXX).",
    )


def _to_warning_schemas(warnings: list[ValidationWarning]) -> list[ValidationWarningSchema]:
    return [
        ValidationWarningSchema(
            row_number=w.row_number,
            code=w.code,
            message=w.message,
        )
        for w in warnings
    ]


def process_validated_statement(
    db: Session,
    validated: ValidatedUpload,
    settings: Settings,
) -> StatementUploadItem:
    """Run the full statement ingestion pipeline with safe transaction boundaries."""
    statement = Statement(
        original_filename=validated.original_filename,
        stored_filename=validated.stored_filename,
        file_type=validated.file_type,
        mime_type=validated.mime_type,
        file_size=validated.file_size,
        content_hash=validated.content_hash,
        status="uploaded",
        total_transactions=0,
        warnings_count=0,
        validation_warnings=[],
    )
    db.add(statement)
    db.flush()

    file_path = None
    try:
        file_path = write_upload_safely(validated, settings)
        statement.status = "processing"
        db.commit()
    except (OSError, SQLAlchemyError) as exc:
        db.rollback()
        if file_path is not None:
            delete_stored_file(validated.stored_filename, settings)
        logger.error("Failed to store uploaded statement: %s", type(exc).__name__)
        return StatementUploadItem(
            statement_id=None,
            filename=validated.original_filename,
            status="failed",
            total_transactions=0,
            warnings_count=0,
            message="Failed to store uploaded statement.",
            extraction_error="Storage error occurred while saving the uploaded file.",
        )

    statement_id = statement.id
    all_warnings: list[ValidationWarning] = []

    try:
        parser_kwargs: dict[str, object] = {}
        if validated.file_type == "pdf":
            parser_kwargs["ocr_config"] = OCRConfig(
                enabled=settings.ocr_enabled,
                engine=settings.ocr_engine,
                dpi=settings.ocr_dpi,
                language=settings.ocr_language,
                min_text_chars=settings.ocr_min_text_chars,
                low_confidence_threshold=settings.ocr_low_confidence_threshold,
                tesseract_cmd=settings.tesseract_cmd,
            )
        parser = get_parser(validated.file_type, **parser_kwargs)
        parsed = parser.parse(file_path)
        all_warnings.extend(parsed.warnings)

        detection = parsed.metadata.get("currency_detection")
        statement_currency, currency_warning = resolve_statement_currency(detection)
        (
            persisted_currency,
            currency_status,
            currency_source,
            currency_confidence,
            is_currency_confirmed,
        ) = _build_currency_metadata(detection, statement_currency)
        normalized, norm_warnings = normalize_transactions(
            parsed.rows,
            default_currency=statement_currency,
        )
        all_warnings.extend(norm_warnings)
        if currency_warning and any(tx.currency == UNKNOWN_CURRENCY for tx in normalized):
            all_warnings.append(currency_warning)

        # Deterministic duplicate detection against existing persisted transactions
        # without silently deleting legitimate repeated entries.
        fingerprints = {tx.fingerprint for tx in normalized}
        existing_fps: set[str] = set()
        if fingerprints:
            stmt_fp = select(Transaction.fingerprint).where(
                Transaction.fingerprint.in_(fingerprints)
            )
            existing_fps = set(db.scalars(stmt_fp).all())

        dup_warnings = flag_duplicate_transactions(
            normalized,
            existing_fingerprints=existing_fps,
        )
        all_warnings.extend(dup_warnings)

        categorizer = get_default_categorizer()
        tx_models = []
        for tx in normalized:
            cat_result = categorizer.categorize(
                description=tx.description,
                transaction_type=tx.transaction_type,
                reference_number=tx.reference_number,
            )
            tx_models.append(
                Transaction(
                    statement_id=statement_id,
                    row_index=tx.row_index,
                    transaction_date=tx.transaction_date,
                    description=tx.description,
                    reference_number=tx.reference_number,
                    debit=tx.debit,
                    credit=tx.credit,
                    amount=tx.amount,
                    transaction_type=tx.transaction_type,
                    balance=tx.balance,
                    currency=tx.currency,
                    category=cat_result.category,
                    categorization_method=cat_result.method,
                    categorization_confidence=cat_result.confidence,
                    is_category_confirmed=False,
                    fingerprint=tx.fingerprint,
                    is_duplicate=tx.is_duplicate,
                )
            )
        if tx_models:
            db.add_all(tx_models)

        extraction_mode = parsed.metadata.get("extraction_mode")
        opening_balance = parsed.metadata.get("opening_balance")
        closing_balance = parsed.metadata.get("closing_balance")
        if closing_balance is None and normalized and normalized[-1].balance is not None:
            closing_balance = normalized[-1].balance

        warning_dicts = [w.to_dict() for w in all_warnings]
        statement.total_transactions = len(tx_models)
        statement.warnings_count = len(all_warnings)
        statement.validation_warnings = warning_dicts
        statement.extraction_mode = str(extraction_mode) if extraction_mode else None
        statement.opening_balance = (
            opening_balance if isinstance(opening_balance, Decimal) else None
        )
        statement.closing_balance = (
            closing_balance if isinstance(closing_balance, Decimal) else None
        )
        statement.currency = persisted_currency
        statement.currency_status = currency_status
        statement.currency_source = currency_source
        statement.currency_confidence = currency_confidence
        statement.is_currency_confirmed = is_currency_confirmed
        statement.extraction_error = None
        statement.status = "completed_with_warnings" if all_warnings else "completed"
        db.commit()

        message = (
            "Statement processed successfully"
            if not all_warnings
            else f"Statement processed with {len(all_warnings)} warning(s)"
        )
        return StatementUploadItem(
            statement_id=statement_id,
            filename=validated.original_filename,
            status=statement.status,  # type: ignore[arg-type]
            extraction_mode=statement.extraction_mode,
            opening_balance=statement.opening_balance,
            closing_balance=statement.closing_balance,
            currency=statement.currency,
            currency_status=statement.currency_status,  # type: ignore[arg-type]
            currency_source=statement.currency_source,
            currency_confidence=statement.currency_confidence,
            is_currency_confirmed=statement.is_currency_confirmed,
            total_transactions=len(tx_models),
            warnings_count=len(all_warnings),
            warnings=_to_warning_schemas(all_warnings),
            message=message,
        )

    except ExtractionError as exc:
        db.rollback()
        error_message = str(exc)
        failed_stmt = db.get(Statement, statement_id)
        if failed_stmt is not None:
            failed_stmt.status = "failed"
            failed_stmt.total_transactions = 0
            failed_stmt.warnings_count = len(all_warnings)
            failed_stmt.validation_warnings = [w.to_dict() for w in all_warnings]
            failed_stmt.extraction_error = error_message
            db.commit()
        logger.info("Statement extraction failed (%s): %s", validated.file_type, type(exc).__name__)
        return StatementUploadItem(
            statement_id=statement_id,
            filename=validated.original_filename,
            status="failed",
            total_transactions=0,
            warnings_count=len(all_warnings),
            warnings=_to_warning_schemas(all_warnings),
            message="Statement extraction failed.",
            extraction_error=error_message,
        )

    except Exception as exc:
        db.rollback()
        safe_error = "Unexpected error occurred while extracting statement transactions."
        failed_stmt = db.get(Statement, statement_id)
        if failed_stmt is not None:
            failed_stmt.status = "failed"
            failed_stmt.total_transactions = 0
            failed_stmt.extraction_error = safe_error
            db.commit()
        logger.error("Unexpected statement extraction error: %s", type(exc).__name__)
        return StatementUploadItem(
            statement_id=statement_id,
            filename=validated.original_filename,
            status="failed",
            total_transactions=0,
            warnings_count=0,
            message="Statement extraction failed.",
            extraction_error=safe_error,
        )


def list_statements(
    db: Session,
    *,
    page: int,
    page_size: int,
) -> tuple[list[Statement], int, int]:
    """Return paginated statements ordered by newest first."""
    total = db.scalar(select(func.count(Statement.id))) or 0
    total_pages = max(1, math.ceil(total / page_size)) if total else 0
    offset = (page - 1) * page_size
    items = list(
        db.scalars(
            select(Statement)
            .order_by(Statement.created_at.desc())
            .offset(offset)
            .limit(page_size)
        ).all()
    )
    return items, total, total_pages


def get_statement_by_id(db: Session, statement_id: uuid.UUID) -> Statement | None:
    """Fetch a single Statement by UUID."""
    return db.get(Statement, statement_id)


def list_statement_transactions(
    db: Session,
    *,
    statement_id: uuid.UUID,
    page: int,
    page_size: int,
    transaction_type: str | None = None,
) -> tuple[list[Transaction], int, int]:
    """Return paginated transactions for a statement with optional debit/credit filter."""
    filters = [Transaction.statement_id == statement_id]
    if transaction_type in {"debit", "credit"}:
        filters.append(Transaction.transaction_type == transaction_type)

    total = db.scalar(select(func.count(Transaction.id)).where(*filters)) or 0
    total_pages = max(1, math.ceil(total / page_size)) if total else 0
    offset = (page - 1) * page_size
    items = list(
        db.scalars(
            select(Transaction)
            .where(*filters)
            .order_by(Transaction.row_index.asc())
            .offset(offset)
            .limit(page_size)
        ).all()
    )
    return items, total, total_pages


def get_statement_summary(
    db: Session,
    statement: Statement,
) -> StatementSummaryResponse:
    """Compute extraction-level debit/credit totals deterministically in SQL (no floats/LLM)."""
    agg_stmt = select(
        func.count(Transaction.id),
        func.coalesce(
            func.sum(case((Transaction.transaction_type == "debit", 1), else_=0)),
            0,
        ),
        func.coalesce(
            func.sum(case((Transaction.transaction_type == "credit", 1), else_=0)),
            0,
        ),
        func.coalesce(
            func.sum(case((Transaction.is_duplicate.is_(True), 1), else_=0)),
            0,
        ),
        func.coalesce(func.sum(Transaction.debit), ZERO),
        func.coalesce(func.sum(Transaction.credit), ZERO),
    ).where(Transaction.statement_id == statement.id)

    row = db.execute(agg_stmt).one()
    total_tx, debit_count, credit_count, duplicate_count, total_debit, total_credit = row
    total_debit_dec = Decimal(str(total_debit))
    total_credit_dec = Decimal(str(total_credit))

    return StatementSummaryResponse(
        statement_id=statement.id,
        status=statement.status,  # type: ignore[arg-type]
        total_transactions=int(total_tx),
        debit_count=int(debit_count),
        credit_count=int(credit_count),
        duplicate_count=int(duplicate_count),
        total_debit=total_debit_dec,
        total_credit=total_credit_dec,
        net_amount=total_credit_dec - total_debit_dec,
        currency=statement.currency,
        currency_status=statement.currency_status,  # type: ignore[arg-type]
        currency_source=statement.currency_source,
        currency_confidence=statement.currency_confidence,
        is_currency_confirmed=statement.is_currency_confirmed,
        warnings_count=statement.warnings_count,
    )


def confirm_statement_currency(
    db: Session,
    statement: Statement,
    currency_code: str,
) -> Statement:
    """Atomically confirm or correct a statement's currency and cascade to all child rows."""
    normalized = currency_code.strip().upper()
    if not is_supported_currency(normalized):
        raise CurrencyValidationError(f"Unsupported currency code '{currency_code}'.")

    try:
        statement.currency = normalized
        statement.currency_status = "confirmed"
        statement.currency_source = "manual"
        statement.currency_confidence = Decimal("1.000")
        statement.is_currency_confirmed = True
        db.execute(
            update(Transaction)
            .where(Transaction.statement_id == statement.id)
            .values(currency=normalized)
        )
        db.commit()
        db.refresh(statement)
    except SQLAlchemyError:
        db.rollback()
        logger.error("Failed to update statement currency atomically.")
        raise

    return statement


def delete_statement(
    db: Session,
    statement: Statement,
    settings: Settings,
) -> None:
    """Delete a statement, its cascaded transactions, and its stored file."""
    stored_filename = statement.stored_filename
    db.delete(statement)
    db.commit()
    delete_stored_file(stored_filename, settings)
