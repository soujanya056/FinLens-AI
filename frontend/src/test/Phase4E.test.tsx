import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { AxiosError, AxiosHeaders } from "axios";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { CurrencyConfirmation } from "../components/CurrencyConfirmation";
import { AnalyticsPage } from "../pages/AnalyticsPage";
import { DashboardPage } from "../pages/DashboardPage";
import { TransactionsPage } from "../pages/TransactionsPage";
import * as analyticsService from "../services/analyticsService";
import * as categoryService from "../services/categoryService";
import * as currencyService from "../services/currencyService";
import * as healthService from "../services/healthService";
import * as statementService from "../services/statementService";
import type { CurrencyInfo, CurrencySummary } from "../types/currency";
import { formatCurrency } from "../utils/currency";

const info = (code: string, supported = true): CurrencyInfo => ({
  code,
  symbol: "",
  name: code === "XXX" ? "Unknown" : `${code} name`,
  locale: "en-US",
  decimal_places: code === "JPY" ? 0 : 2,
  supported,
  is_known: supported,
});
const REGISTRY = [info("INR"), info("USD"), info("JPY"), info("XXX", false)];

const summary = (currency: string, credit: string, debit: string): CurrencySummary => ({
  currency,
  symbol: "",
  name: `${currency} name`,
  decimal_places: currency === "JPY" ? 0 : 2,
  is_known: currency !== "XXX",
  total_credit: credit,
  total_debit: debit,
  net_amount: credit,
  debit_count: 1,
  credit_count: 1,
  transaction_count: 2,
  all_transactions_count: 3,
  excluded_transfer_count: 1,
  excluded_transfer_amount: "10.00",
});

const MIXED = [
  summary("INR", "25000.00", "100.00"),
  summary("JPY", "5000", "200"),
  summary("USD", "300.00", "20.00"),
  summary("XXX", "42.00", "1.00"),
];

const overview = (currency: string) => ({
  currency,
  available_currencies: [currency],
  transfers_excluded: true,
  total_income: "300.00",
  total_expenses: "20.00",
  net_cash_flow: "280.00",
  total_transactions: 2,
  all_transactions_count: 2,
  excluded_transfer_count: 0,
  excluded_transfer_amount: "0.00",
  average_transaction_value: "160.00",
  largest_debit: "20.00",
  largest_credit: "300.00",
});

function renderWithProviders(ui: React.ReactElement) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}

function mockSummaries(rows: CurrencySummary[]) {
  return vi.spyOn(analyticsService, "fetchCurrencySummaries").mockResolvedValue({
    transfers_excluded: true,
    currency_summaries: rows,
  });
}

let overviewSpy: ReturnType<typeof vi.fn>;

