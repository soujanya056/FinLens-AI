import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AnalyticsPage } from "../pages/AnalyticsPage";
import { DashboardPage } from "../pages/DashboardPage";
import { TransactionsPage } from "../pages/TransactionsPage";
import * as analyticsService from "../services/analyticsService";
import * as categoryService from "../services/categoryService";
import * as currencyService from "../services/currencyService";
import * as healthService from "../services/healthService";
import * as statementService from "../services/statementService";

function renderWithProviders(ui: React.ReactElement, initialRoute = "/") {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialRoute]}>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.restoreAllMocks();
});

const SAMPLE_CATEGORIES = [
  {
    name: "Food & Dining",
    slug: "food-dining",
    kind: "expense" as const,
    color: "#f97316",
    description: "Restaurants and food delivery",
  },
  {
    name: "Shopping",
    slug: "shopping",
    kind: "expense" as const,
    color: "#ec4899",
    description: "Retail purchases",
  },
];

describe("Phase 3 Dashboard, Analytics & Transactions (unit/component tests)", () => {
  // Currency endpoints added in Phase 4E; an empty breakdown keeps the single-currency view.
  beforeEach(() => {
    vi.spyOn(analyticsService, "fetchCurrencySummaries").mockResolvedValue({
      transfers_excluded: true,
      currency_summaries: [],
    });
    vi.spyOn(analyticsService, "fetchCurrencyTrends").mockResolvedValue({
      granularity: "monthly",
      transfers_excluded: true,
      series: [],
    });
    vi.spyOn(currencyService, "fetchCurrencies").mockResolvedValue([]);
  });

  it("renders dashboard summary cards and responds to date filter", async () => {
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
    const overviewSpy = vi.spyOn(analyticsService, "fetchAnalyticsOverview").mockResolvedValue({
      currency: "INR",
      available_currencies: ["INR"],
      transfers_excluded: true,
      total_income: "50000.00",
      total_expenses: "12500.00",
      net_cash_flow: "37500.00",
      total_transactions: 10,
      all_transactions_count: 11,
      excluded_transfer_count: 1,
      excluded_transfer_amount: "5000.00",
      average_transaction_value: "6250.00",
      largest_debit: "4500.00",
      largest_credit: "50000.00",
    });
    vi.spyOn(analyticsService, "fetchMonthlyAnalytics").mockResolvedValue({
      currency: "INR",
      transfers_excluded: true,
      months: [
        {
          month: "2026-01",
          income: "50000.00",
          expenses: "12500.00",
          net_cash_flow: "37500.00",
          transaction_count: 10,
        },
      ],
    });
    vi.spyOn(analyticsService, "fetchCategoryAnalytics").mockResolvedValue({
      currency: "INR",
      total_expenses: "12500.00",
      transfers_excluded: true,
      income_categories_excluded: true,
      categories: [
        {
          category: "Food & Dining",
          color: "#f97316",
          total_amount: "12500.00",
          transaction_count: 10,
          percentage: "100.00",
        },
      ],
    });
    vi.spyOn(analyticsService, "fetchIncomeAnalytics").mockResolvedValue({
      currency: "INR",
      transfers_excluded: true,
      total_income: "50000.00",
      income_transaction_count: 1,
      categories: [
        {
          category: "Salary & Income",
          color: "#10b981",
          total_amount: "50000.00",
          transaction_count: 1,
          percentage: "100.00",
        },
      ],
      monthly: [{ month: "2026-01", income: "50000.00", transaction_count: 1 }],
    });

    renderWithProviders(<DashboardPage />);

    await waitFor(() => {
      expect(screen.getByText("Total Income")).toBeInTheDocument();
      expect(screen.getByText("Total Expenses")).toBeInTheDocument();
      expect(screen.getByText("Net Cash Flow")).toBeInTheDocument();
      expect(screen.getByText("1 transfer(s) excluded")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("From"), { target: { value: "2026-01-01" } });
    await waitFor(() => {
      expect(overviewSpy).toHaveBeenCalledWith(
        expect.objectContaining({ start_date: "2026-01-01" }),
      );
    });
  });

  it("renders dashboard empty state when no transactions exist", async () => {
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

    renderWithProviders(<DashboardPage />);

    await waitFor(() => {
      expect(screen.getByText("No financial data yet")).toBeInTheDocument();
    });
  });

  it("renders Analytics page insights and handles API error cleanly", async () => {
    vi.spyOn(statementService, "fetchStatements").mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 50,
      total_pages: 0,
    });
    vi.spyOn(analyticsService, "fetchAnalyticsOverview").mockRejectedValue(
      new Error("Backend unavailable"),
    );
    vi.spyOn(analyticsService, "fetchMonthlyAnalytics").mockRejectedValue(
      new Error("Backend unavailable"),
    );
    vi.spyOn(analyticsService, "fetchCategoryAnalytics").mockRejectedValue(
      new Error("Backend unavailable"),
    );
    vi.spyOn(analyticsService, "fetchIncomeAnalytics").mockRejectedValue(
      new Error("Backend unavailable"),
    );
    vi.spyOn(analyticsService, "fetchSpendingInsights").mockRejectedValue(
      new Error("Backend unavailable"),
    );

    renderWithProviders(<AnalyticsPage />, "/analytics");

    await waitFor(
      () => {
        expect(screen.getByText("Unable to load analytics")).toBeInTheDocument();
      },
      { timeout: 4000 },
    );
  });

  it("renders Analytics page metrics, insights, and category breakdown tables", async () => {
    vi.spyOn(statementService, "fetchStatements").mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 50,
      total_pages: 0,
    });
    vi.spyOn(analyticsService, "fetchAnalyticsOverview").mockResolvedValue({
      currency: "INR",
      available_currencies: ["INR"],
      transfers_excluded: true,
      total_income: "50000.00",
      total_expenses: "12000.00",
      net_cash_flow: "38000.00",
      total_transactions: 5,
      all_transactions_count: 5,
      excluded_transfer_count: 0,
      excluded_transfer_amount: "0.00",
      average_transaction_value: "12400.00",
      largest_debit: "6000.00",
      largest_credit: "50000.00",
    });
    vi.spyOn(analyticsService, "fetchMonthlyAnalytics").mockResolvedValue({
      currency: "INR",
      transfers_excluded: true,
      months: [
        {
          month: "2026-01",
          income: "50000.00",
          expenses: "12000.00",
          net_cash_flow: "38000.00",
          transaction_count: 5,
        },
      ],
    });
    vi.spyOn(analyticsService, "fetchCategoryAnalytics").mockResolvedValue({
      currency: "INR",
      total_expenses: "12000.00",
      transfers_excluded: true,
      income_categories_excluded: true,
      categories: [
        {
          category: "Rent & Housing",
          color: "#d97706",
          total_amount: "12000.00",
          transaction_count: 1,
          percentage: "100.00",
        },
      ],
    });
    vi.spyOn(analyticsService, "fetchIncomeAnalytics").mockResolvedValue({
      currency: "INR",
      transfers_excluded: true,
      total_income: "50000.00",
      income_transaction_count: 1,
      categories: [
        {
          category: "Salary & Income",
          color: "#10b981",
          total_amount: "50000.00",
          transaction_count: 1,
          percentage: "100.00",
        },
      ],
      monthly: [{ month: "2026-01", income: "50000.00", transaction_count: 1 }],
    });
    vi.spyOn(analyticsService, "fetchSpendingInsights").mockResolvedValue({
      currency: "INR",
      has_sufficient_history: false,
      highest_spending_category: "Rent & Housing",
      highest_spending_category_amount: "12000.00",
      highest_expense_month: "2026-01",
      highest_expense_month_amount: "12000.00",
      average_monthly_expenses: "12000.00",
      top_category_increase: null,
      insights: [
        {
          code: "highest_spending_category",
          title: "Highest spending category",
          description: "Rent & Housing accounts for 100.00% (INR 12000.00) of categorized expenses.",
        },
      ],
    });

    renderWithProviders(<AnalyticsPage />, "/analytics");

    await waitFor(() => {
      expect(screen.getByText("Deterministic Insights")).toBeInTheDocument();
      expect(screen.getByText("Highest spending category")).toBeInTheDocument();
      expect(screen.getByText("Rent & Housing")).toBeInTheDocument();
      expect(screen.getByText("Salary & Income")).toBeInTheDocument();
    });
  });

  it("supports search, category filter, and manual category editing on TransactionsPage", async () => {
    vi.spyOn(statementService, "fetchStatements").mockResolvedValue({
      items: [
        {
          id: "stmt-1",
          original_filename: "jan.csv",
          file_type: "csv",
          file_size: 1024,
          status: "completed",
          total_transactions: 1,
          warnings_count: 0,
          validation_warnings: [],
          extraction_error: null,
          created_at: "2026-01-15T10:00:00Z",
          updated_at: "2026-01-15T10:00:00Z",
        },
      ],
      total: 1,
      page: 1,
      page_size: 50,
      total_pages: 1,
    });
    vi.spyOn(categoryService, "fetchCategories").mockResolvedValue(SAMPLE_CATEGORIES);
    const searchSpy = vi.spyOn(categoryService, "searchTransactions").mockResolvedValue({
      items: [
        {
          id: "tx-1",
          statement_id: "stmt-1",
          row_index: 1,
          transaction_date: "2026-01-15",
          description: "SWIGGY ORDER",
          reference_number: "REF1",
          debit: "500.00",
          credit: null,
          amount: "500.00",
          transaction_type: "debit",
          balance: "9500.00",
          currency: "INR",
          category: "Food & Dining",
          categorization_method: "rule",
          categorization_confidence: "0.920",
          is_category_confirmed: false,
          is_duplicate: false,
          created_at: "2026-01-15T10:00:00Z",
        },
      ],
      total: 1,
      page: 1,
      page_size: 25,
      total_pages: 1,
    });
    const updateSpy = vi
      .spyOn(categoryService, "updateTransactionCategory")
      .mockResolvedValue({
        id: "tx-1",
        statement_id: "stmt-1",
        row_index: 1,
        transaction_date: "2026-01-15",
        description: "SWIGGY ORDER",
        reference_number: "REF1",
        debit: "500.00",
        credit: null,
        amount: "500.00",
        transaction_type: "debit",
        balance: "9500.00",
        currency: "INR",
        category: "Shopping",
        categorization_method: "manual",
        categorization_confidence: "1.000",
        is_category_confirmed: true,
        is_duplicate: false,
        created_at: "2026-01-15T10:00:00Z",
      });

    renderWithProviders(<TransactionsPage />, "/transactions");

    await waitFor(() => {
      expect(screen.getByText("SWIGGY ORDER")).toBeInTheDocument();
    });

    // Category filter triggers filtered query
    fireEvent.change(screen.getByLabelText("Category"), {
      target: { value: "Food & Dining" },
    });
    await waitFor(() => {
      expect(searchSpy).toHaveBeenCalledWith(
        expect.objectContaining({ category: "Food & Dining" }),
      );
    });

    // Search triggers debounced query
    fireEvent.change(screen.getByLabelText(/search description/i), {
      target: { value: "SWIGGY" },
    });
    await waitFor(
      () => {
        expect(searchSpy).toHaveBeenCalledWith(expect.objectContaining({ search: "SWIGGY" }));
      },
      { timeout: 1000 },
    );

    // Inline manual category edit & confirm
    fireEvent.click(screen.getByTitle("Click to edit category"));
    fireEvent.change(screen.getByLabelText("Select category for SWIGGY ORDER"), {
      target: { value: "Shopping" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalled();
      expect(updateSpy.mock.calls[0][0]).toEqual({
        transactionId: "tx-1",
        category: "Shopping",
        confirmed: true,
      });
      expect(screen.getByText(/category updated to "Shopping"/i)).toBeInTheDocument();
    });
  });
});
