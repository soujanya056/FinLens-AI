import { Menu, RefreshCw } from "lucide-react";

import { StatusBadge } from "./StatusBadge";
import type { HealthCheckState } from "../types/health";

interface HeaderProps {
  pageTitle: string;
  apiState: HealthCheckState;
  isRefreshing: boolean;
  onOpenMenu: () => void;
  onRefreshStatus: () => void;
}

export function Header({
  pageTitle,
  apiState,
  isRefreshing,
  onOpenMenu,
  onRefreshStatus,
}: HeaderProps) {
  return (
    <header className="sticky top-0 z-20 flex h-16 items-center justify-between border-b border-slate-200 bg-white px-4 sm:px-6">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onOpenMenu}
          className="rounded-md border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-50 lg:hidden"
          aria-label="Open navigation menu"
        >
          <Menu className="h-4 w-4" />
        </button>
        <h1 className="text-base font-semibold text-slate-900 sm:text-lg">{pageTitle}</h1>
      </div>

      <div className="flex items-center gap-3">
        <StatusBadge
          state={apiState}
          label={
            apiState === "healthy"
              ? "API Online"
              : apiState === "unhealthy"
                ? "API Offline"
                : "Checking API"
          }
        />
        <button
          type="button"
          onClick={onRefreshStatus}
          disabled={isRefreshing}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-60"
          aria-label="Refresh health status"
        >
          <RefreshCw
            className={isRefreshing ? "h-3.5 w-3.5 animate-spin" : "h-3.5 w-3.5"}
            aria-hidden="true"
          />
          <span className="hidden sm:inline">Refresh</span>
        </button>
      </div>
    </header>
  );
}
