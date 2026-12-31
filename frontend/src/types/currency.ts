export interface CurrencyInfo {
  code: string;
  symbol: string;
  name: string;
  locale: string;
  decimal_places: number;
  supported: boolean;
  is_known: boolean;
}

export type CurrencyStatus = "detected" | "uncertain" | "unknown" | "confirmed" | "unverified";

export interface CurrencyMetadata {
  currency: string;
  currency_status: CurrencyStatus;
  currency_source: string;
  currency_confidence: string | null;
  is_currency_confirmed: boolean;
}

interface CurrencyGroup {
  currency: string;
  symbol: string;
  name: string;
  decimal_places: number;
  is_known: boolean;
}

interface Totals {
  total_debit: string;
  total_credit: string;
  net_amount: string;
  transaction_count: number;
  all_transactions_count: number;
  excluded_transfer_count: number;
  excluded_transfer_amount: string;
}

export interface CurrencySummary extends CurrencyGroup, Totals {
  debit_count: number;
  credit_count: number;
}

export interface CurrencySummariesResponse {
  transfers_excluded: boolean;
  currency_summaries: CurrencySummary[];
}

export interface CurrencyMonthlyPoint extends Totals {
  month: string;
}

export interface MonthlyByCurrencyResponse {
  transfers_excluded: boolean;
  series: (CurrencyGroup & { months: CurrencyMonthlyPoint[] })[];
}

export interface CurrencyCategoryItem {
  category: string;
  color: string;
  kind: "expense" | "income" | "transfer" | "other";
  total_debit: string;
  total_credit: string;
  transaction_count: number;
  excluded_from_totals: boolean;
  percentage: string;
}

export interface CurrencyCategoryGroup extends CurrencyGroup {
  total_expenses: string;
  total_income: string;
  transaction_count: number;
  all_transactions_count: number;
  excluded_transfer_count: number;
  excluded_transfer_amount: string;
  categories: CurrencyCategoryItem[];
}

export interface CategoriesByCurrencyResponse {
  transfers_excluded: boolean;
  income_categories_excluded_from_expenses: boolean;
  currency_groups: CurrencyCategoryGroup[];
}

export type TrendGranularity = "daily" | "monthly";

export interface CurrencyTrendPoint extends Totals {
  period: string;
}

export interface CurrencyTrendsResponse {
  granularity: TrendGranularity;
  transfers_excluded: boolean;
  series: (CurrencyGroup & { points: CurrencyTrendPoint[] })[];
}
