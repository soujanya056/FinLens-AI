import type { CurrencyMetadata } from "./currency";

export type StatementStatus =
  | "uploaded"
  | "processing"
  | "completed"
  | "completed_with_warnings"
  | "failed";

export type TransactionType = "debit" | "credit";

export interface ValidationWarning {
  row_number: number | null;
  code: string;
  message: string;
}

export interface StatementUploadItem extends Partial<CurrencyMetadata> {
  statement_id: string | null;
  filename: string;
  status: StatementStatus;
  extraction_mode?: string | null;
  opening_balance?: string | null;
  closing_balance?: string | null;
  total_transactions: number;
  warnings_count: number;
  warnings: ValidationWarning[];
  message: string;
  extraction_error: string | null;
}

export interface StatementUploadResponse {
  results: StatementUploadItem[];
  total_files: number;
  succeeded: number;
  failed: number;
}

export interface StatementDetail extends Partial<CurrencyMetadata> {
  id: string;
  original_filename: string;
  file_type: string;
  file_size: number;
  status: StatementStatus;
  total_transactions: number;
  warnings_count: number;
  validation_warnings: ValidationWarning[];
  extraction_mode?: string | null;
  opening_balance?: string | null;
  closing_balance?: string | null;
  extraction_error: string | null;
  created_at: string;
  updated_at: string;
}

export interface StatementListResponse {
  items: StatementDetail[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export type CategorizationMethod = "rule" | "manual" | "ai" | "uncategorized";

export interface TransactionRecord {
  id: string;
  statement_id: string;
  row_index: number;
  transaction_date: string;
  description: string;
  reference_number: string | null;
  debit: string | null;
  credit: string | null;
  amount: string;
  transaction_type: TransactionType;
  balance: string | null;
  currency: string;
  category: string | null;
  categorization_method: CategorizationMethod;
  categorization_confidence: string | null;
  is_category_confirmed: boolean;
  is_duplicate: boolean;
  created_at: string;
}

export interface TransactionListResponse {
  items: TransactionRecord[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface StatementSummary {
  statement_id: string;
  status: StatementStatus;
  total_transactions: number;
  debit_count: number;
  credit_count: number;
  duplicate_count: number;
  total_debit: string;
  total_credit: string;
  net_amount: string;
  currency: string;
  warnings_count: number;
}

export interface DeleteStatementResponse {
  statement_id: string;
  deleted: boolean;
  message: string;
}
