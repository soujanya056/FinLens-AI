import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  fetchCategories,
  recategorizeTransaction,
  runBatchCategorization,
  searchTransactions,
  updateTransactionCategory,
} from "../services/categoryService";
import type { TransactionFilterParams } from "../services/categoryService";

export const CATEGORY_QUERY_KEYS = {
  list: ["categories", "list"] as const,
  transactions: (params: TransactionFilterParams) => ["transactions", "search", params] as const,
};

export function useCategories() {
  return useQuery({
    queryKey: CATEGORY_QUERY_KEYS.list,
    queryFn: fetchCategories,
    staleTime: 5 * 60 * 1000,
  });
}

export function useFilteredTransactions(params: TransactionFilterParams) {
  return useQuery({
    queryKey: CATEGORY_QUERY_KEYS.transactions(params),
    queryFn: () => searchTransactions(params),
  });
}

export function useBatchCategorize() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: runBatchCategorization,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["transactions"] });
      void queryClient.invalidateQueries({ queryKey: ["analytics"] });
      void queryClient.invalidateQueries({ queryKey: ["statements"] });
    },
  });
}

export function useUpdateTransactionCategory() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: updateTransactionCategory,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["transactions"] });
      void queryClient.invalidateQueries({ queryKey: ["analytics"] });
      void queryClient.invalidateQueries({ queryKey: ["statements"] });
    },
  });
}

export function useRecategorizeTransaction() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: recategorizeTransaction,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["transactions"] });
      void queryClient.invalidateQueries({ queryKey: ["analytics"] });
      void queryClient.invalidateQueries({ queryKey: ["statements"] });
    },
  });
}
