import type { AxiosProgressEvent } from "axios";

import { apiClient } from "./api";
import type {
  DeleteStatementResponse,
  StatementDetail,
  StatementListResponse,
  StatementSummary,
  StatementUploadResponse,
  TransactionListResponse,
  TransactionType,
} from "../types/statement";

export async function uploadStatements(
  files: File[],
  onProgress?: (percent: number) => void,
): Promise<StatementUploadResponse> {
  const formData = new FormData();
  for (const file of files) {
    formData.append("files", file);
  }

  const response = await apiClient.post<StatementUploadResponse>(
    "/api/v1/statements/upload",
    formData,
    {
      headers: {
        "Content-Type": "multipart/form-data",
      },
      timeout: 60_000,
      onUploadProgress: (event: AxiosProgressEvent) => {
        if (!onProgress || !event.total) {
          return;
        }
        const percent = Math.min(100, Math.round((event.loaded * 100) / event.total));
        onProgress(percent);
      },
    },
  );
  return response.data;
}

export async function fetchStatements(page = 1, pageSize = 20): Promise<StatementListResponse> {
  const response = await apiClient.get<StatementListResponse>("/api/v1/statements", {
    params: { page, page_size: pageSize },
  });
  return response.data;
}

export async function fetchStatementDetail(statementId: string): Promise<StatementDetail> {
  const response = await apiClient.get<StatementDetail>(`/api/v1/statements/${statementId}`);
  return response.data;
}

export async function fetchStatementTransactions(params: {
  statementId: string;
  page?: number;
  pageSize?: number;
  transactionType?: TransactionType | "all";
}): Promise<TransactionListResponse> {
  const queryParams: Record<string, string | number> = {
    page: params.page ?? 1,
    page_size: params.pageSize ?? 25,
  };
  if (params.transactionType && params.transactionType !== "all") {
    queryParams.transaction_type = params.transactionType;
  }

  const response = await apiClient.get<TransactionListResponse>(
    `/api/v1/statements/${params.statementId}/transactions`,
    { params: queryParams },
  );
  return response.data;
}

export async function fetchStatementSummary(statementId: string): Promise<StatementSummary> {
  const response = await apiClient.get<StatementSummary>(
    `/api/v1/statements/${statementId}/summary`,
  );
  return response.data;
}

export async function deleteStatement(statementId: string): Promise<DeleteStatementResponse> {
  const response = await apiClient.delete<DeleteStatementResponse>(
    `/api/v1/statements/${statementId}`,
  );
  return response.data;
}
