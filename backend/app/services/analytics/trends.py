"""Daily and monthly currency-aware SQL trend aggregations."""

from typing import Literal

from sqlalchemy import case, extract, func, select
from sqlalchemy.orm import Session

from app.models.statement import Transaction
from app.services.analytics.common import (
    ZERO,
    build_currency_display_meta,
    is_transfer_condition,
    non_transfer_condition,
    quantize_for_currency,
)

TrendGranularity = Literal["daily", "monthly"]


def compute_trends_by_currency(
    db: Session,
    *,
    filters: list,
    granularity: TrendGranularity = "monthly",
) -> list[dict[str, object]]:
    """Aggregate debit, credit, net, and transfer counts grouped by currency and period.

    Reused by both single-currency /monthly and grouped /monthly/by-currency & /trends
    endpoints so monthly aggregation SQL lives in a single place.
    """
    not_transfer = non_transfer_condition()
    is_transfer = is_transfer_condition()

    agg_cols = (
        func.coalesce(
            func.sum(
                case(
                    (
                        (Transaction.transaction_type == "debit") & not_transfer,
                        Transaction.debit,
                    ),
                    else_=ZERO,
                )
            ),
            ZERO,
        ).label("total_debit"),
        func.coalesce(
            func.sum(
                case(
                    (
                        (Transaction.transaction_type == "credit") & not_transfer,
                        Transaction.credit,
                    ),
                    else_=ZERO,
                )
            ),
            ZERO,
        ).label("total_credit"),
        func.coalesce(
            func.sum(case((not_transfer, 1), else_=0)),
            0,
        ).label("included_count"),
        func.count(Transaction.id).label("all_count"),
        func.coalesce(
            func.sum(case((is_transfer, 1), else_=0)),
            0,
        ).label("excluded_transfer_count"),
        func.coalesce(
            func.sum(case((is_transfer, Transaction.amount), else_=ZERO)),
            ZERO,
        ).label("excluded_transfer_amount"),
    )

    if granularity == "daily":
        rows = db.execute(
            select(
                Transaction.currency.label("currency"),
                Transaction.transaction_date.label("tx_date"),
                *agg_cols,
            )
            .where(*filters)
            .group_by(Transaction.currency, Transaction.transaction_date)
            .order_by(Transaction.currency.asc(), Transaction.transaction_date.asc())
        ).all()
        period_for = lambda r: r.tx_date.isoformat()  # noqa: E731
    else:
        year_col = extract("year", Transaction.transaction_date).label("yr")
        month_col = extract("month", Transaction.transaction_date).label("mo")
        rows = db.execute(
            select(
                Transaction.currency.label("currency"),
                year_col,
                month_col,
                *agg_cols,
            )
            .where(*filters)
            .group_by(Transaction.currency, year_col, month_col)
            .order_by(Transaction.currency.asc(), year_col.asc(), month_col.asc())
        ).all()
        period_for = lambda r: f"{int(r.yr):04d}-{int(r.mo):02d}"  # noqa: E731

    grouped: dict[str, list[dict[str, object]]] = {}
    for row in rows:
        code = str(row.currency)
        total_debit = quantize_for_currency(row.total_debit, code)
        total_credit = quantize_for_currency(row.total_credit, code)
        excluded_amount = quantize_for_currency(row.excluded_transfer_amount, code)
        grouped.setdefault(code, []).append(
            {
                "period": period_for(row),
                "total_debit": total_debit,
                "total_credit": total_credit,
                "net_amount": total_credit - total_debit,
                "transaction_count": int(row.included_count),
                "all_transactions_count": int(row.all_count),
                "excluded_transfer_count": int(row.excluded_transfer_count),
                "excluded_transfer_amount": excluded_amount,
            }
        )

    return [
        {
            **build_currency_display_meta(code),
            "points": points,
        }
        for code, points in grouped.items()
    ]


def compute_monthly_trends(
    db: Session,
    *,
    filters: list,
) -> list[dict[str, object]]:
    """Single-currency monthly trends reusing compute_trends_by_currency."""
    series = compute_trends_by_currency(db, filters=filters, granularity="monthly")
    if not series:
        return []

    points = series[0]["points"]
    results: list[dict[str, object]] = []
    for pt in points:
        # Preserve legacy behavior: omit periods containing only internal transfers.
        if int(pt["transaction_count"]) == 0:
            continue
        results.append(
            {
                "month": pt["period"],
                "income": pt["total_credit"],
                "expenses": pt["total_debit"],
                "net_cash_flow": pt["net_amount"],
                "transaction_count": pt["transaction_count"],
            }
        )
    return results
