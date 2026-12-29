import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  deleteStatement,
  fetchStatementSummary,
  fetchStatementTransactions,
  fetchStatements,
  uploadStatements,
} from "../services/statementService";
import type { TransactionType } from "../types/statement";

export const STATEMENT_QUERY_KEYS = {
  list: (page = 1, pageSize = 20) => ["statements", "list", page, pageSize] as const,
  transactions: (
    statementId: string,
    page: number,
    pageSize: number,
    transactionType: TransactionType | "all",
  ) => ["statements", statementId, "transactions", page, pageSize, transactionType] as const,
  summary: (statementId: string) => ["statements", statementId, "summary"] as const,
};

export function useStatements(page = 1, pageSize = 20) {
  return useQuery({
    queryKey: STATEMENT_QUERY_KEYS.list(page, pageSize),
    queryFn: () => fetchStatements(page, pageSize),
  });
}

export function useStatementTransactions(params: {
  statementId: string | null;
  page: number;
  pageSize: number;
  transactionType: TransactionType | "all";
}) {
  return useQuery({
    queryKey: STATEMENT_QUERY_KEYS.transactions(
      params.statementId ?? "",
      params.page,
      params.pageSize,
      params.transactionType,
    ),
    queryFn: () =>
      fetchStatementTransactions({
        statementId: params.statementId as string,
        page: params.page,
        pageSize: params.pageSize,
        transactionType: params.transactionType,
      }),
    enabled: Boolean(params.statementId),
  });
}

export function useStatementSummary(statementId: string | null) {
  return useQuery({
    queryKey: STATEMENT_QUERY_KEYS.summary(statementId ?? ""),
    queryFn: () => fetchStatementSummary(statementId as string),
    enabled: Boolean(statementId),
  });
}

export function useUploadStatements(onProgress?: (percent: number) => void) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (files: File[]) => uploadStatements(files, onProgress),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["statements"] });
    },
  });
}

export function useDeleteStatement() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (statementId: string) => deleteStatement(statementId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["statements"] });
    },
  });
}
