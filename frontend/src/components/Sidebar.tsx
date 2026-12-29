import {
  Activity,
  BarChart3,
  Bot,
  FileUp,
  LayoutDashboard,
  ListOrdered,
  Settings,
  X,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { NavLink } from "react-router-dom";

import { cn } from "../utils/cn";

export interface NavItem {
  label: string;
  to: string;
  icon: LucideIcon;
  phaseBadge?: string;
}

export const NAV_ITEMS: NavItem[] = [
  { label: "Dashboard", to: "/", icon: LayoutDashboard },
  { label: "Upload Statements", to: "/upload", icon: FileUp, phaseBadge: "Planned" },
  { label: "Transactions", to: "/transactions", icon: ListOrdered, phaseBadge: "Planned" },
  { label: "Analytics", to: "/analytics", icon: BarChart3, phaseBadge: "Planned" },
  { label: "Anomalies", to: "/anomalies", icon: Activity, phaseBadge: "Planned" },
  { label: "AI Assistant", to: "/assistant", icon: Bot, phaseBadge: "Planned" },
  { label: "Settings", to: "/settings", icon: Settings },
];

interface SidebarProps {
  isOpen: boolean;
  onClose: () => void;
}

export function Sidebar({ isOpen, onClose }: SidebarProps) {
  return (
    <>
      {isOpen ? (
        <div
          className="fixed inset-0 z-30 bg-slate-900/30 lg:hidden"
          onClick={onClose}
          aria-hidden="true"
        />
      ) : null}

      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-slate-200 bg-white transition-transform duration-200 lg:static lg:translate-x-0",
          isOpen ? "translate-x-0" : "-translate-x-full",
        )}
        aria-label="Primary navigation"
      >
        <div className="flex h-16 items-center justify-between border-b border-slate-200 px-5">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-sky-400">
              <BarChart3 className="h-4 w-4" aria-hidden="true" />
            </div>
            <div>
              <p className="text-sm font-semibold leading-tight text-slate-900">FinLens AI</p>
              <p className="text-[11px] text-slate-500">Phase 1 Foundation</p>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            className="rounded-md p-1 text-slate-500 hover:bg-slate-100 hover:text-slate-700 lg:hidden"
            aria-label="Close navigation menu"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto p-3">
          {NAV_ITEMS.map(({ label, to, icon: Icon, phaseBadge }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              onClick={onClose}
              className={({ isActive }) =>
                cn(
                  "flex items-center justify-between rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                  isActive
                    ? "bg-slate-900 text-white"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900",
                )
              }
            >
              {({ isActive }) => (
                <>
                  <span className="flex items-center gap-2.5">
                    <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>{label}</span>
                  </span>
                  {phaseBadge ? (
                    <span
                      className={cn(
                        "rounded px-1.5 py-0.5 text-[10px] font-medium",
                        isActive
                          ? "bg-slate-800 text-slate-300"
                          : "bg-slate-100 text-slate-500",
                      )}
                    >
                      {phaseBadge}
                    </span>
                  ) : null}
                </>
              )}
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-slate-200 p-4">
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <p className="text-xs font-medium text-slate-700">Engineering Principle</p>
            <p className="mt-1 text-[11px] leading-relaxed text-slate-500">
              Financial totals use deterministic Decimal math — never LLM arithmetic.
            </p>
          </div>
        </div>
      </aside>
    </>
  );
}
