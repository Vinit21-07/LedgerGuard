"use client";

import Logo from "@/components/Logo";
import {
  BarChart3,
  FileSpreadsheet,
  FileText,
  FolderOpen,
  History,
  LayoutDashboard,
  Settings,
} from "lucide-react";

export type NavSection =
  | "overview"
  | "invoice-audit"
  | "contract-review"
  | "documents"
  | "reports"
  | "audit-log"
  | "settings";

interface SidebarProps {
  active: NavSection;
  onSelect: (section: NavSection) => void;
  documentCount: number;
  openFindingsCount: number;
  apiHealthy?: boolean | null;
  workspaceId?: string | null;
}

const NAV_ITEMS: {
  id: NavSection;
  label: string;
  icon: typeof LayoutDashboard;
}[] = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "invoice-audit", label: "Invoice Audit", icon: FileSpreadsheet },
  { id: "contract-review", label: "Contract Review", icon: FileText },
  { id: "documents", label: "Documents", icon: FolderOpen },
  { id: "reports", label: "Reports", icon: BarChart3 },
  { id: "audit-log", label: "Audit Log", icon: History },
  { id: "settings", label: "Settings", icon: Settings },
];

export const SECTION_LABELS: Record<NavSection, string> = {
  overview: "Overview",
  "invoice-audit": "Invoice Audit",
  "contract-review": "Contract Review",
  documents: "Documents",
  reports: "Reports",
  "audit-log": "Audit Log",
  settings: "Settings",
};

export default function Sidebar({
  active,
  onSelect,
  documentCount,
  openFindingsCount,
}: SidebarProps) {
  return (
    <aside className="flex w-56 shrink-0 flex-col bg-[#0B1026] text-slate-200 border-r border-white/10">
      {/* Brand Logo */}
      <div className="border-b border-white/10 px-4 py-4">
        <Logo
          variant="dark"
          subtitle="Contract & Invoice Risk Screening"
        />
      </div>

      {/* Navigation */}
      <nav className="flex-1 space-y-1 p-3" aria-label="Main navigation">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const isActive = active === item.id;
          const badge =
            item.id === "documents" && documentCount > 0
              ? String(documentCount)
              : item.id === "reports" && openFindingsCount > 0
              ? String(openFindingsCount)
              : null;

          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelect(item.id)}
              style={
                isActive
                  ? {
                      background: "linear-gradient(90deg, #2F6BFF 0%, #7C4DFF 100%)",
                      boxShadow: "0 4px 14px -4px rgba(47, 107, 255, 0.55)",
                    }
                  : undefined
              }
              className={`flex w-full items-center justify-between rounded-md px-3 py-2 text-left text-[13px] font-medium transition-colors ${
                isActive
                  ? "text-white"
                  : "text-slate-300 hover:bg-white/10 hover:text-white"
              }`}
            >
              <span className="flex items-center gap-2.5 truncate">
                <Icon className="h-4 w-4 shrink-0" strokeWidth={1.9} />
                <span className="truncate">{item.label}</span>
              </span>
              {badge && (
                <span
                  className={`rounded px-1.5 py-0.5 text-[10px] font-semibold tabular-nums ${
                    isActive
                      ? "bg-white/20 text-white"
                      : "bg-white/10 text-slate-200"
                  }`}
                >
                  {badge}
                </span>
              )}
            </button>
          );
        })}
      </nav>
    </aside>
  );
}
