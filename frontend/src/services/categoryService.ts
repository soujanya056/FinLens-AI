import { apiClient } from "./api";
import type { CategorizeResponse, CategoryMetadata } from "../types/analytics";
import type {
  TransactionListResponse,
  TransactionRecord,
  TransactionType,
} from "../types/statement";

export interface TransactionFilterParams {
  statement_id?: string;
  search?: string;
  category?: string;
  currency?: string;
  transaction_type?: TransactionType | "all";
  start_date?: string;
  end_date?: string;
  sort_by?: "date" | "amount";
  sort_order?: "asc" | "desc";
  page?: number;
  page_size?: number;
}

export async function fetchCategories(): Promise<CategoryMetadata[]> {
  const response = await apiClient.get<CategoryMetadata[]>("/api/v1/categories");
  return response.data;
}

export async function searchTransactions(
  params: TransactionFilterParams,
): Promise<TransactionListResponse> {
  const query: Record<string, string | number> = {
    page: params.page ?? 1,
    page_size: params.page_size ?? 25,
    sort_by: params.sort_by ?? "date",
    sort_order: params.sort_order ?? "desc",
  };
  if (params.statement_id) query.statement_id = params.statement_id;
  if (params.search?.trim()) query.search = params.search.trim();
  if (params.category && params.category !== "all") query.category = params.category;
  if (params.transaction_type && params.transaction_type !== "all") {
    query.transaction_type = params.transaction_type;
  }
  if (params.currency) query.currency = params.currency;
  if (params.start_date) query.start_date = params.start_date;
  if (params.end_date) query.end_date = params.end_date;

  const response = await apiClient.get<TransactionListResponse>("/api/v1/transactions", {
    params: query,
  });
  return response.data;
}

export async function runBatchCategorization(params: {
  statement_id?: string;
  only_uncategorized?: boolean;
}): Promise<CategorizeResponse> {
  const response = await apiClient.post<CategorizeResponse>("/api/v1/transactions/categorize", {
    statement_id: params.statement_id ?? null,
    only_uncategorized: params.only_uncategorized ?? false,
  });
  return response.data;
}

export async function updateTransactionCategory(params: {
  transactionId: string;
  category: string;
  confirmed?: boolean;
}): Promise<TransactionRecord> {
  const response = await apiClient.patch<TransactionRecord>(
    `/api/v1/transactions/${params.transactionId}/category`,
    {
      category: params.category,
      confirmed: params.confirmed ?? true,
    },
  );
  return response.data;
}

export async function recategorizeTransaction(
  transactionId: string,
): Promise<TransactionRecord> {
  const response = await apiClient.post<TransactionRecord>(
    `/api/v1/transactions/${transactionId}/recategorize`,
  );
  return response.data;
}
