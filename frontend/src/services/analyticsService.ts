import { apiClient } from "./api";
import type {
  AnalyticsFilterParams,
  AnalyticsOverview,
  CategoryAnalyticsResponse,
  IncomeAnalyticsResponse,
  MonthlyAnalyticsResponse,
  SpendingInsightsResponse,
} from "../types/analytics";

function cleanParams(params: AnalyticsFilterParams): Record<string, string> {
  const query: Record<string, string> = {};
  if (params.start_date) query.start_date = params.start_date;
  if (params.end_date) query.end_date = params.end_date;
  if (params.statement_id) query.statement_id = params.statement_id;
  if (params.currency) query.currency = params.currency;
  return query;
}

export async function fetchAnalyticsOverview(
  params: AnalyticsFilterParams = {},
): Promise<AnalyticsOverview> {
  const response = await apiClient.get<AnalyticsOverview>("/api/v1/analytics/overview", {
    params: cleanParams(params),
  });
  return response.data;
}

export async function fetchMonthlyAnalytics(
  params: AnalyticsFilterParams = {},
): Promise<MonthlyAnalyticsResponse> {
  const response = await apiClient.get<MonthlyAnalyticsResponse>("/api/v1/analytics/monthly", {
    params: cleanParams(params),
  });
  return response.data;
}

export async function fetchCategoryAnalytics(
  params: AnalyticsFilterParams = {},
): Promise<CategoryAnalyticsResponse> {
  const response = await apiClient.get<CategoryAnalyticsResponse>("/api/v1/analytics/categories", {
    params: cleanParams(params),
  });
  return response.data;
}

export async function fetchIncomeAnalytics(
  params: AnalyticsFilterParams = {},
): Promise<IncomeAnalyticsResponse> {
  const response = await apiClient.get<IncomeAnalyticsResponse>("/api/v1/analytics/income", {
    params: cleanParams(params),
  });
  return response.data;
}

export async function fetchSpendingInsights(
  params: AnalyticsFilterParams = {},
): Promise<SpendingInsightsResponse> {
  const response = await apiClient.get<SpendingInsightsResponse>("/api/v1/analytics/insights", {
    params: cleanParams(params),
  });
  return response.data;
}
