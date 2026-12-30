"""Pydantic response schemas for Phase 3 financial analytics endpoints."""

from decimal import Decimal

from pydantic import BaseModel, field_serializer


def _fmt(value: Decimal) -> str:
    return f"{value:.2f}"


class AnalyticsOverviewResponse(BaseModel):
    currency: str
    available_currencies: list[str]
    transfers_excluded: bool
    total_income: Decimal
    total_expenses: Decimal
    net_cash_flow: Decimal
    total_transactions: int
    all_transactions_count: int
    excluded_transfer_count: int
    excluded_transfer_amount: Decimal
    average_transaction_value: Decimal
    largest_debit: Decimal | None = None
    largest_credit: Decimal | None = None

    @field_serializer(
        "total_income",
        "total_expenses",
        "net_cash_flow",
        "excluded_transfer_amount",
        "average_transaction_value",
    )
    def ser_money(self, value: Decimal) -> str:
        return _fmt(value)

    @field_serializer("largest_debit", "largest_credit")
    def ser_opt_money(self, value: Decimal | None) -> str | None:
        return None if value is None else _fmt(value)


class MonthlyTrendItem(BaseModel):
    month: str
    income: Decimal
    expenses: Decimal
    net_cash_flow: Decimal
    transaction_count: int

    @field_serializer("income", "expenses", "net_cash_flow")
    def ser_money(self, value: Decimal) -> str:
        return _fmt(value)


class MonthlyAnalyticsResponse(BaseModel):
    currency: str
    transfers_excluded: bool
    months: list[MonthlyTrendItem]


class CategoryBreakdownItem(BaseModel):
    category: str
    color: str
    total_amount: Decimal
    transaction_count: int
    percentage: Decimal

    @field_serializer("total_amount", "percentage")
    def ser_money(self, value: Decimal) -> str:
        return _fmt(value)


class CategoryAnalyticsResponse(BaseModel):
    currency: str
    total_expenses: Decimal
    transfers_excluded: bool
    income_categories_excluded: bool
    categories: list[CategoryBreakdownItem]

    @field_serializer("total_expenses")
    def ser_money(self, value: Decimal) -> str:
        return _fmt(value)


class MonthlyIncomeItem(BaseModel):
    month: str
    income: Decimal
    transaction_count: int

    @field_serializer("income")
    def ser_money(self, value: Decimal) -> str:
        return _fmt(value)


class IncomeAnalyticsResponse(BaseModel):
    currency: str
    transfers_excluded: bool
    total_income: Decimal
    income_transaction_count: int
    categories: list[CategoryBreakdownItem]
    monthly: list[MonthlyIncomeItem]

    @field_serializer("total_income")
    def ser_money(self, value: Decimal) -> str:
        return _fmt(value)


class CategoryIncreaseDetail(BaseModel):
    category: str
    previous_month: str
    current_month: str
    previous_amount: Decimal
    current_amount: Decimal
    increase_amount: Decimal

    @field_serializer("previous_amount", "current_amount", "increase_amount")
    def ser_money(self, value: Decimal) -> str:
        return _fmt(value)


class InsightItem(BaseModel):
    code: str
    title: str
    description: str


class SpendingInsightsResponse(BaseModel):
    currency: str
    has_sufficient_history: bool
    highest_spending_category: str | None = None
    highest_spending_category_amount: Decimal | None = None
    highest_expense_month: str | None = None
    highest_expense_month_amount: Decimal | None = None
    average_monthly_expenses: Decimal | None = None
    top_category_increase: CategoryIncreaseDetail | None = None
    insights: list[InsightItem]

    @field_serializer(
        "highest_spending_category_amount",
        "highest_expense_month_amount",
        "average_monthly_expenses",
    )
    def ser_opt_money(self, value: Decimal | None) -> str | None:
        return None if value is None else _fmt(value)
