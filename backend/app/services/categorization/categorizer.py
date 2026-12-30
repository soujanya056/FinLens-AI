"""Deterministic rule-based transaction categorizer."""

from decimal import Decimal
import re

from app.services.categorization.base import (
    BaseCategorizer,
    CategorizationResult,
    CategorizationRule,
)
from app.services.categorization.category_registry import OTHER_CATEGORY
from app.services.categorization.rules import DEFAULT_RULES

ZERO_CONFIDENCE = Decimal("0.000")


def normalize_match_text(text: str | None) -> str:
    """Lowercase and normalize separators/punctuation for deterministic keyword matching."""
    if not text:
        return ""
    cleaned = text.lower()
    cleaned = re.sub(r"[^a-z0-9]+", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


class RuleBasedCategorizer(BaseCategorizer):
    """Evaluates prioritized word-boundary keyword rules deterministically."""

    def __init__(self, rules: tuple[CategorizationRule, ...] = DEFAULT_RULES) -> None:
        self._rules = tuple(sorted(rules, key=lambda r: r.priority))
        # Precompile strict word-boundary patterns ordered longest keyword first
        self._compiled: list[tuple[CategorizationRule, list[tuple[str, re.Pattern[str]]]]] = []
        for rule in self._rules:
            ordered_keywords = sorted(rule.keywords, key=len, reverse=True)
            patterns = [
                (
                    kw,
                    re.compile(rf"\b{re.escape(normalize_match_text(kw))}\b"),
                )
                for kw in ordered_keywords
                if normalize_match_text(kw)
            ]
            self._compiled.append((rule, patterns))

    def categorize(
        self,
        *,
        description: str,
        transaction_type: str,
        reference_number: str | None = None,
    ) -> CategorizationResult:
        """Return the highest-priority matching rule or uncategorized 'Other'."""
        normalized_desc = normalize_match_text(description)
        normalized_ref = normalize_match_text(reference_number)
        combined = f"{normalized_desc} {normalized_ref}".strip()
        tx_type = transaction_type.strip().lower()

        if not combined:
            return CategorizationResult(
                category=OTHER_CATEGORY,
                method="uncategorized",
                confidence=ZERO_CONFIDENCE,
                matched_rule=None,
            )

        for rule, patterns in self._compiled:
            if rule.direction != "any" and rule.direction != tx_type:
                continue
            for _keyword, pattern in patterns:
                if pattern.search(combined):
                    return CategorizationResult(
                        category=rule.category,
                        method="rule",
                        confidence=rule.confidence,
                        matched_rule=rule.name,
                    )

        return CategorizationResult(
            category=OTHER_CATEGORY,
            method="uncategorized",
            confidence=ZERO_CONFIDENCE,
            matched_rule=None,
        )


_default_categorizer = RuleBasedCategorizer()


def get_default_categorizer() -> RuleBasedCategorizer:
    """Return the shared default rule-based categorizer instance."""
    return _default_categorizer
