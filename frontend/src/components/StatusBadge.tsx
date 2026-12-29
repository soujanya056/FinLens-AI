import type { HealthCheckState } from "../types/health";
import { cn } from "../utils/cn";

interface StatusBadgeProps {
  state: HealthCheckState;
  label?: string;
}

const STYLES: Record<HealthCheckState, { badge: string; dot: string; text: string }> = {
  loading: {
    badge: "bg-slate-100 text-slate-700 border-slate-200",
    dot: "bg-slate-400 animate-pulse",
    text: "Checking...",
  },
  healthy: {
    badge: "bg-emerald-50 text-emerald-700 border-emerald-200",
    dot: "bg-emerald-500",
    text: "Healthy",
  },
  unhealthy: {
    badge: "bg-rose-50 text-rose-700 border-rose-200",
    dot: "bg-rose-500",
    text: "Unavailable",
  },
};

export function StatusBadge({ state, label }: StatusBadgeProps) {
  const style = STYLES[state];

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium",
        style.badge,
      )}
    >
      <span className={cn("h-1.5 w-1.5 rounded-full", style.dot)} aria-hidden="true" />
      {label ?? style.text}
    </span>
  );
}
