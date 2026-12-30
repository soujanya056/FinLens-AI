export type CategoryKind = "expense" | "income" | "transfer" | "other";

export interface CategoryMetadata {
  name: string;
  slug: string;
  kind: CategoryKind;
  color: string;
  description: string;
}

export interface CategorizeResponse {
  statement_id: string | null;
  processed: number;
  updated: number;
  skipped_manual: number;
  unchanged: number;
}

export interface AnalyticsFilterParams {
  start_date?: string;
  end_date?: string;
  statement_id?: string;
  currency?: string;
}

export interface AnalyticsOverview {
  currency: string;
  available_currencies: string[];
  transfers_excluded: boolean;
  total_income: string;
  total_expenses: string;
  net_cash_flow: string;
  total_transactions: number;
  all_transactions_count: number;
  excluded_transfer_count: number;
  excluded_transfer_amount: string;
  average_transaction_value: string;
  largest_debit: string | null;
  largest_credit: string | null;
}

export interface MonthlyTrendItem {
  month: string;
  income: string;
  expenses: string;
  net_cash_flow: string;
  transaction_count: number;
}

export interface MonthlyAnalyticsResponse {
  currency: string;
  transfers_excluded: boolean;
  months: MonthlyTrendItem[];
}

export interface CategoryBreakdownItem {
  category: string;
  color: string;
  total_amount: string;
  transaction_count: number;
  percentage: string;
}

export interface CategoryAnalyticsResponse {
  currency: string;
  total_expenses: string;
  transfers_excluded: boolean;
  income_categories_excluded: boolean;
  categories: CategoryBreakdownItem[];
}

export interface MonthlyIncomeItem {
  month: string;
  income: string;
  transaction_count: number;
}

export interface IncomeAnalyticsResponse {
  currency: string;
  transfers_excluded: boolean;
  total_income: string;
  income_transaction_count: number;
  categories: CategoryBreakdownItem[];
  monthly: MonthlyIncomeItem[];
}

export interface CategoryIncreaseDetail {
  category: string;
  previous_month: string;
  current_month: string;
  previous_amount: string;
  current_amount: string;
  increase_amount: string;
}

export interface InsightItem {
  code: string;
  title: string;
  description: string;
}

export interface SpendingInsightsResponse {
  currency: string;
  has_sufficient_history: boolean;
  highest_spending_category: string | null;
  highest_spending_category_amount: string | null;
  highest_expense_month: string | null;
  highest_expense_month_amount: string | null;
  average_monthly_expenses: string | null;
  top_category_increase: CategoryIncreaseDetail | null;
  insights: InsightItem[];
}
