import {
  ArrowDownRight,
  ArrowUpRight,
  BarChart3,
  Database,
  FileUp,
  ListOrdered,
  Server,
  TrendingUp,
} from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import {
  CategoryExpenseDonutChart,
  IncomeCategoryBarChart,
  MonthlyCashFlowChart,
  MonthlyIncomeExpenseChart,
} from "../components/AnalyticsCharts";
import {
  CategoriesByCurrency,
  CurrencySummaryCards,
  MonthlyByCurrency,
} from "../components/CurrencyAnalytics";
import { CurrencySelect } from "../components/CurrencySelect";
import { DateRangeFilter } from "../components/DateRangeFilter";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingState } from "../components/LoadingState";
import { StatusBadge } from "../components/StatusBadge";
import {
  useAnalyticsOverview,
  useCategoriesByCurrency,
  useCategoryAnalytics,
  useIncomeAnalytics,
  useMonthlyAnalytics,
  useMonthlyByCurrency,
} from "../hooks/useAnalytics";
import { useCurrencyScope } from "../hooks/useCurrencyScope";
import { useApiHealth, useDatabaseHealth } from "../hooks/useHealth";
import type { HealthCheckState } from "../types/health";
import { currencyLabel, formatCurrency } from "../utils/currency";

export function DashboardPage() {
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");

  const filterParams = {
    start_date: startDate || undefined,
    end_date: endDate || undefined,
  };

  const apiHealth = useApiHealth();
  const dbHealth = useDatabaseHealth();
  const scope = useCurrencyScope(filterParams);
  const { scopedFilters, singleEnabled, isMixed } = scope;
  const overviewQuery = useAnalyticsOverview(scopedFilters, singleEnabled);
  const monthlyQuery = useMonthlyAnalytics(scopedFilters, singleEnabled);
  const categoryQuery = useCategoryAnalytics(scopedFilters, singleEnabled);
  const incomeQuery = useIncomeAnalytics(scopedFilters, singleEnabled);
  const monthlyGroupedQuery = useMonthlyByCurrency(filterParams, isMixed);
  const categoriesGroupedQuery = useCategoriesByCurrency(filterParams, isMixed);

  let apiState: HealthCheckState = "loading";
  if (apiHealth.isSuccess && apiHealth.data.status === "healthy") {
    apiState = "healthy";
  } else if (apiHealth.isError) {
    apiState = "unhealthy";
  }

  let dbState: HealthCheckState = "loading";
  if (dbHealth.isSuccess && dbHealth.data.database === "connected") {
    dbState = "healthy";
  } else if (dbHealth.isSuccess && dbHealth.data.database === "unavailable") {
    dbState = "unhealthy";
  } else if (dbHealth.isError) {
    dbState = "unhealthy";
  }

  const overview = overviewQuery.data;
  const currency = overview?.currency ?? (scope.activeCurrency || "XXX");
  const hasTransactions = (overview?.all_transactions_count ?? 0) > 0;
  const netValue = overview ? Number.parseFloat(overview.net_cash_flow) : 0;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <span className="inline-flex items-center rounded-full border border-sky-200 bg-sky-50 px-2.5 py-0.5 text-xs font-medium text-sky-700">
              Phase 3 — Financial Analytics
            </span>
            <h2 className="mt-2.5 text-2xl font-semibold tracking-tight text-slate-900">
              Welcome to FinLens AI
            </h2>
            <p className="mt-1 max-w-2xl text-sm text-slate-600">
              Deterministic Decimal cash flow summaries, categorized spending breakdowns, and live
              system connectivity backed by PostgreSQL.
            </p>
          </div>
          <div className="flex flex-wrap items-end gap-3 lg:shrink-0">
          <DateRangeFilter
            startDate={startDate}
            endDate={endDate}
            onStartDateChange={setStartDate}
            onEndDateChange={setEndDate}
            onClear={() => {
              setStartDate("");
              setEndDate("");
            }}
            onRefresh={scope.refresh}
            isRefreshing={scope.isRefreshing}
          />
          <CurrencySelect
            id="dashboard-currency-filter"
            label="Currency"
            emptyLabel="All currencies"
            value={scope.selected}
            onChange={scope.setSelected}
          />
          </div>
        </div>
      </section>

      <section aria-label="System health status" className="grid gap-4 md:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 bg-slate-50 text-slate-700">
                <Server className="h-4 w-4" aria-hidden="true" />
              </div>
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Backend API</h3>
                <p className="text-[11px] text-slate-500">GET /api/v1/health</p>
              </div>
            </div>
            <StatusBadge
              state={apiState}
              label={
                apiState === "healthy"
                  ? "Connected"
                  : apiState === "unhealthy"
                    ? "Unreachable"
                    : "Checking..."
              }
            />
          </div>
          {apiHealth.isError ? (
            <div className="mt-3">
              <ErrorState
                title="Unable to reach the backend API"
                description="Confirm FastAPI is running on the URL configured by VITE_API_BASE_URL."
                onRetry={() => void apiHealth.refetch()}
              />
            </div>
          ) : null}
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 bg-slate-50 text-slate-700">
                <Database className="h-4 w-4" aria-hidden="true" />
              </div>
              <div>
                <h3 className="text-sm font-semibold text-slate-900">PostgreSQL Database</h3>
                <p className="text-[11px] text-slate-500">
                  {dbState === "healthy"
                    ? "PostgreSQL (SQLAlchemy 2.x + Psycopg 3)"
                    : "GET /api/v1/health/db"}
                </p>
              </div>
            </div>
            <StatusBadge
              state={dbState}
              label={
                dbState === "healthy"
                  ? "Connected"
                  : dbState === "unhealthy"
                    ? "Unavailable"
                    : "Checking..."
              }
            />
          </div>
          {dbHealth.data?.database === "unavailable" ? (
            <div className="mt-3">
              <ErrorState
                title="PostgreSQL is currently unavailable"
                description="Start PostgreSQL via docker compose up -d db and verify DATABASE_URL in .env."
                onRetry={() => void dbHealth.refetch()}
              />
            </div>
          ) : null}
        </div>
      </section>

      {scope.summariesQuery.isError ? (
        <ErrorState
          title="Currency breakdown unavailable"
          description="Totals by currency could not be loaded."
          onRetry={() => void scope.summariesQuery.refetch()}
        />
      ) : null}

      {scope.summariesQuery.isLoading || (singleEnabled && overviewQuery.isLoading) ? (
        <LoadingState message="Loading financial summary..." />
      ) : scope.isSelectionEmpty ? (
        <EmptyState
          icon={BarChart3}
          title={`No ${currencyLabel(scope.selected)} transactions`}
          description="Choose another currency or widen the date range."
        />
      ) : isMixed ? (
        <>
          <p className="text-xs text-slate-600">
            Several currencies are present. Each is totalled separately; amounts are never added
            together or converted.
          </p>
          <CurrencySummaryCards summaries={scope.summaries} />
          {monthlyGroupedQuery.isLoading ? (
            <LoadingState message="Loading monthly totals..." />
          ) : monthlyGroupedQuery.isError ? (
            <ErrorState title="Could not load monthly totals" description="Try refreshing." />
          ) : (
            <MonthlyByCurrency series={monthlyGroupedQuery.data?.series ?? []} />
          )}
          {categoriesGroupedQuery.isLoading ? (
            <LoadingState message="Loading categories..." />
          ) : categoriesGroupedQuery.isError ? (
            <ErrorState title="Could not load categories" description="Try refreshing." />
          ) : (
            <CategoriesByCurrency groups={categoriesGroupedQuery.data?.currency_groups ?? []} />
          )}
          <div className="flex flex-wrap justify-end gap-3">
            <Link
              to="/transactions"
              className="rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Review Transactions
            </Link>
            <Link
              to="/analytics"
              className="rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800"
            >
              Open Detailed Analytics
            </Link>
          </div>
        </>
      ) : overviewQuery.isError ? (
        <ErrorState
          title="Unable to load financial summary"
          description="Verify the backend API is running and check the selected date range."
          onRetry={scope.refresh}
        />
      ) : !hasTransactions ? (
        <section className="space-y-4">
          <EmptyState
            icon={BarChart3}
            title="No financial data yet"
            description="Upload a bank statement in PDF, CSV, XLSX, or XLS format to view income, expenses, cash flow trends, and category breakdowns."
          />
          <div className="flex justify-center">
            <Link
              to="/upload"
              className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
            >
              <FileUp className="h-4 w-4" aria-hidden="true" />
              Upload Statements
            </Link>
          </div>
        </section>
      ) : (
        <>
          <section
            aria-label="Financial summary cards"
            className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4"
          >
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
              <div className="flex items-center justify-between">
                <p className="text-xs font-medium text-slate-500">Total Income</p>
                <ArrowUpRight className="h-4 w-4 text-emerald-600" aria-hidden="true" />
              </div>
              <p className="mt-2 text-2xl font-semibold tabular-nums text-emerald-700">
                {formatCurrency(overview?.total_income, currency)}
              </p>
              <p className="mt-1 text-[11px] text-slate-500">Excludes internal transfers</p>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
              <div className="flex items-center justify-between">
                <p className="text-xs font-medium text-slate-500">Total Expenses</p>
                <ArrowDownRight className="h-4 w-4 text-rose-600" aria-hidden="true" />
              </div>
              <p className="mt-2 text-2xl font-semibold tabular-nums text-rose-700">
                {formatCurrency(overview?.total_expenses, currency)}
              </p>
              <p className="mt-1 text-[11px] text-slate-500">Excludes internal transfers</p>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
              <div className="flex items-center justify-between">
                <p className="text-xs font-medium text-slate-500">Net Cash Flow</p>
                <TrendingUp className="h-4 w-4 text-sky-600" aria-hidden="true" />
              </div>
              <p
                className={`mt-2 text-2xl font-semibold tabular-nums ${
                  netValue >= 0 ? "text-slate-900" : "text-rose-700"
                }`}
              >
                {formatCurrency(overview?.net_cash_flow, currency)}
              </p>
              <p className="mt-1 text-[11px] text-slate-500">Income minus expenses</p>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
              <div className="flex items-center justify-between">
                <p className="text-xs font-medium text-slate-500">Transaction Count</p>
                <ListOrdered className="h-4 w-4 text-slate-500" aria-hidden="true" />
              </div>
              <p className="mt-2 text-2xl font-semibold tabular-nums text-slate-900">
                {overview?.total_transactions ?? 0}
              </p>
              <p className="mt-1 text-[11px] text-slate-500">
                {overview?.excluded_transfer_count
                  ? `${overview.excluded_transfer_count} transfer(s) excluded`
                  : `${overview?.all_transactions_count ?? 0} total recorded`}
              </p>
            </div>
          </section>

          <section aria-label="Financial charts" className="grid gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
              <h3 className="text-sm font-semibold text-slate-900">
                Monthly Income vs Expenses
              </h3>
              <p className="mb-4 text-xs text-slate-500">
                Grouped totals excluding internal transfers
              </p>
              {monthlyQuery.isLoading ? (
                <LoadingState message="Loading monthly trend..." />
              ) : monthlyQuery.isError ? (
                <ErrorState
                  title="Could not load monthly chart"
                  description="Try refreshing the dashboard."
                />
              ) : (
                <MonthlyIncomeExpenseChart
                  months={monthlyQuery.data?.months ?? []}
                  currency={currency}
                />
              )}
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
              <h3 className="text-sm font-semibold text-slate-900">
                Category-wise Expense Breakdown
              </h3>
              <p className="mb-4 text-xs text-slate-500">
                Excludes income and transfer categories
              </p>
              {categoryQuery.isLoading ? (
                <LoadingState message="Loading expense breakdown..." />
              ) : categoryQuery.isError ? (
                <ErrorState
                  title="Could not load expense categories"
                  description="Try refreshing the dashboard."
                />
              ) : (
                <CategoryExpenseDonutChart
                  categories={categoryQuery.data?.categories ?? []}
                  currency={currency}
                />
              )}
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
              <h3 className="text-sm font-semibold text-slate-900">Monthly Net Cash Flow</h3>
              <p className="mb-4 text-xs text-slate-500">Income minus expenses per month</p>
              {monthlyQuery.isLoading ? (
                <LoadingState message="Loading cash flow chart..." />
              ) : monthlyQuery.isError ? (
                <ErrorState
                  title="Could not load cash flow chart"
                  description="Try refreshing the dashboard."
                />
              ) : (
                <MonthlyCashFlowChart
                  months={monthlyQuery.data?.months ?? []}
                  currency={currency}
                />
              )}
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
              <h3 className="text-sm font-semibold text-slate-900">Income by Category</h3>
              <p className="mb-4 text-xs text-slate-500">
                Credit inflows grouped by category (transfers excluded)
              </p>
              {incomeQuery.isLoading ? (
                <LoadingState message="Loading income breakdown..." />
              ) : incomeQuery.isError ? (
                <ErrorState
                  title="Could not load income chart"
                  description="Try refreshing the dashboard."
                />
              ) : (
                <IncomeCategoryBarChart
                  categories={incomeQuery.data?.categories ?? []}
                  currency={currency}
                />
              )}
            </div>
          </section>

          <div className="flex flex-wrap justify-end gap-3">
            <Link
              to="/transactions"
              className="rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Review Transactions
            </Link>
            <Link
              to="/analytics"
              className="rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800"
            >
              Open Detailed Analytics
            </Link>
          </div>
        </>
      )}
    </div>
  );
}
