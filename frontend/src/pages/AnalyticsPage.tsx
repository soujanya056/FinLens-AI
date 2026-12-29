import { BarChart3 } from "lucide-react";

import { PlaceholderPage } from "../components/PlaceholderPage";

export function AnalyticsPage() {
  return (
    <PlaceholderPage
      icon={BarChart3}
      title="Analytics"
      subtitle="Explore deterministic spending breakdowns, monthly cash flow trends, and credit vs. debit comparisons."
      plannedCapabilities={[
        "All totals computed deterministically in SQL/Python using Decimal precision.",
        "Interactive cash flow, category distribution, and trend visualizations.",
        "Accurate separation of inflows (CREDIT) and outflows (DEBIT).",
        "Period-over-period comparisons once historical data is ingested.",
      ]}
    />
  );
}
