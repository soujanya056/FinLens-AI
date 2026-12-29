import { useQuery } from "@tanstack/react-query";

import { fetchApiHealth, fetchDatabaseHealth } from "../services/healthService";

export const HEALTH_QUERY_KEYS = {
  api: ["health", "api"] as const,
  database: ["health", "database"] as const,
};

export function useApiHealth() {
  return useQuery({
    queryKey: HEALTH_QUERY_KEYS.api,
    queryFn: fetchApiHealth,
    retry: 1,
    refetchInterval: 30_000,
  });
}

export function useDatabaseHealth() {
  return useQuery({
    queryKey: HEALTH_QUERY_KEYS.database,
    queryFn: fetchDatabaseHealth,
    retry: 1,
    refetchInterval: 30_000,
  });
}
