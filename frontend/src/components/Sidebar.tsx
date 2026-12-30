"use client";

import Logo from "@/components/Logo";
import {
  BarChart3,
  Building2,
  FileCheck2,
  FileSpreadsheet,
  FileText,
  FolderOpen,
  History,
  LayoutDashboard,
  Settings,
  X,
} from "lucide-react";

export type NavSection =
  | "overview"
  | "new-check"
  | "invoice-audit"
  | "contract-review"
  | "documents"
  | "vendors"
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
  mobileOpen?: boolean;
  onCloseMobile?: () => void;
}

const NAV_ITEMS: {
  id: NavSection;
  label: string;
  icon: typeof LayoutDashboard;
}[] = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "new-check", label: "New Check", icon: FileCheck2 },
  { id: "invoice-audit", label: "Invoice Audit", icon: FileSpreadsheet },
  { id: "contract-review", label: "Contract Review", icon: FileText },
  { id: "documents", label: "Documents", icon: FolderOpen },
  { id: "vendors", label: "Vendors", icon: Building2 },
  { id: "reports", label: "Reports", icon: BarChart3 },
  { id: "audit-log", label: "Audit Log", icon: History },
  { id: "settings", label: "Settings", icon: Settings },
];

export const SECTION_LABELS: Record<NavSection, string> = {
  overview: "Overview",
  "new-check": "New Check",
  "invoice-audit": "Invoice Audit",
  "contract-review": "Contract Review",
  documents: "Documents",
  vendors: "Vendors",
  reports: "Reports",
  "audit-log": "Audit Log",
  settings: "Settings",
};

export default function Sidebar({
  active,
  onSelect,
  documentCount,
  openFindingsCount,
  mobileOpen = false,
  onCloseMobile,
}: SidebarProps) {
  const handleSelect = (section: NavSection) => {
    onSelect(section);
    onCloseMobile?.();
  };

  const navContent = (showCloseButton: boolean) => (
    <div className="flex h-full w-64 md:w-56 flex-col bg-[#0B1026] text-slate-200 border-r border-white/10">
      {/* Brand Logo */}
      <div className="flex items-center justify-between border-b border-white/10 px-4 py-4">
        <Logo variant="dark" subtitle="Parakho, phir pay karo" />
        {showCloseButton && (
          <button
            type="button"
            onClick={onCloseMobile}
            aria-label="Close navigation menu"
            className="rounded-md p-1.5 text-slate-300 hover:bg-white/10 hover:text-white"
          >
            <X className="h-5 w-5" />
          </button>
        )}
      </div>

      {/* Navigation */}
      <nav className="flex-1 overflow-y-auto space-y-1 p-3" aria-label="Main navigation">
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
              onClick={() => handleSelect(item.id)}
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
    </div>
  );

  return (
    <>
      {/* Desktop persistent sidebar */}
      <aside className="hidden md:flex shrink-0">{navContent(false)}</aside>

      {/* Mobile slide-over menu drawer */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-50 flex md:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Navigation menu"
        >
          <div
            className="fixed inset-0 bg-slate-950/60 backdrop-blur-[1px]"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="relative z-10 flex h-full shrink-0 shadow-2xl">
            {navContent(true)}
          </aside>
        </div>
      )}
    </>
  );
}
