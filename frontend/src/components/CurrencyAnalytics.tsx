import { BarChart3 } from "lucide-react";
import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { useCurrencyTrends } from "../hooks/useAnalytics";
import type { AnalyticsFilterParams } from "../types/analytics";
import type {
  CurrencyCategoryGroup,
  CurrencySummary,
  MonthlyByCurrencyResponse,
  TrendGranularity,
} from "../types/currency";
import { cn } from "../utils/cn";
import {
  currencyLabel,
  formatAxisValue,
  formatCurrency,
  formatPeriod,
  formatShortMonth,
} from "../utils/currency";
import { CategoryExpenseDonutChart } from "./AnalyticsCharts";
import { ErrorState } from "./ErrorState";
import { LoadingState } from "./LoadingState";

const CARD = "rounded-xl border border-slate-200 bg-white p-5 shadow-xs";
const AXIS_TICK = { fontSize: 12, fill: "#64748b" };
const TOOLTIP_STYLE = { borderRadius: "8px", borderColor: "#e2e8f0", fontSize: "12px" };

function chartValue(value: unknown, currency: string, decimals: number): string {
  return typeof value === "number"
    ? formatCurrency(value.toFixed(decimals), currency)
    : formatCurrency(null, currency);
}

function NoData({ message }: { message: string }) {
  return (
    <div className="flex h-40 flex-col items-center justify-center rounded-lg border border-dashed border-slate-200 bg-slate-50 px-4 text-center">
      <BarChart3 className="h-5 w-5 text-slate-400" aria-hidden="true" />
      <p className="mt-2 text-xs text-slate-500">{message}</p>
    </div>
  );
}

export function CurrencySummaryCards({ summaries }: { summaries: CurrencySummary[] }) {
  return (
    <section aria-label="Totals by currency" className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
      {summaries.map((s) => (
        <article key={s.currency} aria-label={`${currencyLabel(s.currency)} totals`} className={CARD}>
          <h3 className="text-sm font-semibold text-slate-900">
            {currencyLabel(s.currency)}
            {s.is_known ? <span className="ml-1.5 font-normal text-slate-500">{s.name}</span> : null}
          </h3>
          <dl className="mt-3 space-y-1.5 text-xs">
            {[
              ["Credits", s.total_credit, "text-emerald-700"],
              ["Debits", s.total_debit, "text-rose-700"],
              ["Net", s.net_amount, "text-slate-900"],
            ].map(([term, amount, tone]) => (
              <div key={term} className="flex items-baseline justify-between gap-3">
                <dt className="text-slate-500">{term}</dt>
                <dd className={cn("break-all text-right text-sm font-semibold tabular-nums", tone)}>
                  {formatCurrency(amount, s.currency)}
                </dd>
              </div>
            ))}
          </dl>
          <p className="mt-3 text-[11px] text-slate-500">
            {s.transaction_count} transaction(s): {s.credit_count} credit, {s.debit_count} debit
          </p>
          {s.excluded_transfer_count > 0 ? (
            <p className="text-[11px] text-slate-500">
              {s.excluded_transfer_count} internal transfer(s) excluded (
              {formatCurrency(s.excluded_transfer_amount, s.currency)})
            </p>
          ) : null}
        </article>
      ))}
    </section>
  );
}

