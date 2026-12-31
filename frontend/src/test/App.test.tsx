import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AppRoutes } from "../App";
import * as analyticsService from "../services/analyticsService";
import * as currencyService from "../services/currencyService";
import * as healthService from "../services/healthService";

function mockEmptyAnalytics() {
  vi.spyOn(currencyService, "fetchCurrencies").mockResolvedValue([]);
  vi.spyOn(analyticsService, "fetchCurrencySummaries").mockResolvedValue({
    transfers_excluded: true,
    currency_summaries: [],
  });
  vi.spyOn(analyticsService, "fetchAnalyticsOverview").mockResolvedValue({
    currency: "INR",
    available_currencies: [],
    transfers_excluded: true,
    total_income: "0.00",
    total_expenses: "0.00",
    net_cash_flow: "0.00",
    total_transactions: 0,
    all_transactions_count: 0,
    excluded_transfer_count: 0,
    excluded_transfer_amount: "0.00",
    average_transaction_value: "0.00",
    largest_debit: null,
    largest_credit: null,
  });
  vi.spyOn(analyticsService, "fetchMonthlyAnalytics").mockResolvedValue({
    currency: "INR",
    transfers_excluded: true,
    months: [],
  });
  vi.spyOn(analyticsService, "fetchCategoryAnalytics").mockResolvedValue({
    currency: "INR",
    total_expenses: "0.00",
    transfers_excluded: true,
    income_categories_excluded: true,
    categories: [],
  });
  vi.spyOn(analyticsService, "fetchIncomeAnalytics").mockResolvedValue({
    currency: "INR",
    transfers_excluded: true,
    total_income: "0.00",
    income_transaction_count: 0,
    categories: [],
    monthly: [],
  });
}

function renderApp(initialRoute = "/") {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialRoute]}>
        <AppRoutes />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("FinLens AI Frontend Shell (unit/component tests)", () => {
  it("renders dashboard with healthy API and database statuses from health service", async () => {
    vi.spyOn(healthService, "fetchApiHealth").mockResolvedValue({
      app_name: "FinLens AI",
      status: "healthy",
      api_version: "1.0.0",
      environment: "development",
    });
    vi.spyOn(healthService, "fetchDatabaseHealth").mockResolvedValue({
      app_name: "FinLens AI",
      status: "healthy",
      database: "connected",
      api_version: "1.0.0",
    });
    mockEmptyAnalytics();

    renderApp("/");

    expect(screen.getByText("Welcome to FinLens AI")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText("API Online")).toBeInTheDocument();
      expect(screen.getByText("PostgreSQL (SQLAlchemy 2.x + Psycopg 3)")).toBeInTheDocument();
    });
  });

  it("displays clear unavailable state when database health reports unavailable", async () => {
    vi.spyOn(healthService, "fetchApiHealth").mockResolvedValue({
      app_name: "FinLens AI",
      status: "healthy",
      api_version: "1.0.0",
      environment: "development",
    });
    vi.spyOn(healthService, "fetchDatabaseHealth").mockResolvedValue({
      app_name: "FinLens AI",
      status: "unhealthy",
      database: "unavailable",
      api_version: "1.0.0",
      detail: "Database connection check failed.",
    });
    mockEmptyAnalytics();

    renderApp("/");

    await waitFor(() => {
      expect(screen.getByText("PostgreSQL is currently unavailable")).toBeInTheDocument();
    });
  });

  it("renders planned placeholder page for Anomalies with accurate terminology", async () => {
    vi.spyOn(healthService, "fetchApiHealth").mockResolvedValue({
      app_name: "FinLens AI",
      status: "healthy",
      api_version: "1.0.0",
      environment: "development",
    });
    vi.spyOn(healthService, "fetchDatabaseHealth").mockResolvedValue({
      app_name: "FinLens AI",
      status: "healthy",
      database: "connected",
      api_version: "1.0.0",
    });

    renderApp("/anomalies");

    expect(screen.getByText("Anomalies is scheduled for a future phase")).toBeInTheDocument();
    expect(
      screen.getByText(/anomaly detection—never as guaranteed fraud detection/i),
    ).toBeInTheDocument();
  });
});
