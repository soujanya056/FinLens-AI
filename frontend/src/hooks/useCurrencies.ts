import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { fetchCurrencies, updateStatementCurrency } from "../services/currencyService";

export function useCurrencies() {
  return useQuery({
    queryKey: ["currencies"],
    queryFn: fetchCurrencies,
    staleTime: 5 * 60 * 1000,
  });
}

export function useUpdateStatementCurrency() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: updateStatementCurrency,
    onSuccess: () => {
      for (const key of ["statements", "transactions", "analytics"]) {
        void queryClient.invalidateQueries({ queryKey: [key] });
      }
    },
  });
}
