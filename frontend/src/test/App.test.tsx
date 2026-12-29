import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AppRoutes } from "../App";
import * as healthService from "../services/healthService";

function renderApp(initialRoute = "/") {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialRoute]}>
        <AppRoutes />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("FinLens AI Frontend Shell (unit/component tests)", () => {
  it("renders dashboard with healthy API and database statuses from health service", async () => {
    vi.spyOn(healthService, "fetchApiHealth").mockResolvedValue({
      app_name: "FinLens AI",
      status: "healthy",
      api_version: "1.0.0",
      environment: "development",
    });
    vi.spyOn(healthService, "fetchDatabaseHealth").mockResolvedValue({
      app_name: "FinLens AI",
      status: "healthy",
      database: "connected",
      api_version: "1.0.0",
    });

    renderApp("/");

    expect(screen.getByText("Welcome to FinLens AI")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText("API Online")).toBeInTheDocument();
      expect(screen.getByText("PostgreSQL (SQLAlchemy 2.x + Psycopg 3)")).toBeInTheDocument();
    });
  });

  it("displays clear unavailable state when database health reports unavailable", async () => {
    vi.spyOn(healthService, "fetchApiHealth").mockResolvedValue({
      app_name: "FinLens AI",
      status: "healthy",
      api_version: "1.0.0",
      environment: "development",
    });
    vi.spyOn(healthService, "fetchDatabaseHealth").mockResolvedValue({
      app_name: "FinLens AI",
      status: "unhealthy",
      database: "unavailable",
      api_version: "1.0.0",
      detail: "Database connection check failed.",
    });

    renderApp("/");

    await waitFor(() => {
      expect(screen.getByText("PostgreSQL is currently unavailable")).toBeInTheDocument();
    });
  });

  it("renders planned placeholder page for Anomalies with accurate terminology", async () => {
    vi.spyOn(healthService, "fetchApiHealth").mockResolvedValue({
      app_name: "FinLens AI",
      status: "healthy",
      api_version: "1.0.0",
      environment: "development",
    });
    vi.spyOn(healthService, "fetchDatabaseHealth").mockResolvedValue({
      app_name: "FinLens AI",
      status: "healthy",
      database: "connected",
      api_version: "1.0.0",
    });

    renderApp("/anomalies");

    expect(screen.getByText("Anomalies is scheduled for a future phase")).toBeInTheDocument();
    expect(
      screen.getByText(/anomaly detection—never as guaranteed fraud detection/i),
    ).toBeInTheDocument();
  });
});
