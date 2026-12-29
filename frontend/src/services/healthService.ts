import axios from "axios";

import { apiClient } from "./api";
import type { ApiHealthResponse, DatabaseHealthResponse } from "../types/health";

export async function fetchApiHealth(): Promise<ApiHealthResponse> {
  const response = await apiClient.get<ApiHealthResponse>("/api/v1/health");
  return response.data;
}

export async function fetchDatabaseHealth(): Promise<DatabaseHealthResponse> {
  try {
    const response = await apiClient.get<DatabaseHealthResponse>("/api/v1/health/db");
    return response.data;
  } catch (error) {
    // FastAPI returns HTTP 503 with a structured DatabaseHealthResponse when DB is unavailable.
    if (axios.isAxiosError<DatabaseHealthResponse>(error) && error.response?.data?.database) {
      return error.response.data;
    }
    throw error;
  }
}
