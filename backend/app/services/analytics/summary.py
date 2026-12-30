"""Overall financial summary SQL aggregation (excluding internal transfers by default)."""

from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models.statement import Transaction
from app.services.analytics.common import (
    ZERO,
    is_transfer_condition,
    non_transfer_condition,
    quantize_money,
)


def compute_financial_overview(
    db: Session,
    *,
    filters: list,
) -> dict[str, object]:
    """Compute income, expenses, net cash flow, averages, and extremes in SQL."""
    not_transfer = non_transfer_condition()
    is_transfer = is_transfer_condition()

    agg = db.execute(
        select(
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
            ),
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
            ),
            func.coalesce(
                func.sum(case((not_transfer, 1), else_=0)),
                0,
            ),
            func.count(Transaction.id),
            func.coalesce(
                func.sum(case((is_transfer, 1), else_=0)),
                0,
            ),
            func.coalesce(
                func.sum(case((is_transfer, Transaction.amount), else_=ZERO)),
                ZERO,
            ),
            func.avg(case((not_transfer, Transaction.amount), else_=None)),
            func.max(
                case(
                    (
                        (Transaction.transaction_type == "debit") & not_transfer,
                        Transaction.debit,
                    ),
                    else_=None,
                )
            ),
            func.max(
                case(
                    (
                        (Transaction.transaction_type == "credit") & not_transfer,
                        Transaction.credit,
                    ),
                    else_=None,
                )
            ),
        ).where(*filters)
    ).one()

    (
        total_income_raw,
        total_expenses_raw,
        non_transfer_count,
        all_tx_count,
        excluded_transfer_count,
        excluded_transfer_amount_raw,
        avg_tx_raw,
        largest_debit_raw,
        largest_credit_raw,
    ) = agg

    total_income: Decimal = quantize_money(total_income_raw)
    total_expenses: Decimal = quantize_money(total_expenses_raw)

    return {
        "total_income": total_income,
        "total_expenses": total_expenses,
        "net_cash_flow": total_income - total_expenses,
        "total_transactions": int(non_transfer_count),
        "all_transactions_count": int(all_tx_count),
        "excluded_transfer_count": int(excluded_transfer_count),
        "excluded_transfer_amount": quantize_money(excluded_transfer_amount_raw),
        "average_transaction_value": quantize_money(avg_tx_raw),
        "largest_debit": quantize_money(largest_debit_raw) if largest_debit_raw is not None else None,
        "largest_credit": quantize_money(largest_credit_raw) if largest_credit_raw is not None else None,
    }
