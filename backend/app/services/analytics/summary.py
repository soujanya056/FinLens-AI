"""Overall financial summary SQL aggregation (excluding internal transfers by default)."""

from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models.statement import Transaction
from app.services.analytics.common import (
    ZERO,
    build_currency_display_meta,
    is_transfer_condition,
    non_transfer_condition,
    quantize_for_currency,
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


def compute_currency_summaries(
    db: Session,
    *,
    filters: list,
) -> list[dict[str, object]]:
    """Compute separate debit/credit/transfer summaries grouped by Transaction.currency."""
    not_transfer = non_transfer_condition()
    is_transfer = is_transfer_condition()

    rows = db.execute(
        select(
            Transaction.currency.label("currency"),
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
                func.sum(case(((Transaction.transaction_type == "debit") & not_transfer, 1), else_=0)),
                0,
            ).label("debit_count"),
            func.coalesce(
                func.sum(case(((Transaction.transaction_type == "credit") & not_transfer, 1), else_=0)),
                0,
            ).label("credit_count"),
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
        .where(*filters)
        .group_by(Transaction.currency)
        .order_by(Transaction.currency.asc())
    ).all()

    summaries: list[dict[str, object]] = []
    for row in rows:
        code = str(row.currency)
        total_debit = quantize_for_currency(row.total_debit, code)
        total_credit = quantize_for_currency(row.total_credit, code)
        excluded_amount = quantize_for_currency(row.excluded_transfer_amount, code)
        summaries.append(
            {
                **build_currency_display_meta(code),
                "total_debit": total_debit,
                "total_credit": total_credit,
                "net_amount": total_credit - total_debit,
                "debit_count": int(row.debit_count),
                "credit_count": int(row.credit_count),
                "transaction_count": int(row.included_count),
                "all_transactions_count": int(row.all_count),
                "excluded_transfer_count": int(row.excluded_transfer_count),
                "excluded_transfer_amount": excluded_amount,
            }
        )
    return summaries
