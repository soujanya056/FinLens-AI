import {
  Activity,
  BarChart3,
  Bot,
  Clock,
  Database,
  FileUp,
  ListOrdered,
  Server,
} from "lucide-react";
import { Link } from "react-router-dom";

import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { LoadingState } from "../components/LoadingState";
import { StatusBadge } from "../components/StatusBadge";
import { useApiHealth, useDatabaseHealth } from "../hooks/useHealth";
import type { HealthCheckState } from "../types/health";

const FEATURE_PLACEHOLDERS = [
  {
    title: "Upload Statements",
    description: "Ingest PDF, CSV, Excel, and supported image bank statements.",
    to: "/upload",
    icon: FileUp,
  },
  {
    title: "Transactions",
    description: "Review normalized ledger rows with explicit CREDIT and DEBIT separation.",
    to: "/transactions",
    icon: ListOrdered,
  },
  {
    title: "Analytics",
    description: "Deterministic cash flow summaries, category totals, and monthly trends.",
    to: "/analytics",
    icon: BarChart3,
  },
  {
    title: "Anomalies",
    description: "Statistical and ML-based anomaly detection for unusual spending patterns.",
    to: "/anomalies",
    icon: Activity,
  },
  {
    title: "AI Assistant",
    description: "Optional Gemini Q&A grounded in deterministically computed data.",
    to: "/assistant",
    icon: Bot,
  },
];

