"""Pydantic response schemas for single-currency and currency-grouped financial analytics."""

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, field_serializer

from app.services.currency.registry import format_decimal_for_currency


def _fmt_pct(value: Decimal) -> str:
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
        return format_decimal_for_currency(value, self.currency)

    @field_serializer("largest_debit", "largest_credit")
    def ser_opt_money(self, value: Decimal | None) -> str | None:
        return None if value is None else format_decimal_for_currency(value, self.currency)


class MonthlyTrendItem(BaseModel):
    month: str
    income: Decimal
    expenses: Decimal
    net_cash_flow: Decimal
    transaction_count: int


class MonthlyAnalyticsResponse(BaseModel):
    currency: str
    transfers_excluded: bool
    months: list[MonthlyTrendItem]

    @field_serializer("months")
    def ser_months(self, items: list[MonthlyTrendItem]) -> list[dict[str, object]]:
        return [
            {
                "month": item.month,
                "income": format_decimal_for_currency(item.income, self.currency),
                "expenses": format_decimal_for_currency(item.expenses, self.currency),
                "net_cash_flow": format_decimal_for_currency(item.net_cash_flow, self.currency),
                "transaction_count": item.transaction_count,
            }
            for item in items
        ]


class CategoryBreakdownItem(BaseModel):
    category: str
    color: str
    total_amount: Decimal
    transaction_count: int
    percentage: Decimal


class CategoryAnalyticsResponse(BaseModel):
    currency: str
    total_expenses: Decimal
    transfers_excluded: bool
    income_categories_excluded: bool
    categories: list[CategoryBreakdownItem]

    @field_serializer("total_expenses")
    def ser_money(self, value: Decimal) -> str:
        return format_decimal_for_currency(value, self.currency)

    @field_serializer("categories")
    def ser_categories(self, items: list[CategoryBreakdownItem]) -> list[dict[str, object]]:
        return [
            {
                "category": item.category,
                "color": item.color,
                "total_amount": format_decimal_for_currency(item.total_amount, self.currency),
                "transaction_count": item.transaction_count,
                "percentage": _fmt_pct(item.percentage),
            }
            for item in items
        ]


class MonthlyIncomeItem(BaseModel):
    month: str
    income: Decimal
    transaction_count: int


class IncomeAnalyticsResponse(BaseModel):
    currency: str
    transfers_excluded: bool
    total_income: Decimal
    income_transaction_count: int
    categories: list[CategoryBreakdownItem]
    monthly: list[MonthlyIncomeItem]

    @field_serializer("total_income")
    def ser_money(self, value: Decimal) -> str:
        return format_decimal_for_currency(value, self.currency)

    @field_serializer("categories")
    def ser_categories(self, items: list[CategoryBreakdownItem]) -> list[dict[str, object]]:
        return [
            {
                "category": item.category,
                "color": item.color,
                "total_amount": format_decimal_for_currency(item.total_amount, self.currency),
                "transaction_count": item.transaction_count,
                "percentage": _fmt_pct(item.percentage),
            }
            for item in items
        ]

    @field_serializer("monthly")
    def ser_monthly(self, items: list[MonthlyIncomeItem]) -> list[dict[str, object]]:
        return [
            {
                "month": item.month,
                "income": format_decimal_for_currency(item.income, self.currency),
                "transaction_count": item.transaction_count,
            }
            for item in items
        ]


class CategoryIncreaseDetail(BaseModel):
    category: str
    previous_month: str
    current_month: str
    previous_amount: Decimal
    current_amount: Decimal
    increase_amount: Decimal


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
        return None if value is None else format_decimal_for_currency(value, self.currency)

    @field_serializer("top_category_increase")
    def ser_increase(
        self,
        value: CategoryIncreaseDetail | None,
    ) -> dict[str, object] | None:
        if value is None:
            return None
        return {
            "category": value.category,
            "previous_month": value.previous_month,
            "current_month": value.current_month,
            "previous_amount": format_decimal_for_currency(value.previous_amount, self.currency),
            "current_amount": format_decimal_for_currency(value.current_amount, self.currency),
            "increase_amount": format_decimal_for_currency(value.increase_amount, self.currency),
        }


# ---------------------------------------------------------------------------
# Phase 4D: Currency-aware grouped analytics schemas
# ---------------------------------------------------------------------------


class CurrencySummaryItem(BaseModel):
    currency: str
    symbol: str
    name: str
    decimal_places: int
    is_known: bool
    total_debit: Decimal
    total_credit: Decimal
    net_amount: Decimal
    debit_count: int
    credit_count: int
    transaction_count: int
    all_transactions_count: int
    excluded_transfer_count: int
    excluded_transfer_amount: Decimal

    @field_serializer("total_debit", "total_credit", "net_amount", "excluded_transfer_amount")
    def ser_money(self, value: Decimal) -> str:
        return format_decimal_for_currency(value, self.currency)


