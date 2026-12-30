"use client";

import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertCircle,
  CheckCircle2,
  Circle,
  Database,
  Download,
  FileCheck2,
  FileSpreadsheet,
  FileText,
  RefreshCw,
} from "lucide-react";
import { DocumentSummary, formatBytes, getSampleDownloadUrl, Severity } from "@/lib/api";
import { formatINRDiff } from "@/lib/format";
import { NavSection } from "@/components/Sidebar";
import SeverityBadge from "@/components/SeverityBadge";

export interface DerivedFindingRow {
  id: string;
  documentId: string;
  documentName: string;
  category: "Invoice Audit" | "Contract Review";
  title: string;
  severity: Severity;
  detail: string;
  page: number | null;
  status: "open" | "accepted" | "dismissed";
}

export interface WorkspaceStats {
  documentsProcessed: number;
  openFindings: number;
  invoiceDiscrepancies: number;
  contractClausesFlagged: number;
  invoicesToHold: number;
  holdTotalDiff: string | null;
  contractsToReview: number;
}

export function inferDocumentType(filename: string): string {
  const lower = filename.toLowerCase();
  if (lower.includes("invoice") || lower.includes("inv_")) return "Invoice";
  if (lower.includes("po_") || lower.includes("purchase")) return "Purchase Order";
  if (lower.includes("agreement") || lower.includes("contract")) return "Contract";
  return "PDF Document";
}

export function formatDate(iso: string): string {
  const hasTz = /[zZ]|[+-]\d{2}:\d{2}$/.test(iso);
  const d = new Date(hasTz ? iso : `${iso}Z`);
  if (Number.isNaN(d.getTime())) return iso;
  return (
    d.toLocaleString("en-IN", {
      timeZone: "Asia/Kolkata",
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: true,
    }) + " IST"
  );
}

function CountUpNumber({ target }: { target: number }) {
  const [display, setDisplay] = useState(target);

  useEffect(() => {
    if (typeof window === "undefined") {
      setDisplay(target);
      return;
    }
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced || target === 0) {
      setDisplay(target);
      return;
    }
    let raf = 0;
    const duration = 520;
    const start = performance.now();
    const tick = (now: number) => {
      const progress = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - progress, 3);
      setDisplay(Math.round(target * eased));
      if (progress < 1) {
        raf = requestAnimationFrame(tick);
      }
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target]);

  return <>{display}</>;
}

const SEVERITY_ORDER: Record<Severity, number> = {
  critical: 0,
  high: 1,
  medium: 2,
  low: 3,
  info: 4,
};

// Keep severity colors clearly distinct from decorative palette
const SEVERITY_COLORS: Record<string, string> = {
  Critical: "#dc2626",
  High: "#ea580c",
  Medium: "#d97706",
  Low: "#2F6BFF",
};

const TYPE_COLORS = ["#2F6BFF", "#7C4DFF"];

interface OverviewViewProps {
  stats: WorkspaceStats;
  reportRows: DerivedFindingRow[];
  documents: DocumentSummary[];
  isLoading: boolean;
  isLoadingStats: boolean;
  isLoadingDemo: boolean;
  error: string | null;
  onRetry: () => void;
  onNavigate: (section: NavSection) => void;
  onOpenDocument: (docId: string) => void;
  onLoadDemoData: () => void;
  hasExportedReport?: boolean;
}