export function DashboardPage() {
  const apiHealth = useApiHealth();
  const dbHealth = useDatabaseHealth();

  let apiState: HealthCheckState = "loading";
  if (apiHealth.isSuccess && apiHealth.data.status === "healthy") {
    apiState = "healthy";
  } else if (apiHealth.isError) {
    apiState = "unhealthy";
  }

  let dbState: HealthCheckState = "loading";
  if (dbHealth.isSuccess && dbHealth.data.database === "connected") {
    dbState = "healthy";
  } else if (dbHealth.isSuccess && dbHealth.data.database === "unavailable") {
    dbState = "unhealthy";
  } else if (dbHealth.isError) {
    dbState = "unhealthy";
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
        <span className="inline-flex items-center rounded-full border border-sky-200 bg-sky-50 px-2.5 py-0.5 text-xs font-medium text-sky-700">
          Phase 1 — Foundation Ready
        </span>
        <h2 className="mt-3 text-2xl font-semibold tracking-tight text-slate-900">
          Welcome to FinLens AI
        </h2>
        <p className="mt-2 max-w-3xl text-sm leading-relaxed text-slate-600">
          This workspace verifies connectivity between the React + TypeScript frontend,
          FastAPI backend, and PostgreSQL database. Financial parsing, analytics, anomaly
          detection, and AI assistance modules are planned for upcoming phases—no sample
          financial data is fabricated here.
        </p>
      </section>

      <section aria-label="System health status" className="grid gap-4 md:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-slate-50 text-slate-700">
                <Server className="h-4 w-4" aria-hidden="true" />
              </div>
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Backend API</h3>
                <p className="text-xs text-slate-500">GET /api/v1/health</p>
              </div>
            </div>
            <StatusBadge
              state={apiState}
              label={
                apiState === "healthy"
                  ? "Connected"
                  : apiState === "unhealthy"
                    ? "Unreachable"
                    : "Checking..."
              }
            />
          </div>

          <div className="mt-4">
            {apiHealth.isLoading ? (
              <LoadingState message="Checking FastAPI backend..." />
            ) : apiHealth.isError ? (
              <ErrorState
                title="Unable to reach the backend API"
                description="Confirm FastAPI is running on the URL configured by VITE_API_BASE_URL."
                onRetry={() => void apiHealth.refetch()}
              />
            ) : apiHealth.data ? (
              <dl className="grid grid-cols-2 gap-3 rounded-lg border border-slate-100 bg-slate-50 p-3 text-xs">
                <div>
                  <dt className="text-slate-500">Application</dt>
                  <dd className="mt-0.5 font-medium text-slate-900">{apiHealth.data.app_name}</dd>
                </div>
                <div>
                  <dt className="text-slate-500">API Version</dt>
                  <dd className="mt-0.5 font-medium text-slate-900">{apiHealth.data.api_version}</dd>
                </div>
                <div className="col-span-2">
                  <dt className="text-slate-500">Environment</dt>
                  <dd className="mt-0.5 font-medium capitalize text-slate-900">
                    {apiHealth.data.environment}
                  </dd>
                </div>
              </dl>
            ) : null}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-slate-50 text-slate-700">
                <Database className="h-4 w-4" aria-hidden="true" />
              </div>
              <div>
                <h3 className="text-sm font-semibold text-slate-900">PostgreSQL Database</h3>
                <p className="text-xs text-slate-500">GET /api/v1/health/db</p>
              </div>
            </div>
            <StatusBadge
              state={dbState}
              label={
                dbState === "healthy"
                  ? "Connected"
                  : dbState === "unhealthy"
                    ? "Unavailable"
                    : "Checking..."
              }
            />
          </div>

          <div className="mt-4">
            {dbHealth.isLoading ? (
              <LoadingState message="Checking PostgreSQL connectivity..." />
            ) : dbHealth.isError ? (
              <ErrorState
                title="Database health check request failed"
                description="Ensure the backend server is reachable to report PostgreSQL status."
                onRetry={() => void dbHealth.refetch()}
              />
            ) : dbHealth.data?.database === "unavailable" ? (
              <ErrorState
                title="PostgreSQL is currently unavailable"
                description="Start PostgreSQL via docker compose up -d db and verify DATABASE_URL in .env."
                onRetry={() => void dbHealth.refetch()}
              />
            ) : dbHealth.data ? (
              <dl className="grid grid-cols-2 gap-3 rounded-lg border border-slate-100 bg-slate-50 p-3 text-xs">
                <div>
                  <dt className="text-slate-500">Database Status</dt>
                  <dd className="mt-0.5 font-medium capitalize text-emerald-700">
                    {dbHealth.data.database}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">API Version</dt>
                  <dd className="mt-0.5 font-medium text-slate-900">{dbHealth.data.api_version}</dd>
                </div>
                <div className="col-span-2">
                  <dt className="text-slate-500">Engine</dt>
                  <dd className="mt-0.5 font-medium text-slate-900">
                    PostgreSQL (SQLAlchemy 2.x + Psycopg 3)
                  </dd>
                </div>
              </dl>
            ) : null}
          </div>
        </div>
      </section>

      <section aria-label="Planned platform modules" className="space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-900">Platform Modules</h3>
          <span className="text-xs text-slate-500">Planned for subsequent phases</span>
        </div>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURE_PLACEHOLDERS.map(({ title, description, to, icon: Icon }) => (
            <Link
              key={to}
              to={to}
              className="group rounded-xl border border-slate-200 bg-white p-5 shadow-xs transition hover:border-slate-300 hover:shadow-sm"
            >
              <div className="flex items-center justify-between">
                <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-slate-50 text-slate-700 group-hover:bg-slate-900 group-hover:text-white">
                  <Icon className="h-4 w-4" aria-hidden="true" />
                </div>
                <span className="rounded-full border border-slate-200 bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-600">
                  Planned
                </span>
              </div>
              <h4 className="mt-4 text-sm font-semibold text-slate-900">{title}</h4>
              <p className="mt-1 text-xs leading-relaxed text-slate-600">{description}</p>
            </Link>
          ))}
        </div>
      </section>

      <section aria-label="Recent activity" className="space-y-3">
        <h3 className="text-sm font-semibold text-slate-900">Recent Activity</h3>
        <EmptyState
          icon={Clock}
          title="No activity recorded yet"
          description="Once statement ingestion is implemented, uploaded documents, parsing summaries, and anomaly checks will appear here."
        />
      </section>
    </div>
  );
}
