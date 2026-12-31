import { useQuery } from "@tanstack/react-query";

import {
  fetchAnalyticsOverview,
  fetchCategoriesByCurrency,
  fetchCategoryAnalytics,
  fetchCurrencySummaries,
  fetchCurrencyTrends,
  fetchIncomeAnalytics,
  fetchMonthlyAnalytics,
  fetchMonthlyByCurrency,
  fetchSpendingInsights,
} from "../services/analyticsService";
import type { AnalyticsFilterParams } from "../types/analytics";
import type { TrendGranularity } from "../types/currency";

export const ANALYTICS_QUERY_KEYS = {
  overview: (params: AnalyticsFilterParams) => ["analytics", "overview", params] as const,
  monthly: (params: AnalyticsFilterParams) => ["analytics", "monthly", params] as const,
  categories: (params: AnalyticsFilterParams) => ["analytics", "categories", params] as const,
  income: (params: AnalyticsFilterParams) => ["analytics", "income", params] as const,
  insights: (params: AnalyticsFilterParams) => ["analytics", "insights", params] as const,
};

export function useAnalyticsOverview(params: AnalyticsFilterParams = {}, enabled = true) {
  return useQuery({
    queryKey: ANALYTICS_QUERY_KEYS.overview(params),
    queryFn: () => fetchAnalyticsOverview(params),
    retry: 1,
    enabled,
  });
}

export function useMonthlyAnalytics(params: AnalyticsFilterParams = {}, enabled = true) {
  return useQuery({
    queryKey: ANALYTICS_QUERY_KEYS.monthly(params),
    queryFn: () => fetchMonthlyAnalytics(params),
    retry: 1,
    enabled,
  });
}

export function useCategoryAnalytics(params: AnalyticsFilterParams = {}, enabled = true) {
  return useQuery({
    queryKey: ANALYTICS_QUERY_KEYS.categories(params),
    queryFn: () => fetchCategoryAnalytics(params),
    retry: 1,
    enabled,
  });
}

export function useIncomeAnalytics(params: AnalyticsFilterParams = {}, enabled = true) {
  return useQuery({
    queryKey: ANALYTICS_QUERY_KEYS.income(params),
    queryFn: () => fetchIncomeAnalytics(params),
    retry: 1,
    enabled,
  });
}

export function useSpendingInsights(params: AnalyticsFilterParams = {}, enabled = true) {
  return useQuery({
    queryKey: ANALYTICS_QUERY_KEYS.insights(params),
    queryFn: () => fetchSpendingInsights(params),
    retry: 1,
    enabled,
  });
}

export function useCurrencySummaries(params: AnalyticsFilterParams = {}) {
  return useQuery({
    queryKey: ["analytics", "currencies", params],
    queryFn: () => fetchCurrencySummaries(params),
    retry: 1,
  });
}

export function useMonthlyByCurrency(params: AnalyticsFilterParams = {}, enabled = true) {
  return useQuery({
    queryKey: ["analytics", "monthly-by-currency", params],
    queryFn: () => fetchMonthlyByCurrency(params),
    retry: 1,
    enabled,
  });
}

export function useCategoriesByCurrency(params: AnalyticsFilterParams = {}, enabled = true) {
  return useQuery({
    queryKey: ["analytics", "categories-by-currency", params],
    queryFn: () => fetchCategoriesByCurrency(params),
    retry: 1,
    enabled,
  });
}

export function useCurrencyTrends(
  granularity: TrendGranularity,
  params: AnalyticsFilterParams = {},
) {
  return useQuery({
    queryKey: ["analytics", "trends", granularity, params],
    queryFn: () => fetchCurrencyTrends(granularity, params),
    retry: 1,
  });
}
