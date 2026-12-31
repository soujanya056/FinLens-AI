"""Service layer for batch/manual categorization and filtered transaction listing."""

from datetime import date
from decimal import Decimal
import math
import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.statement import Transaction
from app.schemas.categorization import (
    CategorizeTransactionsResponse,
    CategorySummaryItem,
    CategorySummaryResponse,
)
from app.services.analytics.common import (
    CurrencyFilterValidationError,
    validate_analytics_currency_filter,
)
from app.services.categorization.categorizer import get_default_categorizer
from app.services.categorization.category_registry import (
    OTHER_CATEGORY,
    get_category_meta,
    resolve_category_name,
)
from app.services.currency.registry import UNKNOWN_CURRENCY

ZERO = Decimal("0.00")


class CategoryValidationError(ValueError):
    """Raised when a user supplies an unrecognized category or invalid filter."""


def categorize_transactions_batch(
    db: Session,
    *,
    statement_id: uuid.UUID | None = None,
    only_uncategorized: bool = False,
) -> CategorizeTransactionsResponse:
    """Apply deterministic rule-based categorization while preserving manual overrides."""
    categorizer = get_default_categorizer()
    stmt = select(Transaction)
    if statement_id is not None:
        stmt = stmt.where(Transaction.statement_id == statement_id)

    transactions = list(db.scalars(stmt).all())
    processed = len(transactions)
    updated = 0
    skipped_manual = 0
    unchanged = 0

    for tx in transactions:
        # Never overwrite manual or confirmed categories during automatic recategorization.
        if tx.is_category_confirmed or tx.categorization_method == "manual":
            skipped_manual += 1
            continue

        if only_uncategorized and tx.categorization_method != "uncategorized":
            unchanged += 1
            continue

        result = categorizer.categorize(
            description=tx.description,
            transaction_type=tx.transaction_type,
            reference_number=tx.reference_number,
        )
        if (
            tx.category == result.category
            and tx.categorization_method == result.method
            and tx.categorization_confidence == result.confidence
        ):
            unchanged += 1
            continue

        tx.category = result.category
        tx.categorization_method = result.method
        tx.categorization_confidence = result.confidence
        updated += 1

    db.commit()
    return CategorizeTransactionsResponse(
        statement_id=statement_id,
        processed=processed,
        updated=updated,
        skipped_manual=skipped_manual,
        unchanged=unchanged,
    )


def update_transaction_category_manual(
    db: Session,
    transaction: Transaction,
    *,
    category: str,
    confirmed: bool = True,
) -> Transaction:
    """Manually override a transaction's category and lock it against auto-overwrite."""
    canonical = resolve_category_name(category)
    if canonical is None:
        raise CategoryValidationError(f"Unsupported category '{category}'.")

    transaction.category = canonical
    transaction.categorization_method = "manual"
    transaction.categorization_confidence = Decimal("1.000")
    transaction.is_category_confirmed = confirmed
    db.commit()
    db.refresh(transaction)
    return transaction


def reset_transaction_category(
    db: Session,
    transaction: Transaction,
) -> Transaction:
    """Reset a transaction back to automatic rule-based categorization."""
    categorizer = get_default_categorizer()
    result = categorizer.categorize(
        description=transaction.description,
        transaction_type=transaction.transaction_type,
        reference_number=transaction.reference_number,
    )
    transaction.category = result.category
    transaction.categorization_method = result.method
    transaction.categorization_confidence = result.confidence
    transaction.is_category_confirmed = False
    db.commit()
    db.refresh(transaction)
    return transaction


