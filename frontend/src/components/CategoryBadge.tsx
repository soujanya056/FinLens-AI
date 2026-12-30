import { CheckCircle2 } from "lucide-react";

import type { CategorizationMethod } from "../types/statement";

interface CategoryBadgeProps {
  category: string | null;
  color?: string;
  method?: CategorizationMethod;
  confirmed?: boolean;
}

export function CategoryBadge({
  category,
  color = "#64748b",
  method,
  confirmed = false,
}: CategoryBadgeProps) {
  const label = category || "Other";

  return (
    <span
      className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-2.5 py-0.5 text-[11px] font-medium text-slate-700"
      title={
        method
          ? `${label} (${method}${confirmed ? ", confirmed" : ""})`
          : label
      }
    >
      <span
        className="h-2 w-2 shrink-0 rounded-full"
        style={{ backgroundColor: color }}
        aria-hidden="true"
      />
      <span className="truncate max-w-[140px]">{label}</span>
      {confirmed || method === "manual" ? (
        <CheckCircle2 className="h-3 w-3 shrink-0 text-emerald-600" aria-label="Manually confirmed" />
      ) : null}
    </span>
  );
}
