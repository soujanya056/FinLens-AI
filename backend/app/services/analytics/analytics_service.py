"""Orchestration layer for analytics endpoints and deterministic spending insights."""

from datetime import date
from decimal import Decimal
import uuid

from sqlalchemy.orm import Session

from app.models.statement import Transaction
from app.services.analytics.category_analysis import (
    compute_categories_by_currency,
    compute_expense_categories,
    compute_income_analysis,
    compute_monthly_category_expenses,
)
from app.services.analytics.common import (
    ZERO,
    build_base_filters,
    quantize_for_currency,
    resolve_analytics_currency,
    validate_analytics_currency_filter,
)
from app.services.analytics.summary import (
    compute_currency_summaries,
    compute_financial_overview,
)
from app.services.analytics.trends import (
    TrendGranularity,
    compute_monthly_trends,
    compute_trends_by_currency,
)
from app.services.currency.registry import UNKNOWN_CURRENCY, format_decimal_for_currency


def _scoped_filters(
    db: Session,
    *,
    start_date: date | None,
    end_date: date | None,
    statement_id: uuid.UUID | None,
    currency: str | None,
    default_currency: str,
) -> tuple[list, str, list[str]]:
    base_filters = build_base_filters(
        start_date=start_date,
        end_date=end_date,
        statement_id=statement_id,
    )
    resolved_currency, available_currencies = resolve_analytics_currency(
        db,
        base_filters=base_filters,
        requested_currency=currency,
        default_currency=default_currency,
    )
    scoped = [*base_filters, Transaction.currency == resolved_currency]
    return scoped, resolved_currency, available_currencies


def _grouped_filters(
    *,
    start_date: date | None,
    end_date: date | None,
    statement_id: uuid.UUID | None,
    currency: str | None,
) -> list:
    filters = build_base_filters(
        start_date=start_date,
        end_date=end_date,
        statement_id=statement_id,
    )
    validated_currency = validate_analytics_currency_filter(currency)
    if validated_currency is not None:
        filters.append(Transaction.currency == validated_currency)
    return filters


def get_currency_summaries(
    db: Session,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    statement_id: uuid.UUID | None = None,
    currency: str | None = None,
) -> dict[str, object]:
    """Return separate per-currency financial summaries without mixing currencies."""
    filters = _grouped_filters(
        start_date=start_date,
        end_date=end_date,
        statement_id=statement_id,
        currency=currency,
    )
    summaries = compute_currency_summaries(db, filters=filters)
    return {
        "transfers_excluded": True,
        "currency_summaries": summaries,
    }


def get_monthly_by_currency(
    db: Session,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    statement_id: uuid.UUID | None = None,
    currency: str | None = None,
) -> dict[str, object]:
    """Return monthly aggregates grouped separately by currency."""
    filters = _grouped_filters(
        start_date=start_date,
        end_date=end_date,
        statement_id=statement_id,
        currency=currency,
    )
    series = compute_trends_by_currency(db, filters=filters, granularity="monthly")
    return {
        "transfers_excluded": True,
        "series": [
            {
                "currency": s["currency"],
                "symbol": s["symbol"],
                "name": s["name"],
                "decimal_places": s["decimal_places"],
                "is_known": s["is_known"],
                "months": [
                    {
                        "month": pt["period"],
                        "total_debit": pt["total_debit"],
                        "total_credit": pt["total_credit"],
                        "net_amount": pt["net_amount"],
                        "transaction_count": pt["transaction_count"],
                        "all_transactions_count": pt["all_transactions_count"],
                        "excluded_transfer_count": pt["excluded_transfer_count"],
                        "excluded_transfer_amount": pt["excluded_transfer_amount"],
                    }
                    for pt in s["points"]
                ],
            }
            for s in series
        ],
    }


def get_categories_by_currency(
    db: Session,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    statement_id: uuid.UUID | None = None,
    currency: str | None = None,
) -> dict[str, object]:
    """Return category-wise debit/credit aggregates grouped separately by currency."""
    filters = _grouped_filters(
        start_date=start_date,
        end_date=end_date,
        statement_id=statement_id,
        currency=currency,
    )
    groups = compute_categories_by_currency(db, filters=filters)
    return {
        "transfers_excluded": True,
        "income_categories_excluded_from_expenses": True,
        "currency_groups": groups,
    }