beforeEach(() => {
  vi.spyOn(currencyService, "fetchCurrencies").mockResolvedValue(REGISTRY);
  vi.spyOn(healthService, "fetchApiHealth").mockRejectedValue(new Error("n/a"));
  vi.spyOn(healthService, "fetchDatabaseHealth").mockRejectedValue(new Error("n/a"));
  overviewSpy = vi.fn(async (params?: { currency?: string }) =>
    overview(params?.currency ?? "XXX"),
  );
  vi.spyOn(analyticsService, "fetchAnalyticsOverview").mockImplementation(
    overviewSpy as unknown as typeof analyticsService.fetchAnalyticsOverview,
  );
  vi.spyOn(analyticsService, "fetchMonthlyAnalytics").mockResolvedValue({
    currency: "USD",
    transfers_excluded: true,
    months: [],
  });
  vi.spyOn(analyticsService, "fetchCategoryAnalytics").mockResolvedValue({
    currency: "USD",
    total_expenses: "20.00",
    transfers_excluded: true,
    income_categories_excluded: true,
    categories: [],
  });
  vi.spyOn(analyticsService, "fetchIncomeAnalytics").mockResolvedValue({
    currency: "USD",
    transfers_excluded: true,
    total_income: "300.00",
    income_transaction_count: 1,
    categories: [],
    monthly: [],
  });
  vi.spyOn(analyticsService, "fetchSpendingInsights").mockResolvedValue({
    currency: "USD",
    has_sufficient_history: false,
    highest_spending_category: null,
    highest_spending_category_amount: null,
    highest_expense_month: null,
    highest_expense_month_amount: null,
    average_monthly_expenses: null,
    top_category_increase: null,
    insights: [],
  });
  vi.spyOn(analyticsService, "fetchMonthlyByCurrency").mockResolvedValue({
    transfers_excluded: true,
    series: MIXED.map((s) => ({ ...s, months: [] })),
  });
  vi.spyOn(analyticsService, "fetchCategoriesByCurrency").mockResolvedValue({
    transfers_excluded: true,
    income_categories_excluded_from_expenses: true,
    currency_groups: [
      {
        ...MIXED[2],
        total_expenses: "20.00",
        total_income: "300.00",
        categories: [
          {
            category: "Shopping",
            color: "#000000",
            kind: "expense",
            total_debit: "20.00",
            total_credit: "0.00",
            transaction_count: 1,
            excluded_from_totals: false,
            percentage: "100.00",
          },
        ],
      },
    ],
  });
  vi.spyOn(analyticsService, "fetchCurrencyTrends").mockImplementation(async (granularity) => ({
    granularity,
    transfers_excluded: true,
    series: [{ ...MIXED[2], points: [{ ...MIXED[2], period: "2026-03-05" }] }],
  }));
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("formatCurrency", () => {
  it("formats each currency without assuming INR", () => {
    expect(formatCurrency("125000.50", "INR")).toBe("₹1,25,000.50");
    expect(formatCurrency("300.00", "USD")).toBe("$300.00");
    expect(formatCurrency("150.00", "EUR")).toBe("€150.00");
    expect(formatCurrency("5.00", "GBP")).toBe("£5.00");
    expect(formatCurrency("5000", "JPY")).toBe("¥5,000");
    expect(formatCurrency("42.00", "XXX")).toBe("42.00 (unknown currency)");
    expect(formatCurrency("42.00")).toBe("42.00 (unknown currency)");
  });

  it("handles missing or invalid values and keeps large amounts exact", () => {
    expect(formatCurrency(null, "USD")).toBe("—");
    expect(formatCurrency("abc", "USD")).toBe("—");
    expect(formatCurrency("12.3x", "USD")).toBe("—");
    expect(formatCurrency("9007199254740993.01", "USD")).toBe("$9,007,199,254,740,993.01");
  });
});

describe("Dashboard with several currencies", () => {
  it("shows each currency separately and never calls single-currency totals", async () => {
    mockSummaries(MIXED);
    renderWithProviders(<DashboardPage />);

    const usd = await screen.findByRole("article", { name: "USD totals" });
    expect(within(usd).getAllByText("$300.00").length).toBeGreaterThan(0);
    expect(screen.getByRole("article", { name: "Unknown currency totals" })).toHaveTextContent(
      "42.00 (unknown currency)",
    );
    expect(screen.getByRole("article", { name: "JPY totals" })).toHaveTextContent("¥5,000");
    expect(screen.queryByText("Total Income")).not.toBeInTheDocument();
    expect(
      await screen.findByRole("heading", { name: "Monthly Credits vs Debits — INR" }),
    ).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Categories — USD" })).toBeInTheDocument();
    expect(overviewSpy).not.toHaveBeenCalled();
  });

  it("switches to the single-currency view when a currency is selected", async () => {
    mockSummaries(MIXED);
    renderWithProviders(<DashboardPage />);
    await screen.findByRole("article", { name: "USD totals" });
    await screen.findByRole("option", { name: "Unknown currency" });

    fireEvent.change(screen.getByLabelText("Currency"), { target: { value: "USD" } });

    expect(await screen.findByText("Total Income")).toBeInTheDocument();
    expect(overviewSpy).toHaveBeenCalledWith(expect.objectContaining({ currency: "USD" }));
    expect(screen.getByText("$280.00")).toBeInTheDocument();
  });

  it("shows an empty state for a selected currency with no data", async () => {
    mockSummaries([summary("INR", "1.00", "1.00")]);
    renderWithProviders(<DashboardPage />);
    await screen.findByText("Total Income");
    await screen.findByRole("option", { name: /^USD/ });

    fireEvent.change(screen.getByLabelText("Currency"), { target: { value: "USD" } });

    expect(await screen.findByText("No USD transactions")).toBeInTheDocument();
  });
});

describe("Analytics trends", () => {
  it("requests daily trends when the toggle changes", async () => {
    mockSummaries(MIXED);
    vi.spyOn(statementService, "fetchStatements").mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 50,
      total_pages: 0,
    });
    renderWithProviders(<AnalyticsPage />);

    expect(await screen.findByRole("heading", { name: "Monthly trend — USD" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "daily" }));
    expect(await screen.findByRole("heading", { name: "Daily trend — USD" })).toBeInTheDocument();
    expect(analyticsService.fetchCurrencyTrends).toHaveBeenCalledWith("daily", expect.anything());
  });
});