def list_transactions_filtered(
    db: Session,
    *,
    statement_id: uuid.UUID | None = None,
    search: str | None = None,
    category: str | None = None,
    transaction_type: str | None = None,
    currency: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    sort_by: str = "date",
    sort_order: str = "desc",
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[Transaction], int, int]:
    """Query paginated transactions with search, category, type, currency, date range, and sorting."""
    filters = []
    if statement_id is not None:
        filters.append(Transaction.statement_id == statement_id)
    if transaction_type in {"debit", "credit"}:
        filters.append(Transaction.transaction_type == transaction_type)
    validated_currency = validate_analytics_currency_filter(currency)
    if validated_currency is not None:
        filters.append(Transaction.currency == validated_currency)
    if start_date is not None:
        filters.append(Transaction.transaction_date >= start_date)
    if end_date is not None:
        filters.append(Transaction.transaction_date <= end_date)
    if category:
        cat_clean = category.strip()
        if cat_clean.lower() == "uncategorized":
            filters.append(Transaction.categorization_method == "uncategorized")
        else:
            canonical = resolve_category_name(cat_clean)
            if canonical is None:
                raise CategoryValidationError(f"Unsupported category '{category}'.")
            if canonical == OTHER_CATEGORY:
                filters.append(
                    or_(Transaction.category == OTHER_CATEGORY, Transaction.category.is_(None))
                )
            else:
                filters.append(Transaction.category == canonical)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                Transaction.description.ilike(pattern),
                Transaction.reference_number.ilike(pattern),
            )
        )

    total = db.scalar(select(func.count(Transaction.id)).where(*filters)) or 0
    total_pages = max(1, math.ceil(total / page_size)) if total else 0
    offset = (page - 1) * page_size

    sort_col = Transaction.amount if sort_by == "amount" else Transaction.transaction_date
    order_clause = sort_col.asc() if sort_order == "asc" else sort_col.desc()

    items = list(
        db.scalars(
            select(Transaction)
            .where(*filters)
            .order_by(order_clause, Transaction.row_index.asc())
            .offset(offset)
            .limit(page_size)
        ).all()
    )
    return items, total, total_pages


def get_categories_summary(
    db: Session,
    *,
    statement_id: uuid.UUID | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    transaction_type: str | None = None,
    currency: str | None = None,
    default_currency: str = UNKNOWN_CURRENCY,
) -> CategorySummaryResponse:
    """Return SQL-aggregated transaction counts and amounts grouped by category."""
    filters = []
    if statement_id is not None:
        filters.append(Transaction.statement_id == statement_id)
    if start_date is not None:
        filters.append(Transaction.transaction_date >= start_date)
    if end_date is not None:
        filters.append(Transaction.transaction_date <= end_date)
    if transaction_type in {"debit", "credit"}:
        filters.append(Transaction.transaction_type == transaction_type)

    validated_currency = validate_analytics_currency_filter(currency)
    if validated_currency is not None:
        resolved_currency = validated_currency
        filters.append(Transaction.currency == resolved_currency)
    else:
        present = list(
            db.scalars(select(Transaction.currency).where(*filters).distinct()).all()
        )
        if len(present) > 1:
            joined = ", ".join(sorted(present))
            raise CategoryValidationError(
                f"Multiple currencies found ({joined}). Specify the 'currency' parameter to avoid mixing totals."
            )
        # Never silently fall back to INR when no matching rows exist.
        resolved_currency = present[0] if present else UNKNOWN_CURRENCY

    cat_expr = func.coalesce(Transaction.category, OTHER_CATEGORY)
    rows = db.execute(
        select(
            cat_expr.label("category"),
            func.count(Transaction.id).label("tx_count"),
            func.coalesce(func.sum(Transaction.amount), ZERO).label("total_amount"),
        )
        .where(*filters)
        .group_by(cat_expr)
        .order_by(func.sum(Transaction.amount).desc())
    ).all()

    items: list[CategorySummaryItem] = []
    total_tx = 0
    total_amt = ZERO
    for cat_name, tx_count, amount_sum in rows:
        meta = get_category_meta(str(cat_name))
        amt = Decimal(str(amount_sum))
        cnt = int(tx_count)
        items.append(
            CategorySummaryItem(
                category=meta.name,
                kind=meta.kind,
                color=meta.color,
                transaction_count=cnt,
                total_amount=amt,
            )
        )
        total_tx += cnt
        total_amt += amt

    return CategorySummaryResponse(
        currency=resolved_currency,
        items=items,
        total_transactions=total_tx,
        total_amount=total_amt,
    )
