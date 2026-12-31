import { BarChart3, FileUp, Lightbulb } from "lucide-react";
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
  CurrencyTrends,
  MonthlyByCurrency,
} from "../components/CurrencyAnalytics";
import { CurrencySelect } from "../components/CurrencySelect";
import { DateRangeFilter } from "../components/DateRangeFilter";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingState } from "../components/LoadingState";
import {
  useAnalyticsOverview,
  useCategoriesByCurrency,
  useCategoryAnalytics,
  useIncomeAnalytics,
  useMonthlyAnalytics,
  useMonthlyByCurrency,
  useSpendingInsights,
} from "../hooks/useAnalytics";
import { useCurrencyScope } from "../hooks/useCurrencyScope";
import { useStatements } from "../hooks/useStatements";
import { currencyLabel, formatCurrency } from "../utils/currency";

export function AnalyticsPage() {
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [statementId, setStatementId] = useState("");

  const filterParams = {
    start_date: startDate || undefined,
    end_date: endDate || undefined,
    statement_id: statementId || undefined,
  };

  const statementsQuery = useStatements(1, 50);
  const scope = useCurrencyScope(filterParams);
  const { scopedFilters, singleEnabled, isMixed } = scope;
  const overviewQuery = useAnalyticsOverview(scopedFilters, singleEnabled);
  const monthlyQuery = useMonthlyAnalytics(scopedFilters, singleEnabled);
  const categoryQuery = useCategoryAnalytics(scopedFilters, singleEnabled);
  const incomeQuery = useIncomeAnalytics(scopedFilters, singleEnabled);
  const insightsQuery = useSpendingInsights(scopedFilters, singleEnabled);
  const monthlyGroupedQuery = useMonthlyByCurrency(filterParams, isMixed);
  const categoriesGroupedQuery = useCategoriesByCurrency(filterParams, isMixed);

  const overview = overviewQuery.data;
  const currency = overview?.currency ?? (scope.activeCurrency || "XXX");
  const hasTransactions = (overview?.all_transactions_count ?? 0) > 0;
  const statements = (statementsQuery.data?.items ?? []).filter((s) => s.status !== "failed");

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <h2 className="text-xl font-semibold text-slate-900">Financial Analytics</h2>
            <p className="mt-1 text-sm text-slate-600">
              SQL-aggregated spending, income trends, and deterministic insights (transfers
              excluded from income and expense totals by default).
            </p>
          </div>
          <div className="flex flex-wrap items-end gap-3">
            <div>
              <label
                htmlFor="analytics-statement-filter"
                className="block text-[11px] font-medium text-slate-500"
              >
                Statement
              </label>
              <select
                id="analytics-statement-filter"
                value={statementId}
                onChange={(e) => setStatementId(e.target.value)}
                className="mt-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-slate-500 focus:outline-none"
              >
                <option value="">All statements</option>
                {statements.map((stmt) => (
                  <option key={stmt.id} value={stmt.id}>
                    {stmt.original_filename}
                  </option>
                ))}
              </select>
            </div>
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
              id="analytics-currency-filter"
              label="Currency"
              emptyLabel="All currencies"
              value={scope.selected}
              onChange={scope.setSelected}
            />
          </div>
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
        <LoadingState message="Computing analytics..." />
      ) : scope.isSelectionEmpty ? (
        <EmptyState
          icon={BarChart3}
          title={`No ${currencyLabel(scope.selected)} transactions`}
          description="Choose another currency or widen the date range."
        />
      ) : isMixed ? (
        <>
          <p className="text-xs text-slate-600">
            Several currencies are present. Each is shown separately. Select one currency to see
            averages, largest amounts, income breakdown and insights.
          </p>
          <CurrencySummaryCards summaries={scope.summaries} />
          <CurrencyTrends filters={filterParams} />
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
        </>
      ) : overviewQuery.isError ? (
        <ErrorState
          title="Unable to load analytics"
          description="Check that the backend API is running and that your date range is valid."
          onRetry={scope.refresh}
        />
      ) : !hasTransactions ? (
        <div className="space-y-4">
          <EmptyState
            icon={BarChart3}
            title="No transactions available for analytics"
            description="Upload a bank statement or clear active filters to inspect spending patterns and trends."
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
        </div>
      ) : (
        <>
          <section
            aria-label="Key financial metrics"
            className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4"
          >
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <p className="text-xs text-slate-500">Avg. Transaction Value</p>
              <p className="mt-1 text-xl font-semibold tabular-nums text-slate-900">
                {formatCurrency(overview?.average_transaction_value, currency)}
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <p className="text-xs text-slate-500">Largest Debit</p>
              <p className="mt-1 text-xl font-semibold tabular-nums text-rose-700">
                {formatCurrency(overview?.largest_debit, currency)}
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <p className="text-xs text-slate-500">Largest Credit</p>
              <p className="mt-1 text-xl font-semibold tabular-nums text-emerald-700">
                {formatCurrency(overview?.largest_credit, currency)}
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
              <p className="text-xs text-slate-500">Excluded Transfers</p>
              <p className="mt-1 text-xl font-semibold tabular-nums text-slate-700">
                {formatCurrency(overview?.excluded_transfer_amount, currency)}
              </p>
              <p className="mt-0.5 text-[11px] text-slate-500">
                {overview?.excluded_transfer_count ?? 0} transfer(s)
              </p>
            </div>
          </section>

          <section aria-label="Spending insights" className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="flex items-center gap-2">
              <Lightbulb className="h-4 w-4 text-amber-600" aria-hidden="true" />
              <h3 className="text-sm font-semibold text-slate-900">Deterministic Insights</h3>
            </div>
            {insightsQuery.isLoading ? (
              <div className="mt-3">
                <LoadingState message="Generating insights from aggregates..." />
              </div>
            ) : insightsQuery.isError ? (
              <div className="mt-3">
                <ErrorState
                  title="Could not load insights"
                  description="Try refreshing analytics."
                />
              </div>
            ) : !insightsQuery.data || insightsQuery.data.insights.length === 0 ? (
              <p className="mt-3 text-xs text-slate-500">
                Not enough categorized expense data to produce deterministic insights yet.
              </p>
            ) : (
              <div className="mt-4 grid gap-3 md:grid-cols-2">
                {insightsQuery.data.insights.map((item) => (
                  <div
                    key={item.code}
                    className="rounded-lg border border-slate-200 bg-slate-50 p-3.5"
                  >
                    <p className="text-xs font-semibold text-slate-900">{item.title}</p>
                    <p className="mt-1 text-xs leading-relaxed text-slate-600">
                      {item.description}
                    </p>
                  </div>
                ))}
              </div>
            )}
            {insightsQuery.data && !insightsQuery.data.has_sufficient_history ? (
              <p className="mt-3 text-[11px] text-slate-500">
                Month-over-month trend comparisons appear once at least 2 months of expense history exist.
              </p>
            ) : null}
          </section>

          <CurrencyTrends filters={scopedFilters} />

          <section aria-label="Monthly and category charts" className="grid gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
              <h3 className="mb-3 text-sm font-semibold text-slate-900">
                Monthly Income vs Expenses
              </h3>
              <MonthlyIncomeExpenseChart
                months={monthlyQuery.data?.months ?? []}
                currency={currency}
              />
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
              <h3 className="mb-3 text-sm font-semibold text-slate-900">
                Monthly Net Cash Flow
              </h3>
              <MonthlyCashFlowChart
                months={monthlyQuery.data?.months ?? []}
                currency={currency}
              />
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
              <h3 className="mb-3 text-sm font-semibold text-slate-900">
                Spending by Category
              </h3>
              <CategoryExpenseDonutChart
                categories={categoryQuery.data?.categories ?? []}
                currency={currency}
              />
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
              <h3 className="mb-3 text-sm font-semibold text-slate-900">
                Income Category Breakdown
              </h3>
              <IncomeCategoryBarChart
                categories={incomeQuery.data?.categories ?? []}
                currency={currency}
              />
            </div>
          </section>

          <section aria-label="Category breakdown tables" className="grid gap-6 lg:grid-cols-2">
            <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
              <div className="border-b border-slate-200 px-5 py-3.5">
                <h3 className="text-sm font-semibold text-slate-900">Expense Categories</h3>
                <p className="text-xs text-slate-500">
                  Total categorized expenses:{" "}
                  {formatCurrency(categoryQuery.data?.total_expenses, currency)}
                </p>
              </div>
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-100 text-xs">
                  <thead className="bg-slate-50 text-left uppercase tracking-wide text-slate-500">
                    <tr>
                      <th className="px-4 py-2.5">Category</th>
                      <th className="px-4 py-2.5 text-right">Count</th>
                      <th className="px-4 py-2.5 text-right">Total</th>
                      <th className="px-4 py-2.5 text-right">Share</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {(categoryQuery.data?.categories ?? []).map((cat) => (
                      <tr key={cat.category}>
                        <td className="px-4 py-2.5 font-medium text-slate-900">
                          <span className="inline-flex items-center gap-2">
                            <span
                              className="h-2 w-2 rounded-full"
                              style={{ backgroundColor: cat.color }}
                            />
                            {cat.category}
                          </span>
                        </td>
                        <td className="px-4 py-2.5 text-right tabular-nums text-slate-600">
                          {cat.transaction_count}
                        </td>
                        <td className="px-4 py-2.5 text-right tabular-nums text-rose-700">
                          {formatCurrency(cat.total_amount, currency)}
                        </td>
                        <td className="px-4 py-2.5 text-right tabular-nums text-slate-600">
                          {cat.percentage}%
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
              <div className="border-b border-slate-200 px-5 py-3.5">
                <h3 className="text-sm font-semibold text-slate-900">Income Categories</h3>
                <p className="text-xs text-slate-500">
                  Total income: {formatCurrency(incomeQuery.data?.total_income, currency)} (
                  {incomeQuery.data?.income_transaction_count ?? 0} transactions)
                </p>
              </div>
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-100 text-xs">
                  <thead className="bg-slate-50 text-left uppercase tracking-wide text-slate-500">
                    <tr>
                      <th className="px-4 py-2.5">Category</th>
                      <th className="px-4 py-2.5 text-right">Count</th>
                      <th className="px-4 py-2.5 text-right">Total</th>
                      <th className="px-4 py-2.5 text-right">Share</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {(incomeQuery.data?.categories ?? []).map((cat) => (
                      <tr key={cat.category}>
                        <td className="px-4 py-2.5 font-medium text-slate-900">
                          <span className="inline-flex items-center gap-2">
                            <span
                              className="h-2 w-2 rounded-full"
                              style={{ backgroundColor: cat.color }}
                            />
                            {cat.category}
                          </span>
                        </td>
                        <td className="px-4 py-2.5 text-right tabular-nums text-slate-600">
                          {cat.transaction_count}
                        </td>
                        <td className="px-4 py-2.5 text-right tabular-nums text-emerald-700">
                          {formatCurrency(cat.total_amount, currency)}
                        </td>
                        <td className="px-4 py-2.5 text-right tabular-nums text-slate-600">
                          {cat.percentage}%
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
