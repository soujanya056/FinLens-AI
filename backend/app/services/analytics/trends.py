"""Monthly income, expense, and cash flow SQL aggregation."""

from sqlalchemy import case, extract, func, select
from sqlalchemy.orm import Session

from app.models.statement import Transaction
from app.services.analytics.common import (
    ZERO,
    non_transfer_condition,
    quantize_money,
)


def compute_monthly_trends(
    db: Session,
    *,
    filters: list,
) -> list[dict[str, object]]:
    """Aggregate monthly income, expenses, net cash flow, and transaction count."""
    not_transfer = non_transfer_condition()
    year_col = extract("year", Transaction.transaction_date).label("yr")
    month_col = extract("month", Transaction.transaction_date).label("mo")

    rows = db.execute(
        select(
            year_col,
            month_col,
            func.coalesce(
                func.sum(
                    case(
                        (Transaction.transaction_type == "credit", Transaction.credit),
                        else_=ZERO,
                    )
                ),
                ZERO,
            ).label("income"),
            func.coalesce(
                func.sum(
                    case(
                        (Transaction.transaction_type == "debit", Transaction.debit),
                        else_=ZERO,
                    )
                ),
                ZERO,
            ).label("expenses"),
            func.count(Transaction.id).label("tx_count"),
        )
        .where(*filters, not_transfer)
        .group_by(year_col, month_col)
        .order_by(year_col.asc(), month_col.asc())
    ).all()

    results: list[dict[str, object]] = []
    for yr, mo, income_raw, expenses_raw, tx_count in rows:
        income = quantize_money(income_raw)
        expenses = quantize_money(expenses_raw)
        results.append(
            {
                "month": f"{int(yr):04d}-{int(mo):02d}",
                "income": income,
                "expenses": expenses,
                "net_cash_flow": income - expenses,
                "transaction_count": int(tx_count),
            }
        )
    return results
