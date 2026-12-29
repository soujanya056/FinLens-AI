import { ListOrdered } from "lucide-react";

import { PlaceholderPage } from "../components/PlaceholderPage";

export function TransactionsPage() {
  return (
    <PlaceholderPage
      icon={ListOrdered}
      title="Transactions"
      subtitle="Browse, filter, and categorize extracted financial transactions with explicit credit and debit separation."
      plannedCapabilities={[
        "Explicit CREDIT and DEBIT transaction types backed by PostgreSQL Numeric/Decimal amounts.",
        "Normalized merchant descriptions and consistent category assignment.",
        "Filtering by date range, account, transaction type, and category.",
        "Duplicate detection and audit traceability back to source statements.",
      ]}
    />
  );
}
