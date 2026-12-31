"""Pydantic schemas for currency registry metadata and manual currency confirmation."""

from pydantic import BaseModel, Field, field_validator

from app.services.currency.registry import is_supported_currency


class CurrencyInfoResponse(BaseModel):
    """Supported currency metadata returned from the central registry."""

    code: str
    symbol: str
    name: str
    locale: str
    decimal_places: int
    supported: bool
    is_known: bool


class UpdateStatementCurrencyRequest(BaseModel):
    """Request payload for manually confirming or correcting a statement's currency."""

    currency: str = Field(..., min_length=3, max_length=8)

    @field_validator("currency")
    @classmethod
    def validate_supported_currency(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not is_supported_currency(cleaned):
            raise ValueError(
                f"Unsupported currency code '{value}'. Provide a supported ISO currency code."
            )
        return cleaned
