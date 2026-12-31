import { apiClient } from "./api";
import type { CurrencyInfo } from "../types/currency";
import type { StatementDetail } from "../types/statement";

export async function fetchCurrencies(): Promise<CurrencyInfo[]> {
  const response = await apiClient.get<CurrencyInfo[]>("/api/v1/currencies");
  return response.data;
}

export async function updateStatementCurrency(params: {
  statementId: string;
  currency: string;
}): Promise<StatementDetail> {
  const response = await apiClient.patch<StatementDetail>(
    `/api/v1/statements/${params.statementId}/currency`,
    { currency: params.currency },
  );
  return response.data;
}
