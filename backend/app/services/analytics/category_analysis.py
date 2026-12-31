"""Category-wise expense and income SQL aggregation."""

from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import case, extract, func, select
from sqlalchemy.orm import Session

from app.models.statement import Transaction
from app.services.analytics.common import (
    ZERO,
    build_currency_display_meta,
    non_transfer_condition,
    quantize_for_currency,
    quantize_money,
)
from app.services.categorization.category_registry import (
    EXCLUDED_FROM_EXPENSE_CATEGORIES,
    OTHER_CATEGORY,
    TRANSFER_CATEGORIES,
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


def compute_categories_by_currency(
    db: Session,
    *,
    filters: list,
) -> list[dict[str, object]]:
    """Aggregate debit and credit totals grouped by (currency, category).

    Percentages and transfer exclusions are computed strictly inside each currency
    group so amounts or denominators are never mixed across currencies.
    """
    cat_expr = func.coalesce(Transaction.category, OTHER_CATEGORY)

    rows = db.execute(
        select(
            Transaction.currency.label("currency"),
            cat_expr.label("category"),
            func.coalesce(
                func.sum(
                    case(
                        (Transaction.transaction_type == "debit", Transaction.debit),
                        else_=ZERO,
                    )
                ),
                ZERO,
            ).label("total_debit"),
            func.coalesce(
                func.sum(
                    case(
                        (Transaction.transaction_type == "credit", Transaction.credit),
                        else_=ZERO,
                    )
                ),
                ZERO,
            ).label("total_credit"),
            func.count(Transaction.id).label("tx_count"),
            func.coalesce(
                func.sum(case((Transaction.transaction_type == "debit", Transaction.amount), else_=ZERO)),
                ZERO,
            ).label("debit_abs_total"),
            func.coalesce(
                func.sum(case((Transaction.transaction_type == "credit", Transaction.amount), else_=ZERO)),
                ZERO,
            ).label("credit_abs_total"),
        )
        .where(*filters)
        .group_by(Transaction.currency, cat_expr)
        .order_by(Transaction.currency.asc(), cat_expr.asc())
    ).all()

    by_currency: dict[str, list] = {}
    for row in rows:
        by_currency.setdefault(str(row.currency), []).append(row)

    groups: list[dict[str, object]] = []
    for code, cat_rows in by_currency.items():
        zero_curr = quantize_for_currency(ZERO, code)
        total_expenses = zero_curr
        total_income = zero_curr
        excluded_transfer_count = 0
        excluded_transfer_amount = zero_curr
        included_count = 0
        all_count = 0

        raw_items: list[dict[str, object]] = []
        for row in cat_rows:
            meta = get_category_meta(str(row.category))
            debit_amt = quantize_for_currency(row.total_debit, code)
            credit_amt = quantize_for_currency(row.total_credit, code)
            cnt = int(row.tx_count)
            is_transfer = meta.name in TRANSFER_CATEGORIES
            is_excluded_expense = meta.name in EXCLUDED_FROM_EXPENSE_CATEGORIES

            all_count += cnt
            if is_transfer:
                excluded_transfer_count += cnt
                excluded_transfer_amount += quantize_for_currency(
                    Decimal(str(row.debit_abs_total)) + Decimal(str(row.credit_abs_total)),
                    code,
                )
            else:
                included_count += cnt
                total_income += credit_amt
                if not is_excluded_expense:
                    total_expenses += debit_amt

            raw_items.append(
                {
                    "category": meta.name,
                    "color": meta.color,
                    "kind": meta.kind,
                    "total_debit": debit_amt,
                    "total_credit": credit_amt,
                    "transaction_count": cnt,
                    "excluded_from_totals": is_transfer,
                    "_is_excluded_expense": is_excluded_expense,
                }
            )

        categories_out: list[dict[str, object]] = []
        for item in raw_items:
            is_excl_exp = bool(item.pop("_is_excluded_expense"))
            debit_amt = Decimal(str(item["total_debit"]))
            pct = (
                ((debit_amt * HUNDRED) / total_expenses).quantize(
                    TWO_PLACES, rounding=ROUND_HALF_UP
                )
                if (not is_excl_exp and total_expenses > ZERO and debit_amt > ZERO)
                else ZERO
            )
            categories_out.append({**item, "percentage": pct})

        categories_out.sort(
            key=lambda c: (
                -(Decimal(str(c["total_debit"])) + Decimal(str(c["total_credit"]))),
                str(c["category"]),
            )
        )

        groups.append(
            {
                **build_currency_display_meta(code),
                "total_expenses": total_expenses,
                "total_income": total_income,
                "transaction_count": included_count,
                "all_transactions_count": all_count,
                "excluded_transfer_count": excluded_transfer_count,
                "excluded_transfer_amount": excluded_transfer_amount,
                "categories": categories_out,
            }
        )

    return groups
