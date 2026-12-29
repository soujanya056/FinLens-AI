export interface ApiHealthResponse {
  app_name: string;
  status: "healthy";
  api_version: string;
  environment: string;
}

export interface DatabaseHealthResponse {
  app_name: string;
  status: "healthy" | "unhealthy";
  database: "connected" | "unavailable";
  api_version: string;
  detail?: string | null;
}

export type HealthCheckState = "loading" | "healthy" | "unhealthy";