export default function OverviewView({
  stats,
  reportRows,
  documents,
  isLoading,
  isLoadingStats,
  isLoadingDemo,
  error,
  onRetry,
  onNavigate,
  onOpenDocument,
  onLoadDemoData,
  hasExportedReport = false,
}: OverviewViewProps) {
  const issueRows = reportRows.filter((r) => r.severity !== "info");

  const severityData = [
    { name: "Critical", count: issueRows.filter((r) => r.severity === "critical").length },
    { name: "High", count: issueRows.filter((r) => r.severity === "high").length },
    { name: "Medium", count: issueRows.filter((r) => r.severity === "medium").length },
    { name: "Low", count: issueRows.filter((r) => r.severity === "low").length },
  ];

  const typeData = [
    {
      name: "Invoice Audit",
      count: issueRows.filter((r) => r.category === "Invoice Audit").length,
    },
    {
      name: "Contract Review",
      count: issueRows.filter((r) => r.category === "Contract Review").length,
    },
  ];

  const needsAttention = [...issueRows]
    .sort((a, b) => SEVERITY_ORDER[a.severity] - SEVERITY_ORDER[b.severity])
    .slice(0, 8);

  const kpis: {
    label: string;
    value: number;
    displayOverride?: string;
    sub: string;
    target: NavSection;
    icon: typeof FileCheck2;
    iconBg: string;
  }[] = [
    {
      label: "Invoices to Hold",
      value: stats.invoicesToHold,
      sub: "Invoices with high or critical findings",
      target: "invoice-audit",
      icon: AlertCircle,
      iconBg: "#dc2626",
    },
    {
      label: "Total Difference",
      value: 0,
      displayOverride: stats.holdTotalDiff
        ? formatINRDiff(stats.holdTotalDiff)
        : "₹0.00",
      sub: "Across held invoices vs PO",
      target: "invoice-audit",
      icon: FileSpreadsheet,
      iconBg: "#ea580c",
    },
    {
      label: "Contracts to Review",
      value: stats.contractsToReview,
      sub: "Agreements with flagged clauses",
      target: "contract-review",
      icon: FileText,
      iconBg: "#7C4DFF",
    },
    {
      label: "Documents Processed",
      value: stats.documentsProcessed,
      sub: "Active workspace files",
      target: "documents",
      icon: FileCheck2,
      iconBg: "#2F6BFF",
    },
  ];

  return (
    <div className="space-y-4">
      {/* Compact toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-slate-600">
          Live metrics computed from your workspace documents. Screening output is not legal or tax advice.
        </p>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onLoadDemoData}
            disabled={isLoadingDemo || isLoading}
            style={{
              background: "linear-gradient(90deg, #2F6BFF 0%, #7C4DFF 100%)",
            }}
            className="inline-flex items-center gap-1.5 rounded-md px-3.5 py-1.5 text-xs font-medium text-white shadow-sm hover:opacity-95 disabled:opacity-50"
          >
            <Database className="h-3.5 w-3.5" />
            <span>{isLoadingDemo ? "Loading…" : "Load demo data"}</span>
          </button>
          <button
            type="button"
            onClick={onRetry}
            disabled={isLoading || isLoadingStats}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-800"
        >
          <span>
            <strong className="font-semibold">Error loading overview: </strong>
            {error}
          </span>
          <button
            type="button"
            onClick={onRetry}
            className="rounded border border-red-300 bg-white px-2.5 py-1 text-xs font-medium text-red-800 hover:bg-red-100"
          >
            Retry
          </button>
        </div>
      )}

      {/* 4 Glass-style KPI Cards leading with hold verdict metrics */}
      <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
        {kpis.map((kpi) => {
          const Icon = kpi.icon;
          return (
            <button
              key={kpi.label}
              type="button"
              onClick={() => onNavigate(kpi.target)}
              className="lg-glass-card lg-tilt-card group rounded-xl px-4 py-3.5 text-left transition-transform duration-200 hover:-translate-y-0.5 hover:[transform:perspective(700px)_rotateX(3deg)_rotateY(-2deg)]"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="text-[11px] font-medium uppercase tracking-wide text-slate-500">
                  {kpi.label}
                </div>
                <span
                  className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-white shadow-sm"
                  style={{ backgroundColor: kpi.iconBg }}
                >
                  <Icon className="h-4 w-4" strokeWidth={2} />
                </span>
              </div>
              <div className="mt-1.5 text-2xl sm:text-3xl font-semibold tabular-nums text-[#0B1026]">
                {isLoading || isLoadingStats ? (
                  <span
                    aria-label="Loading metric"
                    className="inline-block h-8 w-24 animate-pulse rounded bg-slate-200"
                  />
                ) : kpi.displayOverride ? (
                  <span className="font-mono text-xl sm:text-2xl">
                    {kpi.displayOverride}
                  </span>
                ) : (
                  <CountUpNumber target={kpi.value} />
                )}
              </div>
              <div className="mt-0.5 text-[11px] text-slate-500">{kpi.sub}</div>
            </button>
          );
        })}
      </div>

      {/* First-run checklist & downloadable synthetic sample files */}
      <div className="grid gap-3.5 lg:grid-cols-12">
        <div className="lg-glass-card rounded-xl px-4 py-3 lg:col-span-7">
          <div className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-slate-600">
            First-run checklist
          </div>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 text-xs">
            {[
              {
                label: "Upload PO",
                done: documents.some((d) => {
                  const n = d.original_filename.toLowerCase();
                  return n.includes("po_") || n.includes("purchase");
                }),
                target: "documents" as NavSection,
              },
              {
                label: "Upload invoice",
                done: documents.some((d) => {
                  const n = d.original_filename.toLowerCase();
                  return n.includes("inv_") || n.includes("invoice");
                }),
                target: "documents" as NavSection,
              },
              {
                label: "Review findings",
                done: issueRows.length > 0,
                target: "reports" as NavSection,
              },
              {
                label: "Export report",
                done: hasExportedReport,
                target: "reports" as NavSection,
              },
            ].map((step) => (
              <button
                key={step.label}
                type="button"
                onClick={() => onNavigate(step.target)}
                className={`flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-left text-[11px] font-medium ${
                  step.done
                    ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                    : "border-slate-200 bg-white text-slate-700 hover:border-[#2F6BFF]"
                }`}
              >
                {step.done ? (
                  <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-600" />
                ) : (
                  <Circle className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                )}
                <span className="truncate">{step.label}</span>
              </button>
            ))}
          </div>
        </div>

        <div className="lg-glass-card rounded-xl px-4 py-3 lg:col-span-5">
          <div className="mb-2 flex items-center justify-between">
            <span className="text-[11px] font-semibold uppercase tracking-wide text-slate-600">
              Synthetic sample files
            </span>
            <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-900">
              Demo data
            </span>
          </div>
          <div className="flex flex-wrap gap-2">
            {(
              [
                ["po", "Sample PO"],
                ["invoice", "Sample Invoice"],
                ["contract", "Sample Contract"],
              ] as const
            ).map(([key, label]) => (
              <a
                key={key}
                href={getSampleDownloadUrl(key)}
                download
                className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-[11px] font-medium text-slate-700 hover:border-[#2F6BFF] hover:text-[#2F6BFF]"
              >
                <Download className="h-3 w-3" />
                <span>{label}</span>
              </a>
            ))}
          </div>
        </div>
      </div>

      {/* Welcome screen for new users with 2 clear choices */}
      {!isLoading && documents.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-6 sm:p-8 shadow-sm space-y-6">
          <div className="text-center max-w-lg mx-auto">
            <h2 className="text-lg sm:text-xl font-bold text-[#0B1026]">
              Welcome to PayParakh
            </h2>
            <p className="mt-1.5 text-sm text-slate-600">
              Choose what you want to do first. You can upload a PDF or photo, confirm the details, and get a clear recommendation.
            </p>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 max-w-2xl mx-auto">
            <button
              type="button"
              onClick={() => onNavigate("new-check")}
              className="group flex flex-col items-start rounded-xl border-2 border-slate-200 bg-slate-50/70 p-5 text-left transition-all hover:border-indigo-500 hover:bg-indigo-50/60"
            >
              <span className="flex h-10 w-10 items-center justify-center rounded-lg bg-indigo-700 text-white shadow-sm">
                <FileSpreadsheet className="h-5 w-5" />
              </span>
              <span className="mt-3 text-base font-semibold text-[#0B1026]">
                Check an invoice
              </span>
              <span className="mt-1 text-xs text-slate-600">
                Upload a PO and invoice side by side, confirm the extracted totals, and see whether to hold or review.
              </span>
            </button>

            <button
              type="button"
              onClick={() => onNavigate("contract-review")}
              className="group flex flex-col items-start rounded-xl border-2 border-slate-200 bg-slate-50/70 p-5 text-left transition-all hover:border-violet-500 hover:bg-violet-50/60"
            >
              <span className="flex h-10 w-10 items-center justify-center rounded-lg bg-violet-700 text-white shadow-sm">
                <FileText className="h-5 w-5" />
              </span>
              <span className="mt-3 text-base font-semibold text-[#0B1026]">
                Review a contract
              </span>
              <span className="mt-1 text-xs text-slate-600">
                Upload a vendor agreement to flag payment, renewal, termination, and liability clauses to discuss with a lawyer.
              </span>
            </button>
          </div>

          <div className="flex flex-wrap items-center justify-center gap-2 pt-1">
            <button
              type="button"
              onClick={onLoadDemoData}
              disabled={isLoadingDemo}
              style={{
                background: "linear-gradient(90deg, #2F6BFF 0%, #7C4DFF 100%)",
              }}
              className="rounded-md px-3.5 py-1.5 text-xs font-medium text-white hover:opacity-95 disabled:opacity-50"
            >
              {isLoadingDemo ? "Loading…" : "Try with demo data"}
            </button>
            <button
              type="button"
              onClick={() => onNavigate("documents")}
              className="rounded-md border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Go to Documents
            </button>
          </div>
        </div>
      ) : (
        <>
          {/* Animated Colourful Recharts Charts */}
          <div className="grid gap-3.5 lg:grid-cols-2">
            <div className="lg-glass-card rounded-xl p-4">
              <div className="mb-2 flex items-center justify-between">
                <h2 className="text-xs font-semibold uppercase tracking-wide text-[#0B1026]">
                  Findings by Severity
                </h2>
                <span className="text-[11px] text-slate-500">
                  {issueRows.length} open
                </span>
              </div>
              <div className="h-48 w-full">
                {isLoadingStats ? (
                  <div className="flex h-full items-center justify-center text-xs text-slate-400">
                    Loading chart data…
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={severityData}
                      margin={{ top: 8, right: 8, left: -20, bottom: 0 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                      <XAxis dataKey="name" tick={{ fontSize: 11, fill: "#475569" }} axisLine={{ stroke: "#cbd5e1" }} tickLine={false} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#475569" }} axisLine={false} tickLine={false} />
                      <Tooltip
                        contentStyle={{
                          fontSize: 12,
                          borderRadius: 8,
                          border: "1px solid #cbd5e1",
                        }}
                      />
                      <Bar
                        dataKey="count"
                        radius={[6, 6, 0, 0]}
                        maxBarSize={46}
                        isAnimationActive
                        animationDuration={650}
                      >
                        {severityData.map((entry) => (
                          <Cell
                            key={entry.name}
                            fill={SEVERITY_COLORS[entry.name] ?? "#2F6BFF"}
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </div>
            </div>

            <div className="lg-glass-card rounded-xl p-4">
              <div className="mb-2 flex items-center justify-between">
                <h2 className="text-xs font-semibold uppercase tracking-wide text-[#0B1026]">
                  Findings by Type
                </h2>
                <span className="text-[11px] text-slate-500">
                  Live breakdown
                </span>
              </div>
              <div className="h-48 w-full">
                {isLoadingStats ? (
                  <div className="flex h-full items-center justify-center text-xs text-slate-400">
                    Loading chart data…
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={typeData}
                      margin={{ top: 8, right: 8, left: -20, bottom: 0 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                      <XAxis dataKey="name" tick={{ fontSize: 11, fill: "#475569" }} axisLine={{ stroke: "#cbd5e1" }} tickLine={false} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#475569" }} axisLine={false} tickLine={false} />
                      <Tooltip
                        contentStyle={{
                          fontSize: 12,
                          borderRadius: 8,
                          border: "1px solid #cbd5e1",
                        }}
                      />
                      <Bar
                        dataKey="count"
                        radius={[6, 6, 0, 0]}
                        maxBarSize={68}
                        isAnimationActive
                        animationDuration={650}
                      >
                        {typeData.map((entry, idx) => (
                          <Cell
                            key={entry.name}
                            fill={TYPE_COLORS[idx % TYPE_COLORS.length]}
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </div>
            </div>
          </div>

          {/* Solid white readable tables */}
          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
            <div className="flex items-center justify-between border-b border-slate-200 bg-white px-4 py-2.5">
              <h2 className="text-xs font-semibold uppercase tracking-wide text-[#0B1026]">
                Needs Attention (sorted by severity)
              </h2>
              <button
                type="button"
                onClick={() => onNavigate("reports")}
                className="text-xs font-medium text-[#2F6BFF] hover:underline"
              >
                View all ({issueRows.length})
              </button>
            </div>
            {needsAttention.length === 0 ? (
              <div className="p-6 text-center text-xs text-slate-500">
                {isLoadingStats
                  ? "Evaluating findings…"
                  : "No open discrepancies or flagged clauses."}
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs bg-white">
                  <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                    <tr>
                      <th className="px-3 py-2 w-24">Severity</th>
                      <th className="px-3 py-2 w-32">Type</th>
                      <th className="px-3 py-2">Finding</th>
                      <th className="px-3 py-2 w-48">Document</th>
                      <th className="px-3 py-2 w-12">Page</th>
                      <th className="px-3 py-2 w-16 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 bg-white">
                    {needsAttention.map((row) => (
                      <tr key={row.id} className="hover:bg-slate-50">
                        <td className="px-3 py-2 whitespace-nowrap">
                          <SeverityBadge severity={row.severity} />
                        </td>
                        <td className="px-3 py-2 whitespace-nowrap text-slate-600">
                          {row.category}
                        </td>
                        <td className="px-3 py-2">
                          <span className="font-medium text-slate-900">
                            {row.title}
                          </span>
                        </td>
                        <td className="px-3 py-2 truncate max-w-[180px] text-slate-600">
                          {row.documentName}
                        </td>
                        <td className="px-3 py-2 tabular-nums text-slate-600">
                          {row.page ?? "—"}
                        </td>
                        <td className="px-3 py-2 text-right">
                          <button
                            type="button"
                            onClick={() => onOpenDocument(row.documentId)}
                            className="font-medium text-[#2F6BFF] hover:underline"
                          >
                            Open
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
            <div className="flex items-center justify-between border-b border-slate-200 bg-white px-4 py-2.5">
              <h2 className="text-xs font-semibold uppercase tracking-wide text-[#0B1026]">
                Recent Documents
              </h2>
              <button
                type="button"
                onClick={() => onNavigate("documents")}
                className="text-xs font-medium text-[#2F6BFF] hover:underline"
              >
                Manage documents
              </button>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs bg-white">
                <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-3 py-2">Document</th>
                    <th className="px-3 py-2">Type</th>
                    <th className="px-3 py-2">Pages</th>
                    <th className="px-3 py-2">Size</th>
                    <th className="px-3 py-2">Uploaded (IST)</th>
                    <th className="px-3 py-2">Status</th>
                    <th className="px-3 py-2 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 bg-white">
                  {documents.slice(0, 6).map((doc) => (
                    <tr key={doc.id} className="hover:bg-slate-50">
                      <td className="px-3 py-2 font-medium text-slate-900">
                        {doc.original_filename}
                      </td>
                      <td className="px-3 py-2 text-slate-600">
                        {inferDocumentType(doc.original_filename)}
                      </td>
                      <td className="px-3 py-2 tabular-nums text-slate-600">
                        {doc.page_count}
                      </td>
                      <td className="px-3 py-2 tabular-nums text-slate-600">
                        {formatBytes(doc.file_size_bytes)}
                      </td>
                      <td className="px-3 py-2 whitespace-nowrap text-slate-600">
                        {formatDate(doc.created_at)}
                      </td>
                      <td className="px-3 py-2">
                        <span className="inline-flex rounded border border-slate-200 bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium capitalize text-slate-700">
                          {doc.status}
                        </span>
                      </td>
                      <td className="px-3 py-2 text-right">
                        <button
                          type="button"
                          onClick={() => onOpenDocument(doc.id)}
                          className="font-medium text-[#2F6BFF] hover:underline"
                        >
                          Open
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
