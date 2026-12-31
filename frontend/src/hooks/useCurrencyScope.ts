import { useIsFetching, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import type { AnalyticsFilterParams } from "../types/analytics";
import { useCurrencySummaries } from "./useAnalytics";

/**
 * Decides which analytics view a page may show. Totals are only combined when
 * a single currency is in scope; otherwise each currency is shown on its own.
 */
export function useCurrencyScope(filters: AnalyticsFilterParams) {
  const [selected, setSelected] = useState("");
  const summariesQuery = useCurrencySummaries(filters);
  const queryClient = useQueryClient();
  const isRefreshing = useIsFetching({ queryKey: ["analytics"] }) > 0;

  const summaries = summariesQuery.data?.currency_summaries ?? [];
  const activeCurrency = selected || (summaries.length === 1 ? summaries[0].currency : "");
  const isMixed = !selected && summaries.length > 1;

  return {
    selected,
    setSelected,
    summariesQuery,
    summaries,
    activeCurrency,
    isMixed,
    /** The selected currency has no transactions under these filters. */
    isSelectionEmpty:
      Boolean(selected) &&
      summariesQuery.isSuccess &&
      !summaries.some((s) => s.currency === selected),
    /** Single-currency endpoints refuse mixed data, so wait until we know. */
    singleEnabled: !summariesQuery.isLoading && !isMixed,
    scopedFilters: { ...filters, currency: activeCurrency || undefined },
    isRefreshing,
    refresh: () => void queryClient.refetchQueries({ queryKey: ["analytics"], type: "active" }),
  };
}
