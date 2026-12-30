import { BarChart3 } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { CategoryBreakdownItem, MonthlyTrendItem } from "../types/analytics";
import { formatCurrency, formatShortMonth } from "../utils/currency";

interface ChartEmptyProps {
  message: string;
}

function ChartEmpty({ message }: ChartEmptyProps) {
  return (
    <div className="flex h-64 flex-col items-center justify-center rounded-lg border border-dashed border-slate-200 bg-slate-50 px-4 text-center">
      <BarChart3 className="h-5 w-5 text-slate-400" aria-hidden="true" />
      <p className="mt-2 text-xs text-slate-500">{message}</p>
    </div>
  );
}

function formatAxisTick(value: number): string {
  if (Math.abs(value) >= 100000) {
    return `${(value / 100000).toFixed(1)}L`;
  }
  if (Math.abs(value) >= 1000) {
    return `${(value / 1000).toFixed(0)}k`;
  }
  return `${value}`;
}

function tooltipValueToString(value: unknown, currency: string): string {
  if (typeof value === "number" || typeof value === "string") {
    return formatCurrency(value, currency);
  }
  return formatCurrency(null, currency);
}

interface MonthlyIncomeExpenseChartProps {
  months: MonthlyTrendItem[];
  currency: string;
}

export function MonthlyIncomeExpenseChart({
  months,
  currency,
}: MonthlyIncomeExpenseChartProps) {
  if (months.length === 0) {
    return <ChartEmpty message="No monthly income or expense data for the selected range." />;
  }

  const data = months.map((m) => ({
    month: formatShortMonth(m.month),
    income: Number.parseFloat(m.income),
    expenses: Number.parseFloat(m.expenses),
  }));

  return (
    <div className="h-72 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 12, left: 4, bottom: 4 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
          <XAxis dataKey="month" tick={{ fontSize: 12, fill: "#64748b" }} />
          <YAxis tickFormatter={formatAxisTick} tick={{ fontSize: 12, fill: "#64748b" }} />
          <Tooltip
            formatter={(value, name) => [
              tooltipValueToString(value, currency),
              name === "income" ? "Income" : "Expenses",
            ]}
            contentStyle={{
              borderRadius: "8px",
              borderColor: "#e2e8f0",
              fontSize: "12px",
            }}
          />
          <Legend wrapperStyle={{ fontSize: "12px" }} />
          <Bar dataKey="income" name="Income" fill="#10b981" radius={[4, 4, 0, 0]} />
          <Bar dataKey="expenses" name="Expenses" fill="#f43f5e" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

interface MonthlyCashFlowChartProps {
  months: MonthlyTrendItem[];
  currency: string;
}

export function MonthlyCashFlowChart({
  months,
  currency,
}: MonthlyCashFlowChartProps) {
  if (months.length === 0) {
    return <ChartEmpty message="No monthly cash flow data for the selected range." />;
  }

  const data = months.map((m) => ({
    month: formatShortMonth(m.month),
    net_cash_flow: Number.parseFloat(m.net_cash_flow),
  }));

  return (
    <div className="h-72 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 12, left: 4, bottom: 4 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
          <XAxis dataKey="month" tick={{ fontSize: 12, fill: "#64748b" }} />
          <YAxis tickFormatter={formatAxisTick} tick={{ fontSize: 12, fill: "#64748b" }} />
          <Tooltip
            formatter={(value) => [tooltipValueToString(value, currency), "Net Cash Flow"]}
            contentStyle={{
              borderRadius: "8px",
              borderColor: "#e2e8f0",
              fontSize: "12px",
            }}
          />
          <Legend wrapperStyle={{ fontSize: "12px" }} />
          <Line
            type="monotone"
            dataKey="net_cash_flow"
            name="Net Cash Flow"
            stroke="#0284c7"
            strokeWidth={2.5}
            dot={{ r: 4, fill: "#0284c7" }}
            activeDot={{ r: 6 }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

interface CategoryExpenseDonutChartProps {
  categories: CategoryBreakdownItem[];
  currency: string;
}

export function CategoryExpenseDonutChart({
  categories,
  currency,
}: CategoryExpenseDonutChartProps) {
  if (categories.length === 0) {
    return <ChartEmpty message="No categorized expenses for the selected range." />;
  }

  const data = categories.map((c) => ({
    name: c.category,
    value: Number.parseFloat(c.total_amount),
    percentage: c.percentage,
    color: c.color,
  }));

  return (
    <div className="h-72 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie
            data={data}
            dataKey="value"
            nameKey="name"
            cx="50%"
            cy="50%"
            innerRadius={58}
            outerRadius={92}
            paddingAngle={2}
          >
            {data.map((entry) => (
              <Cell key={entry.name} fill={entry.color} />
            ))}
          </Pie>
          <Tooltip
            formatter={(value, name) => [tooltipValueToString(value, currency), String(name)]}
            contentStyle={{
              borderRadius: "8px",
              borderColor: "#e2e8f0",
              fontSize: "12px",
            }}
          />
          <Legend
            wrapperStyle={{ fontSize: "11px" }}
            formatter={(value) => <span className="text-slate-700">{value}</span>}
          />
        </PieChart>
      </ResponsiveContainer>
    </div>
  );
}

interface IncomeCategoryBarChartProps {
  categories: CategoryBreakdownItem[];
  currency: string;
}

export function IncomeCategoryBarChart({
  categories,
  currency,
}: IncomeCategoryBarChartProps) {
  if (categories.length === 0) {
    return <ChartEmpty message="No income transactions for the selected range." />;
  }

  const data = categories.map((c) => ({
    category: c.category,
    amount: Number.parseFloat(c.total_amount),
    color: c.color,
  }));

  return (
    <div className="h-72 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 12, left: 4, bottom: 4 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
          <XAxis dataKey="category" tick={{ fontSize: 11, fill: "#64748b" }} />
          <YAxis tickFormatter={formatAxisTick} tick={{ fontSize: 12, fill: "#64748b" }} />
          <Tooltip
            formatter={(value) => [tooltipValueToString(value, currency), "Income"]}
            contentStyle={{
              borderRadius: "8px",
              borderColor: "#e2e8f0",
              fontSize: "12px",
            }}
          />
          <Bar dataKey="amount" name="Income" radius={[4, 4, 0, 0]}>
            {data.map((entry) => (
              <Cell key={entry.category} fill={entry.color || "#10b981"} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
