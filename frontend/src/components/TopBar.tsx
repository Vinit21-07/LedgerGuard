"use client";

import { AlertTriangle, ChevronRight, LogOut, Menu } from "lucide-react";
import { NavSection, SECTION_LABELS } from "@/components/Sidebar";

interface TopBarProps {
  section: NavSection;
  apiHealthy: boolean | null;
  orgName?: string | null;
  userRole?: string | null;
  isDemo?: boolean;
  onLogout?: () => void;
  onOpenMenu?: () => void;
}

export default function TopBar({
  section,
  apiHealthy,
  orgName,
  userRole,
  isDemo,
  onLogout,
  onOpenMenu,
}: TopBarProps) {
  const title = SECTION_LABELS[section];

  return (
    <header className="flex h-14 sm:h-16 shrink-0 items-center justify-between gap-2 border-b border-slate-200/80 bg-white/85 px-3 sm:px-6 backdrop-blur">
      <div className="flex min-w-0 items-center gap-2">
        {onOpenMenu && (
          <button
            type="button"
            onClick={onOpenMenu}
            aria-label="Open navigation menu"
            className="inline-flex md:hidden shrink-0 items-center justify-center rounded-md border border-slate-200 bg-white p-1.5 text-slate-700 hover:bg-slate-50"
          >
            <Menu className="h-5 w-5" />
          </button>
        )}
        <div className="min-w-0">
          <div className="hidden sm:flex items-center gap-1 text-[11px] text-slate-500">
            <span>PayParakh</span>
            <ChevronRight className="h-3 w-3 text-slate-400" />
            <span className="font-medium text-slate-700">{title}</span>
          </div>
          <h1 className="truncate text-base sm:text-lg font-semibold leading-tight text-[#0B1026]">
            {title}
          </h1>
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-1.5 sm:gap-2.5">
        {apiHealthy === false && (
          <span className="inline-flex items-center gap-1 rounded-md border border-red-200 bg-red-50 px-2 py-1 text-[11px] font-medium text-red-800">
            <AlertTriangle className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Server unreachable</span>
          </span>
        )}
        <div className="hidden sm:flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-2.5 py-1">
          <span
            aria-hidden="true"
            className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#0B1026] text-[10px] font-bold uppercase text-white"
          >
            {(isDemo ? "D" : orgName || "W").trim().charAt(0)}
          </span>
          <div className="min-w-0 leading-tight">
            <div className="max-w-[160px] lg:max-w-[220px] truncate text-[11px] font-semibold text-slate-900">
              {isDemo ? "Demo workspace" : orgName || "Workspace"}
            </div>
            {userRole && (
              <div className="text-[10px] capitalize text-slate-500">
                {userRole}
              </div>
            )}
          </div>
        </div>
        {onLogout && (
          <button
            type="button"
            onClick={onLogout}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2 sm:px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
          >
            <LogOut className="h-3.5 w-3.5 sm:h-3 sm:w-3" />
            <span className="hidden sm:inline">Sign out</span>
          </button>
        )}
      </div>
    </header>
  );
}
