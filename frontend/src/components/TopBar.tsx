"use client";

import { AlertTriangle, ChevronRight, LogOut } from "lucide-react";
import { NavSection, SECTION_LABELS } from "@/components/Sidebar";

interface TopBarProps {
  section: NavSection;
  apiHealthy: boolean | null;
  orgName?: string | null;
  userRole?: string | null;
  isDemo?: boolean;
  onLogout?: () => void;
}

export default function TopBar({
  section,
  apiHealthy,
  orgName,
  userRole,
  isDemo,
  onLogout,
}: TopBarProps) {
  const title = SECTION_LABELS[section];

  return (
    <header className="flex h-16 shrink-0 items-center justify-between border-b border-slate-200/80 bg-white/85 px-6 backdrop-blur">
      <div className="min-w-0">
        <div className="flex items-center gap-1 text-[11px] text-slate-500">
          <span>LedgerGuard</span>
          <ChevronRight className="h-3 w-3 text-slate-400" />
          <span className="font-medium text-slate-700">{title}</span>
        </div>
        <h1 className="truncate text-lg font-semibold leading-tight text-[#0B1026]">
          {title}
        </h1>
      </div>

      <div className="flex shrink-0 items-center gap-2.5">
        {apiHealthy === false && (
          <span className="inline-flex items-center gap-1.5 rounded-md border border-red-200 bg-red-50 px-2.5 py-1 text-[11px] font-medium text-red-800">
            <AlertTriangle className="h-3.5 w-3.5" />
            Backend unreachable
          </span>
        )}
        <span className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-semibold text-slate-700">
          {isDemo ? "Demo workspace" : orgName || "Workspace"}
          {userRole ? ` · ${userRole}` : ""}
        </span>
        {onLogout && (
          <button
            type="button"
            onClick={onLogout}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
          >
            <LogOut className="h-3 w-3" />
            <span>Sign out</span>
          </button>
        )}
      </div>
    </header>
  );
}
