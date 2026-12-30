"""Registry of supported FinLens AI transaction categories and metadata."""

from dataclasses import dataclass
from typing import Literal

CategoryKind = Literal["expense", "income", "transfer", "other"]


@dataclass(frozen=True, slots=True)
class CategoryDefinition:
    """Metadata describing a transaction category."""

    name: str
    slug: str
    kind: CategoryKind
    color: str
    description: str


DEFAULT_CATEGORIES: tuple[CategoryDefinition, ...] = (
    CategoryDefinition(
        name="Food & Dining",
        slug="food-dining",
        kind="expense",
        color="#f97316",
        description="Restaurants, food delivery apps, cafes, and dining.",
    ),
    CategoryDefinition(
        name="Groceries",
        slug="groceries",
        kind="expense",
        color="#84cc16",
        description="Supermarkets, grocery stores, and household essentials.",
    ),
    CategoryDefinition(
        name="Shopping",
        slug="shopping",
        kind="expense",
        color="#ec4899",
        description="Online marketplaces, clothing, electronics, and retail.",
    ),
    CategoryDefinition(
        name="Transportation",
        slug="transportation",
        kind="expense",
        color="#0ea5e9",
        description="Ride-hailing, fuel, public transit, rail, and air travel.",
    ),
    CategoryDefinition(
        name="Bills & Utilities",
        slug="bills-utilities",
        kind="expense",
        color="#6366f1",
        description="Electricity, water, gas, broadband, and mobile recharge.",
    ),
    CategoryDefinition(
        name="Healthcare",
        slug="healthcare",
        kind="expense",
        color="#14b8a6",
        description="Hospitals, clinics, pharmacies, and diagnostics.",
    ),
    CategoryDefinition(
        name="Education",
        slug="education",
        kind="expense",
        color="#8b5cf6",
        description="Tuition, courses, exam fees, and books.",
    ),
    CategoryDefinition(
        name="Entertainment",
        slug="entertainment",
        kind="expense",
        color="#a855f7",
        description="Streaming subscriptions, movies, gaming, and events.",
    ),
    CategoryDefinition(
        name="Rent & Housing",
        slug="rent-housing",
        kind="expense",
        color="#d97706",
        description="Rent, society maintenance, and housing expenses.",
    ),
    CategoryDefinition(
        name="Investments",
        slug="investments",
        kind="expense",
        color="#0284c7",
        description="Mutual funds, SIPs, stocks, ETFs, and retirement contributions.",
    ),
    CategoryDefinition(
        name="Transfers",
        slug="transfers",
        kind="transfer",
        color="#64748b",
        description="Internal account transfers and bank-to-bank transfers (excluded from income/expense totals).",
    ),
    CategoryDefinition(
        name="Salary & Income",
        slug="salary-income",
        kind="income",
        color="#10b981",
        description="Salary, freelance payouts, dividends, and interest credits.",
    ),
    CategoryDefinition(
        name="ATM & Cash",
        slug="atm-cash",
        kind="expense",
        color="#78716c",
        description="ATM cash withdrawals and cash deposits.",
    ),
    CategoryDefinition(
        name="Fees & Charges",
        slug="fees-charges",
        kind="expense",
        color="#ef4444",
        description="Bank charges, penalties, annual fees, and card fees.",
    ),
    CategoryDefinition(
        name="Other",
        slug="other",
        kind="other",
        color="#94a3b8",
        description="Unclassified transactions awaiting categorization or review.",
    ),
)

_BY_NAME: dict[str, CategoryDefinition] = {cat.name: cat for cat in DEFAULT_CATEGORIES}
_BY_LOWER: dict[str, CategoryDefinition] = {cat.name.lower(): cat for cat in DEFAULT_CATEGORIES}

OTHER_CATEGORY = "Other"
TRANSFERS_CATEGORY = "Transfers"
INCOME_CATEGORIES: frozenset[str] = frozenset(
    cat.name for cat in DEFAULT_CATEGORIES if cat.kind == "income"
)
TRANSFER_CATEGORIES: frozenset[str] = frozenset(
    cat.name for cat in DEFAULT_CATEGORIES if cat.kind == "transfer"
)
EXCLUDED_FROM_EXPENSE_CATEGORIES: frozenset[str] = INCOME_CATEGORIES | TRANSFER_CATEGORIES


def list_categories() -> list[CategoryDefinition]:
    """Return all registered transaction categories in display order."""
    return list(DEFAULT_CATEGORIES)


def is_valid_category(name: str) -> bool:
    """Check whether a category name matches a registered category (case-insensitive)."""
    return name.strip().lower() in _BY_LOWER


def resolve_category_name(name: str) -> str | None:
    """Return the canonical category display name if valid, otherwise None."""
    meta = _BY_LOWER.get(name.strip().lower())
    return meta.name if meta else None


def get_category_meta(name: str | None) -> CategoryDefinition:
    """Return metadata for a category name, falling back to 'Other'."""
    if not name:
        return _BY_NAME[OTHER_CATEGORY]
    return _BY_NAME.get(name) or _BY_LOWER.get(name.strip().lower()) or _BY_NAME[OTHER_CATEGORY]
