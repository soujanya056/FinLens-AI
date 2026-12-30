import { useQuery } from "@tanstack/react-query";

import {
  fetchAnalyticsOverview,
  fetchCategoryAnalytics,
  fetchIncomeAnalytics,
  fetchMonthlyAnalytics,
  fetchSpendingInsights,
} from "../services/analyticsService";
import type { AnalyticsFilterParams } from "../types/analytics";

export const ANALYTICS_QUERY_KEYS = {
  overview: (params: AnalyticsFilterParams) => ["analytics", "overview", params] as const,
  monthly: (params: AnalyticsFilterParams) => ["analytics", "monthly", params] as const,
  categories: (params: AnalyticsFilterParams) => ["analytics", "categories", params] as const,
  income: (params: AnalyticsFilterParams) => ["analytics", "income", params] as const,
  insights: (params: AnalyticsFilterParams) => ["analytics", "insights", params] as const,
};

export function useAnalyticsOverview(params: AnalyticsFilterParams = {}) {
  return useQuery({
    queryKey: ANALYTICS_QUERY_KEYS.overview(params),
    queryFn: () => fetchAnalyticsOverview(params),
    retry: 1,
  });
}

export function useMonthlyAnalytics(params: AnalyticsFilterParams = {}) {
  return useQuery({
    queryKey: ANALYTICS_QUERY_KEYS.monthly(params),
    queryFn: () => fetchMonthlyAnalytics(params),
    retry: 1,
  });
}

export function useCategoryAnalytics(params: AnalyticsFilterParams = {}) {
  return useQuery({
    queryKey: ANALYTICS_QUERY_KEYS.categories(params),
    queryFn: () => fetchCategoryAnalytics(params),
    retry: 1,
  });
}

export function useIncomeAnalytics(params: AnalyticsFilterParams = {}) {
  return useQuery({
    queryKey: ANALYTICS_QUERY_KEYS.income(params),
    queryFn: () => fetchIncomeAnalytics(params),
    retry: 1,
  });
}

export function useSpendingInsights(params: AnalyticsFilterParams = {}) {
  return useQuery({
    queryKey: ANALYTICS_QUERY_KEYS.insights(params),
    queryFn: () => fetchSpendingInsights(params),
    retry: 1,
  });
}
