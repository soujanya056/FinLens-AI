import { useState } from "react";
import { Outlet, useLocation } from "react-router-dom";

import { Header } from "../components/Header";
import { NAV_ITEMS, Sidebar } from "../components/Sidebar";
import { useApiHealth, useDatabaseHealth } from "../hooks/useHealth";
import type { HealthCheckState } from "../types/health";

export function AppLayout() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const location = useLocation();
  const apiHealth = useApiHealth();
  const dbHealth = useDatabaseHealth();

  const currentNav = NAV_ITEMS.find((item) => item.to === location.pathname);
  const pageTitle = currentNav?.label ?? "FinLens AI";

  let apiState: HealthCheckState = "loading";
  if (apiHealth.isSuccess && apiHealth.data.status === "healthy") {
    apiState = "healthy";
  } else if (apiHealth.isError) {
    apiState = "unhealthy";
  }

  const handleRefresh = () => {
    void apiHealth.refetch();
    void dbHealth.refetch();
  };

  return (
    <div className="flex min-h-screen bg-slate-50">
      <Sidebar isOpen={sidebarOpen} onClose={() => setSidebarOpen(false)} />

      <div className="flex min-w-0 flex-1 flex-col">
        <Header
          pageTitle={pageTitle}
          apiState={apiState}
          isRefreshing={apiHealth.isFetching || dbHealth.isFetching}
          onOpenMenu={() => setSidebarOpen(true)}
          onRefreshStatus={handleRefresh}
        />
        <main className="flex-1 p-4 sm:p-6 lg:p-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