describe("Transactions currency filter", () => {
  it("passes the selected currency to the transaction search", async () => {
    vi.spyOn(statementService, "fetchStatements").mockResolvedValue({
      items: [
        {
          id: "stmt-1",
          original_filename: "a.csv",
          file_type: "csv",
          file_size: 1,
          status: "completed",
          total_transactions: 0,
          warnings_count: 0,
          validation_warnings: [],
          extraction_error: null,
          created_at: "",
          updated_at: "",
        },
      ],
      total: 1,
      page: 1,
      page_size: 50,
      total_pages: 1,
    });
    vi.spyOn(categoryService, "fetchCategories").mockResolvedValue([]);
    const search = vi.spyOn(categoryService, "searchTransactions").mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 25,
      total_pages: 0,
    });
    renderWithProviders(<TransactionsPage />);
    await screen.findByRole("option", { name: /^USD/ });

    fireEvent.change(screen.getByLabelText("Currency"), { target: { value: "USD" } });

    await waitFor(() =>
      expect(search).toHaveBeenCalledWith(expect.objectContaining({ currency: "USD" })),
    );
  });
});

describe("CurrencyConfirmation", () => {
  const unknown = {
    currency: "XXX",
    currency_status: "uncertain" as const,
    currency_source: "ambiguous_symbol",
    currency_confidence: "0.500",
    is_currency_confirmed: false,
  };

  it("preselects nothing, offers supported currencies only, and saves the choice", async () => {
    const save = vi.spyOn(currencyService, "updateStatementCurrency").mockResolvedValue({
      ...unknown,
      currency: "USD",
    } as never);
    renderWithProviders(
      <CurrencyConfirmation statementId="s1" filename="a.pdf" meta={unknown} />,
    );
    await screen.findByRole("option", { name: /^USD/ });
    const select = screen.getByLabelText("Confirm or correct currency");

    expect(select).toHaveValue("");
    expect(screen.getByText("Needs confirmation")).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "Unknown currency" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Confirm currency" })).toBeDisabled();

    fireEvent.change(select, { target: { value: "USD" } });
    fireEvent.click(screen.getByRole("button", { name: "Confirm currency" }));

    expect(await screen.findByRole("status")).toHaveTextContent("Currency saved as USD.");
    expect(save.mock.calls[0][0]).toEqual({ statementId: "s1", currency: "USD" });
  });

  it("shows the message from a 422 validation error", async () => {
    const config = { headers: new AxiosHeaders() };
    vi.spyOn(currencyService, "updateStatementCurrency").mockRejectedValue(
      new AxiosError("bad", "422", config, null, {
        status: 422,
        statusText: "",
        headers: {},
        config,
        data: { detail: [{ msg: "Value error, Unsupported currency code" }] },
      }),
    );
    renderWithProviders(
      <CurrencyConfirmation statementId="s1" filename="a.pdf" meta={unknown} />,
    );
    await screen.findByRole("option", { name: /^USD/ });
    fireEvent.change(screen.getByLabelText("Confirm or correct currency"), {
      target: { value: "USD" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Confirm currency" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Unsupported currency code");
  });
});
