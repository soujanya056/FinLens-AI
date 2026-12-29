"""Validation helpers and deterministic duplicate detection."""

from datetime import date
from decimal import Decimal
import hashlib
import re

from app.services.extraction.base_parser import NormalizedTransaction, ValidationWarning


def compute_transaction_fingerprint(
    *,
    transaction_date: date,
    description: str,
    transaction_type: str,
    amount: Decimal,
    reference_number: str | None,
    balance: Decimal | None,
) -> str:
    """Compute a deterministic SHA-256 fingerprint for a transaction.

    Includes balance and reference number when available so legitimate repeated
    transactions with different running balances or references remain distinct.
    """
    normalized_desc = re.sub(r"\s+", " ", description).strip().lower()
    canonical = "|".join(
        [
            transaction_date.isoformat(),
            normalized_desc,
            transaction_type.lower(),
            f"{amount:.2f}",
            (reference_number or "").strip().lower(),
            "" if balance is None else f"{balance:.2f}",
        ]
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def flag_duplicate_transactions(
    transactions: list[NormalizedTransaction],
    existing_fingerprints: set[str] | None = None,
) -> list[ValidationWarning]:
    """Flag duplicate transactions deterministically without removing any rows."""
    seen: set[str] = set(existing_fingerprints or ())
    warnings: list[ValidationWarning] = []

    for tx in transactions:
        if tx.fingerprint in seen:
            tx.is_duplicate = True
            warnings.append(
                ValidationWarning(
                    row_number=tx.row_index,
                    code="duplicate_transaction",
                    message=(
                        "Potential duplicate transaction detected based on date, "
                        "description, type, amount, reference, and balance."
                    ),
                )
            )
        else:
            seen.add(tx.fingerprint)

    return warnings
