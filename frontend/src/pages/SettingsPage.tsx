import { RefreshCw, Settings as SettingsIcon } from "lucide-react";

import { StatusBadge } from "../components/StatusBadge";
import { useApiHealth, useDatabaseHealth } from "../hooks/useHealth";
import { API_BASE_URL } from "../services/api";
import type { HealthCheckState } from "../types/health";

export function SettingsPage() {
  const apiHealth = useApiHealth();
  const dbHealth = useDatabaseHealth();

  const apiState: HealthCheckState = apiHealth.isLoading
    ? "loading"
    : apiHealth.isSuccess && apiHealth.data.status === "healthy"
      ? "healthy"
      : "unhealthy";

  const dbState: HealthCheckState = dbHealth.isLoading
    ? "loading"
    : dbHealth.isSuccess && dbHealth.data.database === "connected"
      ? "healthy"
      : "unhealthy";

  const handleRefresh = () => {
    void apiHealth.refetch();
    void dbHealth.refetch();
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-slate-50 text-slate-700">
            <SettingsIcon className="h-4 w-4" aria-hidden="true" />
          </div>
          <div>
            <h2 className="text-lg font-semibold text-slate-900">Environment Settings</h2>
            <p className="text-xs text-slate-500">
              Non-sensitive client configuration and live connectivity checks
            </p>
          </div>
        </div>

        <dl className="mt-6 divide-y divide-slate-100 rounded-lg border border-slate-200 bg-slate-50 text-sm">
          <div className="flex flex-col justify-between gap-1 px-4 py-3 sm:flex-row sm:items-center">
            <dt className="text-slate-500">Configured API Base URL</dt>
            <dd className="font-mono text-xs text-slate-900">{API_BASE_URL}</dd>
          </div>
          <div className="flex flex-col justify-between gap-1 px-4 py-3 sm:flex-row sm:items-center">
            <dt className="text-slate-500">Backend API Status</dt>
            <dd>
              <StatusBadge
                state={apiState}
                label={apiState === "healthy" ? "Connected" : apiState === "loading" ? "Checking..." : "Unavailable"}
              />
            </dd>
          </div>
          <div className="flex flex-col justify-between gap-1 px-4 py-3 sm:flex-row sm:items-center">
            <dt className="text-slate-500">Database Status</dt>
            <dd>
              <StatusBadge
                state={dbState}
                label={dbState === "healthy" ? "Connected" : dbState === "loading" ? "Checking..." : "Unavailable"}
              />
            </dd>
          </div>
        </dl>

        <div className="mt-4">
          <button
            type="button"
            onClick={handleRefresh}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 transition hover:bg-slate-50"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Re-check connectivity
          </button>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
        <h3 className="text-sm font-semibold text-slate-900">Planned Settings</h3>
        <p className="mt-1.5 text-sm text-slate-600">
          Authentication, currency preferences, categorization rules, and optional Gemini AI
          toggles will be added in future phases. Credentials and API keys are never exposed in
          the browser.
        </p>
      </div>
    </div>
  );
}
