"""Category-wise expense and income SQL aggregation."""

from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import extract, func, select
from sqlalchemy.orm import Session

from app.models.statement import Transaction
from app.services.analytics.common import (
    ZERO,
    non_transfer_condition,
    quantize_money,
)
from app.services.categorization.category_registry import (
    EXCLUDED_FROM_EXPENSE_CATEGORIES,
    OTHER_CATEGORY,
    get_category_meta,
)

HUNDRED = Decimal("100")
TWO_PLACES = Decimal("0.01")


def compute_expense_categories(
    db: Session,
    *,
    filters: list,
) -> tuple[list[dict[str, object]], Decimal]:
    """Aggregate debit expenses by category, excluding income and transfer categories."""
    cat_expr = func.coalesce(Transaction.category, OTHER_CATEGORY)

    rows = db.execute(
        select(
            cat_expr.label("category"),
            func.coalesce(func.sum(Transaction.debit), ZERO).label("total_debit"),
            func.count(Transaction.id).label("tx_count"),
        )
        .where(
            *filters,
            Transaction.transaction_type == "debit",
            cat_expr.notin_(list(EXCLUDED_FROM_EXPENSE_CATEGORIES)),
        )
        .group_by(cat_expr)
        .order_by(func.sum(Transaction.debit).desc())
    ).all()

    total_expenses = sum((quantize_money(row.total_debit) for row in rows), ZERO)
    items: list[dict[str, object]] = []
    for row in rows:
        amount = quantize_money(row.total_debit)
        meta = get_category_meta(str(row.category))
        percentage = (
            ((amount * HUNDRED) / total_expenses).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
            if total_expenses > ZERO
            else ZERO
        )
        items.append(
            {
                "category": meta.name,
                "color": meta.color,
                "total_amount": amount,
                "transaction_count": int(row.tx_count),
                "percentage": percentage,
            }
        )

    return items, total_expenses


def compute_income_analysis(
    db: Session,
    *,
    filters: list,
) -> dict[str, object]:
    """Aggregate credit income by category and by month, excluding transfers."""
    not_transfer = non_transfer_condition()
    cat_expr = func.coalesce(Transaction.category, OTHER_CATEGORY)

    cat_rows = db.execute(
        select(
            cat_expr.label("category"),
            func.coalesce(func.sum(Transaction.credit), ZERO).label("total_credit"),
            func.count(Transaction.id).label("tx_count"),
        )
        .where(*filters, Transaction.transaction_type == "credit", not_transfer)
        .group_by(cat_expr)
        .order_by(func.sum(Transaction.credit).desc())
    ).all()

    total_income = sum((quantize_money(r.total_credit) for r in cat_rows), ZERO)
    income_tx_count = sum(int(r.tx_count) for r in cat_rows)
    categories: list[dict[str, object]] = []
    for row in cat_rows:
        amount = quantize_money(row.total_credit)
        meta = get_category_meta(str(row.category))
        percentage = (
            ((amount * HUNDRED) / total_income).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
            if total_income > ZERO
            else ZERO
        )
        categories.append(
            {
                "category": meta.name,
                "color": meta.color,
                "total_amount": amount,
                "transaction_count": int(row.tx_count),
                "percentage": percentage,
            }
        )

    year_col = extract("year", Transaction.transaction_date).label("yr")
    month_col = extract("month", Transaction.transaction_date).label("mo")
    month_rows = db.execute(
        select(
            year_col,
            month_col,
            func.coalesce(func.sum(Transaction.credit), ZERO).label("total_credit"),
            func.count(Transaction.id).label("tx_count"),
        )
        .where(*filters, Transaction.transaction_type == "credit", not_transfer)
        .group_by(year_col, month_col)
        .order_by(year_col.asc(), month_col.asc())
    ).all()

    monthly_income = [
        {
            "month": f"{int(r.yr):04d}-{int(r.mo):02d}",
            "income": quantize_money(r.total_credit),
            "transaction_count": int(r.tx_count),
        }
        for r in month_rows
    ]

    return {
        "total_income": total_income,
        "income_transaction_count": income_tx_count,
        "categories": categories,
        "monthly": monthly_income,
    }


def compute_monthly_category_expenses(
    db: Session,
    *,
    filters: list,
) -> dict[str, dict[str, Decimal]]:
    """Return { 'YYYY-MM': { category: Decimal } } for deterministic MoM insights."""
    cat_expr = func.coalesce(Transaction.category, OTHER_CATEGORY)
    year_col = extract("year", Transaction.transaction_date).label("yr")
    month_col = extract("month", Transaction.transaction_date).label("mo")

    rows = db.execute(
        select(
            year_col,
            month_col,
            cat_expr.label("category"),
            func.coalesce(func.sum(Transaction.debit), ZERO).label("total_debit"),
        )
        .where(
            *filters,
            Transaction.transaction_type == "debit",
            cat_expr.notin_(list(EXCLUDED_FROM_EXPENSE_CATEGORIES)),
        )
        .group_by(year_col, month_col, cat_expr)
        .order_by(year_col.asc(), month_col.asc())
    ).all()

    by_month: dict[str, dict[str, Decimal]] = {}
    for yr, mo, cat_name, debit_sum in rows:
        month_key = f"{int(yr):04d}-{int(mo):02d}"
        by_month.setdefault(month_key, {})[str(cat_name)] = quantize_money(debit_sum)
    return by_month
