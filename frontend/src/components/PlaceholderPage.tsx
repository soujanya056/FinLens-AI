import type { LucideIcon } from "lucide-react";

import { EmptyState } from "./EmptyState";

interface PlaceholderPageProps {
  icon: LucideIcon;
  title: string;
  subtitle: string;
  plannedCapabilities: string[];
}

export function PlaceholderPage({
  icon,
  title,
  subtitle,
  plannedCapabilities,
}: PlaceholderPageProps) {
  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
        <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
          Planned Module
        </p>
        <h2 className="mt-1 text-xl font-semibold text-slate-900">{title}</h2>
        <p className="mt-2 text-sm leading-relaxed text-slate-600">{subtitle}</p>
      </div>

      <EmptyState
        icon={icon}
        badge="Not yet implemented"
        title={`${title} is scheduled for a future phase`}
        description="Phase 1 establishes the frontend shell, FastAPI backend, PostgreSQL integration, and Alembic migrations. No mock financial data is displayed."
      />

      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
        <h3 className="text-sm font-semibold text-slate-900">Planned Scope</h3>
        <ul className="mt-3 space-y-2 text-sm text-slate-600">
          {plannedCapabilities.map((item) => (
            <li key={item} className="flex items-start gap-2.5">
              <span
                className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-slate-400"
                aria-hidden="true"
              />
              <span>{item}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
