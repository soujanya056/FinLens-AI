"""Abstract categorizer interface and rule/result dataclasses."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

RuleDirection = Literal["debit", "credit", "any"]
CategorizationMethod = Literal["rule", "manual", "ai", "uncategorized"]


@dataclass(frozen=True, slots=True)
class CategorizationRule:
    """Declarative keyword rule mapping normalized transaction text to a category."""

    name: str
    category: str
    keywords: tuple[str, ...]
    direction: RuleDirection = "any"
    confidence: Decimal = Decimal("0.850")
    priority: int = 100


@dataclass(frozen=True, slots=True)
class CategorizationResult:
    """Outcome produced by a BaseCategorizer."""

    category: str
    method: CategorizationMethod
    confidence: Decimal
    matched_rule: str | None = None


class BaseCategorizer(ABC):
    """Common interface so rule-based and future AI categorizers are interchangeable."""

    @abstractmethod
    def categorize(
        self,
        *,
        description: str,
        transaction_type: str,
        reference_number: str | None = None,
    ) -> CategorizationResult:
        """Classify a single normalized transaction."""