def get_currency_trends(
    db: Session,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    statement_id: uuid.UUID | None = None,
    currency: str | None = None,
    granularity: TrendGranularity = "monthly",
) -> dict[str, object]:
    """Return chart-ready daily or monthly series grouped separately by currency."""
    filters = _grouped_filters(
        start_date=start_date,
        end_date=end_date,
        statement_id=statement_id,
        currency=currency,
    )
    series = compute_trends_by_currency(db, filters=filters, granularity=granularity)
    return {
        "granularity": granularity,
        "transfers_excluded": True,
        "series": series,
    }


def get_analytics_overview(
    db: Session,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    statement_id: uuid.UUID | None = None,
    currency: str | None = None,
    default_currency: str = UNKNOWN_CURRENCY,
) -> dict[str, object]:
    scoped, resolved_currency, available = _scoped_filters(
        db,
        start_date=start_date,
        end_date=end_date,
        statement_id=statement_id,
        currency=currency,
        default_currency=default_currency,
    )
    summary = compute_financial_overview(db, filters=scoped)
    return {
        "currency": resolved_currency,
        "available_currencies": available,
        "transfers_excluded": True,
        **summary,
    }


def get_monthly_analytics(
    db: Session,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    statement_id: uuid.UUID | None = None,
    currency: str | None = None,
    default_currency: str = UNKNOWN_CURRENCY,
) -> dict[str, object]:
    scoped, resolved_currency, _ = _scoped_filters(
        db,
        start_date=start_date,
        end_date=end_date,
        statement_id=statement_id,
        currency=currency,
        default_currency=default_currency,
    )
    months = compute_monthly_trends(db, filters=scoped)
    return {
        "currency": resolved_currency,
        "transfers_excluded": True,
        "months": months,
    }


def get_category_analytics(
    db: Session,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    statement_id: uuid.UUID | None = None,
    currency: str | None = None,
    default_currency: str = UNKNOWN_CURRENCY,
) -> dict[str, object]:
    scoped, resolved_currency, _ = _scoped_filters(
        db,
        start_date=start_date,
        end_date=end_date,
        statement_id=statement_id,
        currency=currency,
        default_currency=default_currency,
    )
    categories, total_expenses = compute_expense_categories(db, filters=scoped)
    return {
        "currency": resolved_currency,
        "total_expenses": total_expenses,
        "transfers_excluded": True,
        "income_categories_excluded": True,
        "categories": categories,
    }


def get_income_analytics(
    db: Session,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    statement_id: uuid.UUID | None = None,
    currency: str | None = None,
    default_currency: str = UNKNOWN_CURRENCY,
) -> dict[str, object]:
    scoped, resolved_currency, _ = _scoped_filters(
        db,
        start_date=start_date,
        end_date=end_date,
        statement_id=statement_id,
        currency=currency,
        default_currency=default_currency,
    )
    income = compute_income_analysis(db, filters=scoped)
    return {
        "currency": resolved_currency,
        "transfers_excluded": True,
        **income,
    }