class CurrencySummariesResponse(BaseModel):
    transfers_excluded: bool
    currency_summaries: list[CurrencySummaryItem]


class CurrencyMonthlyPoint(BaseModel):
    month: str
    total_debit: Decimal
    total_credit: Decimal
    net_amount: Decimal
    transaction_count: int
    all_transactions_count: int
    excluded_transfer_count: int
    excluded_transfer_amount: Decimal


class CurrencyMonthlySeries(BaseModel):
    currency: str
    symbol: str
    name: str
    decimal_places: int
    is_known: bool
    months: list[CurrencyMonthlyPoint]

    @field_serializer("months")
    def ser_months(self, items: list[CurrencyMonthlyPoint]) -> list[dict[str, object]]:
        return [
            {
                "month": item.month,
                "total_debit": format_decimal_for_currency(item.total_debit, self.currency),
                "total_credit": format_decimal_for_currency(item.total_credit, self.currency),
                "net_amount": format_decimal_for_currency(item.net_amount, self.currency),
                "transaction_count": item.transaction_count,
                "all_transactions_count": item.all_transactions_count,
                "excluded_transfer_count": item.excluded_transfer_count,
                "excluded_transfer_amount": format_decimal_for_currency(
                    item.excluded_transfer_amount, self.currency
                ),
            }
            for item in items
        ]


class MonthlyByCurrencyResponse(BaseModel):
    transfers_excluded: bool
    series: list[CurrencyMonthlySeries]


class CurrencyCategoryItem(BaseModel):
    category: str
    color: str
    kind: Literal["expense", "income", "transfer", "other"]
    total_debit: Decimal
    total_credit: Decimal
    transaction_count: int
    excluded_from_totals: bool
    percentage: Decimal


class CurrencyCategoryGroup(BaseModel):
    currency: str
    symbol: str
    name: str
    decimal_places: int
    is_known: bool
    total_expenses: Decimal
    total_income: Decimal
    transaction_count: int
    all_transactions_count: int
    excluded_transfer_count: int
    excluded_transfer_amount: Decimal
    categories: list[CurrencyCategoryItem]

    @field_serializer("total_expenses", "total_income", "excluded_transfer_amount")
    def ser_money(self, value: Decimal) -> str:
        return format_decimal_for_currency(value, self.currency)

    @field_serializer("categories")
    def ser_categories(self, items: list[CurrencyCategoryItem]) -> list[dict[str, object]]:
        return [
            {
                "category": item.category,
                "color": item.color,
                "kind": item.kind,
                "total_debit": format_decimal_for_currency(item.total_debit, self.currency),
                "total_credit": format_decimal_for_currency(item.total_credit, self.currency),
                "transaction_count": item.transaction_count,
                "excluded_from_totals": item.excluded_from_totals,
                "percentage": _fmt_pct(item.percentage),
            }
            for item in items
        ]


class CategoriesByCurrencyResponse(BaseModel):
    transfers_excluded: bool
    income_categories_excluded_from_expenses: bool
    currency_groups: list[CurrencyCategoryGroup]


class CurrencyTrendPoint(BaseModel):
    period: str
    total_debit: Decimal
    total_credit: Decimal
    net_amount: Decimal
    transaction_count: int
    all_transactions_count: int
    excluded_transfer_count: int
    excluded_transfer_amount: Decimal


class CurrencyTrendSeries(BaseModel):
    currency: str
    symbol: str
    name: str
    decimal_places: int
    is_known: bool
    points: list[CurrencyTrendPoint]

    @field_serializer("points")
    def ser_points(self, items: list[CurrencyTrendPoint]) -> list[dict[str, object]]:
        return [
            {
                "period": item.period,
                "total_debit": format_decimal_for_currency(item.total_debit, self.currency),
                "total_credit": format_decimal_for_currency(item.total_credit, self.currency),
                "net_amount": format_decimal_for_currency(item.net_amount, self.currency),
                "transaction_count": item.transaction_count,
                "all_transactions_count": item.all_transactions_count,
                "excluded_transfer_count": item.excluded_transfer_count,
                "excluded_transfer_amount": format_decimal_for_currency(
                    item.excluded_transfer_amount, self.currency
                ),
            }
            for item in items
        ]


class CurrencyTrendsResponse(BaseModel):
    granularity: Literal["daily", "monthly"]
    transfers_excluded: bool
    series: list[CurrencyTrendSeries]
