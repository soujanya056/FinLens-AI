"""Pydantic schemas for transaction categorization and category summaries."""

from decimal import Decimal
from typing import Literal
import uuid

from pydantic import BaseModel, Field, field_serializer

from app.services.currency.registry import format_decimal_for_currency


class CategoryMetadataResponse(BaseModel):
    """Registered transaction category definition."""

    name: str
    slug: str
    kind: Literal["expense", "income", "transfer", "other"]
    color: str
    description: str


class CategorizeTransactionsRequest(BaseModel):
    """Request body for batch rule-based categorization."""

    statement_id: uuid.UUID | None = None
    only_uncategorized: bool = False


class CategorizeTransactionsResponse(BaseModel):
    """Summary returned after running batch categorization."""

    statement_id: uuid.UUID | None = None
    processed: int
    updated: int
    skipped_manual: int
    unchanged: int


class UpdateTransactionCategoryRequest(BaseModel):
    """Request body for manual category assignment."""

    category: str = Field(..., min_length=1, max_length=64)
    confirmed: bool = True


class CategorySummaryItem(BaseModel):
    """Aggregated count and amount for a single category."""

    category: str
    kind: Literal["expense", "income", "transfer", "other"]
    color: str
    transaction_count: int
    total_amount: Decimal

    @field_serializer("total_amount")
    def serialize_decimal(self, value: Decimal) -> str:
        return f"{value:.2f}"


class CategorySummaryResponse(BaseModel):
    """Summary across all categories present in the selected scope."""

    currency: str
    items: list[CategorySummaryItem]
    total_transactions: int
    total_amount: Decimal

    @field_serializer("total_amount")
    def serialize_decimal(self, value: Decimal) -> str:
        return format_decimal_for_currency(value, self.currency)

    @field_serializer("items")
    def serialize_items(self, items: list[CategorySummaryItem]) -> list[dict[str, object]]:
        return [
            {
                "category": item.category,
                "kind": item.kind,
                "color": item.color,
                "transaction_count": item.transaction_count,
                "total_amount": format_decimal_for_currency(item.total_amount, self.currency),
            }
            for item in items
        ]