def get_spending_insights(
    db: Session,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    statement_id: uuid.UUID | None = None,
    currency: str | None = None,
    default_currency: str = UNKNOWN_CURRENCY,
) -> dict[str, object]:
    """Generate strictly deterministic insights grounded in SQL aggregates."""
    scoped, resolved_currency, _ = _scoped_filters(
        db,
        start_date=start_date,
        end_date=end_date,
        statement_id=statement_id,
        currency=currency,
        default_currency=default_currency,
    )
    categories, total_expenses = compute_expense_categories(db, filters=scoped)
    months = compute_monthly_trends(db, filters=scoped)
    monthly_cats = compute_monthly_category_expenses(db, filters=scoped)

    insights: list[dict[str, object]] = []
    highest_spending_category: str | None = None
    highest_spending_category_amount: Decimal | None = None
    highest_expense_month: str | None = None
    highest_expense_month_amount: Decimal | None = None
    average_monthly_expenses: Decimal | None = None
    top_category_increase: dict[str, object] | None = None

    if categories and total_expenses > ZERO:
        top = categories[0]
        highest_spending_category = str(top["category"])
        highest_spending_category_amount = Decimal(str(top["total_amount"]))
        top_amt_str = format_decimal_for_currency(highest_spending_category_amount, resolved_currency)
        insights.append(
            {
                "code": "highest_spending_category",
                "title": "Highest spending category",
                "description": (
                    f"{highest_spending_category} accounts for {top['percentage']:.2f}% "
                    f"({resolved_currency} {top_amt_str}) of categorized expenses."
                ),
            }
        )

    expense_months = [m for m in months if Decimal(str(m["expenses"])) > ZERO]
    if expense_months:
        peak = max(expense_months, key=lambda m: Decimal(str(m["expenses"])))
        highest_expense_month = str(peak["month"])
        highest_expense_month_amount = Decimal(str(peak["expenses"]))
        avg_raw = sum((Decimal(str(m["expenses"])) for m in expense_months), ZERO) / Decimal(
            len(expense_months)
        )
        average_monthly_expenses = quantize_for_currency(avg_raw, resolved_currency)
        peak_amt_str = format_decimal_for_currency(highest_expense_month_amount, resolved_currency)
        avg_amt_str = format_decimal_for_currency(average_monthly_expenses, resolved_currency)

        insights.append(
            {
                "code": "highest_expense_month",
                "title": "Month with highest expenses",
                "description": (
                    f"{highest_expense_month} had the highest recorded expenses at "
                    f"{resolved_currency} {peak_amt_str}."
                ),
            }
        )
        insights.append(
            {
                "code": "average_monthly_expenses",
                "title": "Average monthly expenses",
                "description": (
                    f"Across {len(expense_months)} active month(s), average monthly expenses are "
                    f"{resolved_currency} {avg_amt_str}."
                ),
            }
        )

    # Month-over-month comparison only when >= 2 months of expense history exist
    sorted_month_keys = sorted(monthly_cats.keys())
    if len(sorted_month_keys) >= 2:
        prev_key = sorted_month_keys[-2]
        curr_key = sorted_month_keys[-1]
        prev_map = monthly_cats[prev_key]
        curr_map = monthly_cats[curr_key]

        best_cat: str | None = None
        best_diff = ZERO
        best_prev = ZERO
        best_curr = ZERO

        for cat_name, curr_val in curr_map.items():
            prev_val = prev_map.get(cat_name, ZERO)
            diff = curr_val - prev_val
            if diff > best_diff:
                best_cat = cat_name
                best_diff = diff
                best_prev = prev_val
                best_curr = curr_val

        if best_cat is not None and best_diff > ZERO:
            top_category_increase = {
                "category": best_cat,
                "previous_month": prev_key,
                "current_month": curr_key,
                "previous_amount": best_prev,
                "current_amount": best_curr,
                "increase_amount": best_diff,
            }
            diff_str = format_decimal_for_currency(best_diff, resolved_currency)
            prev_str = format_decimal_for_currency(best_prev, resolved_currency)
            curr_str = format_decimal_for_currency(best_curr, resolved_currency)
            insights.append(
                {
                    "code": "category_spending_increase",
                    "title": "Largest monthly category increase",
                    "description": (
                        f"{best_cat} rose by {resolved_currency} {diff_str} "
                        f"from {prev_key} ({resolved_currency} {prev_str}) "
                        f"to {curr_key} ({resolved_currency} {curr_str})."
                    ),
                }
            )

    return {
        "currency": resolved_currency,
        "has_sufficient_history": len(sorted_month_keys) >= 2,
        "highest_spending_category": highest_spending_category,
        "highest_spending_category_amount": highest_spending_category_amount,
        "highest_expense_month": highest_expense_month,
        "highest_expense_month_amount": highest_expense_month_amount,
        "average_monthly_expenses": average_monthly_expenses,
        "top_category_increase": top_category_increase,
        "insights": insights,
    }