export function MonthlyByCurrency({ series }: { series: MonthlyByCurrencyResponse["series"] }) {
  if (series.length === 0) return <NoData message="No monthly data for the selected range." />;
  return (
    <section aria-label="Monthly totals by currency" className="grid gap-6 lg:grid-cols-2">
      {series.map((s) => (
        <div key={s.currency} className={CARD}>
          <h3 className="mb-3 text-sm font-semibold text-slate-900">
            Monthly Credits vs Debits — {currencyLabel(s.currency)}
          </h3>
          {s.months.length === 0 ? (
            <NoData message="No monthly data for this currency." />
          ) : (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={s.months.map((m) => ({
                    month: formatShortMonth(m.month),
                    credit: Number.parseFloat(m.total_credit),
                    debit: Number.parseFloat(m.total_debit),
                  }))}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="month" tick={AXIS_TICK} />
                  <YAxis tick={AXIS_TICK} tickFormatter={(v: number) => formatAxisValue(v, s.currency)} />
                  <Tooltip
                    contentStyle={TOOLTIP_STYLE}
                    formatter={(v, name) => [chartValue(v, s.currency, s.decimal_places), String(name)]}
                  />
                  <Legend wrapperStyle={{ fontSize: "12px" }} />
                  <Bar dataKey="credit" name={`Credits (${s.is_known ? s.currency : "unknown"})`} fill="#10b981" />
                  <Bar dataKey="debit" name={`Debits (${s.is_known ? s.currency : "unknown"})`} fill="#f43f5e" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      ))}
    </section>
  );
}

export function CategoriesByCurrency({ groups }: { groups: CurrencyCategoryGroup[] }) {
  if (groups.length === 0) return <NoData message="No categorized data for the selected range." />;
  return (
    <section aria-label="Categories by currency" className="grid gap-6 lg:grid-cols-2">
      {groups.map((g) => (
        <div key={g.currency} className={CARD}>
          <h3 className="text-sm font-semibold text-slate-900">
            Categories — {currencyLabel(g.currency)}
          </h3>
          <p className="mb-3 text-xs text-slate-500">
            Expenses {formatCurrency(g.total_expenses, g.currency)} · Income{" "}
            {formatCurrency(g.total_income, g.currency)}
          </p>
          <CategoryExpenseDonutChart
            currency={g.currency}
            categories={g.categories
              .filter((c) => Number.parseFloat(c.percentage) > 0)
              .map((c) => ({ ...c, total_amount: c.total_debit }))}
          />
          <div className="mt-3 overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-100 text-xs">
              <caption className="sr-only">
                Category totals in {currencyLabel(g.currency)}
              </caption>
              <thead className="text-left uppercase tracking-wide text-slate-500">
                <tr>
                  <th scope="col" className="py-2 pr-2">Category</th>
                  <th scope="col" className="px-2 py-2 text-right">Debits</th>
                  <th scope="col" className="px-2 py-2 text-right">Credits</th>
                  <th scope="col" className="py-2 pl-2 text-right">Expense share</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {g.categories.map((c) => (
                  <tr key={c.category}>
                    <td className="py-2 pr-2 font-medium text-slate-900">
                      {c.category}
                      {c.excluded_from_totals ? (
                        <span className="ml-1 font-normal text-slate-500">(not in totals)</span>
                      ) : null}
                    </td>
                    <td className="px-2 py-2 text-right tabular-nums">
                      {formatCurrency(c.total_debit, g.currency)}
                    </td>
                    <td className="px-2 py-2 text-right tabular-nums">
                      {formatCurrency(c.total_credit, g.currency)}
                    </td>
                    <td className="py-2 pl-2 text-right tabular-nums">{c.percentage}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ))}
    </section>
  );
}

export function CurrencyTrends({ filters }: { filters: AnalyticsFilterParams }) {
  const [granularity, setGranularity] = useState<TrendGranularity>("monthly");
  const query = useCurrencyTrends(granularity, filters);
  const series = query.data?.series ?? [];

  return (
    <section aria-label="Trends by currency" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-900">Credit and Debit Trends</h3>
        <div role="group" aria-label="Trend granularity" className="flex gap-1 text-xs">
          {(["daily", "monthly"] as const).map((option) => (
            <button
              key={option}
              type="button"
              aria-pressed={granularity === option}
              onClick={() => setGranularity(option)}
              className={cn(
                "rounded-md border px-2.5 py-1 font-medium capitalize",
                granularity === option
                  ? "border-slate-900 bg-slate-900 text-white"
                  : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50",
              )}
            >
              {option}
            </button>
          ))}
        </div>
      </div>
      {query.isLoading ? (
        <LoadingState message="Loading trends..." />
      ) : query.isError ? (
        <ErrorState
          title="Could not load trends"
          description="Check the selected filters and try again."
          onRetry={() => void query.refetch()}
        />
      ) : series.length === 0 ? (
        <NoData message="No trend data for the selected filters." />
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          {series.map((s) => (
            <div key={s.currency} className={CARD}>
              <h4 className="mb-3 text-sm font-semibold text-slate-900">
                {granularity === "daily" ? "Daily" : "Monthly"} trend — {currencyLabel(s.currency)}
              </h4>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart
                    data={s.points.map((p) => ({
                      period: formatPeriod(p.period),
                      credit: Number.parseFloat(p.total_credit),
                      debit: Number.parseFloat(p.total_debit),
                    }))}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="period" tick={AXIS_TICK} minTickGap={16} />
                    <YAxis tick={AXIS_TICK} tickFormatter={(v: number) => formatAxisValue(v, s.currency)} />
                    <Tooltip
                      contentStyle={TOOLTIP_STYLE}
                      formatter={(v, name) => [chartValue(v, s.currency, s.decimal_places), String(name)]}
                    />
                    <Legend wrapperStyle={{ fontSize: "12px" }} />
                    <Line dataKey="credit" name={`Credits (${s.is_known ? s.currency : "unknown"})`} stroke="#10b981" strokeWidth={2} />
                    <Line dataKey="debit" name={`Debits (${s.is_known ? s.currency : "unknown"})`} stroke="#f43f5e" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
