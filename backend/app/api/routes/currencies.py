"""API routes exposing the central currency registry."""

from fastapi import APIRouter

from app.schemas.currency import CurrencyInfoResponse
from app.services.currency.registry import (
    UNKNOWN_CURRENCY_INFO,
    list_supported_currencies,
)

router = APIRouter(prefix="/currencies", tags=["Currencies"])


@router.get(
    "",
    response_model=list[CurrencyInfoResponse],
    summary="List supported currencies and unknown sentinel",
)
def get_currencies() -> list[CurrencyInfoResponse]:
    """Return all registered currencies plus XXX (Unknown) from the central registry."""
    entries = [*list_supported_currencies(), UNKNOWN_CURRENCY_INFO]
    return [
        CurrencyInfoResponse(
            code=entry.code,
            symbol=entry.symbol,
            name=entry.name,
            locale=entry.locale,
            decimal_places=entry.decimal_places,
            supported=entry.is_known,
            is_known=entry.is_known,
        )
        for entry in entries
    ]
