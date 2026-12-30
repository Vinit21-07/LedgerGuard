"use client";

import { useState } from "react";
import { DerivedFindingRow } from "@/components/OverviewView";
import SeverityBadge from "@/components/SeverityBadge";
import { Severity } from "@/lib/api";

interface ReportsViewProps {
  rows: DerivedFindingRow[];
  isLoading: boolean;
  isExporting: boolean;
  error: string | null;
  onRetry: () => void;
  onExportPdf: () => void;
  onOpenDocument: (docId: string) => void;
}

export default function ReportsView({
  rows,
  isLoading,
  isExporting,
  error,
  onRetry,
  onExportPdf,
  onOpenDocument,
}: ReportsViewProps) {
  const [severityFilter, setSeverityFilter] = useState<Severity | "all">("all");
  const [categoryFilter, setCategoryFilter] = useState<
    "all" | "Invoice Audit" | "Contract Review"
  >("all");

  // Keep passed checks (severity === "info") strictly separate from finding counts.
  const issueRows = rows.filter((r) => r.severity !== "info");
  const passedRows = rows.filter((r) => r.severity === "info");

  const filtered = issueRows.filter((r) => {
    if (severityFilter !== "all" && r.severity !== severityFilter) return false;
    if (categoryFilter !== "all" && r.category !== categoryFilter) return false;
    return true;
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Reports</h1>
          <p className="text-sm text-slate-500">
            Consolidated findings across all invoice audits and contract reviews derived from database documents.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={onExportPdf}
            disabled={isExporting || isLoading}
            className="rounded-md bg-indigo-700 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-800 disabled:opacity-50"
          >
            {isExporting ? "Exporting PDF…" : "Export PDF Report"}
          </button>
          <button
            type="button"
            onClick={onRetry}
            disabled={isLoading}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            {isLoading ? "Loading…" : "Refresh"}
          </button>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
        >
          <strong>Failed to load report findings: </strong>
          {error}
        </div>
      )}

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-white px-4 py-3 text-xs">
        <label className="flex items-center gap-2 text-slate-600">
          <span>Category:</span>
          <select
            value={categoryFilter}
            onChange={(e) =>
              setCategoryFilter(
                e.target.value as "all" | "Invoice Audit" | "Contract Review"
              )
            }
            className="rounded border border-slate-300 bg-white px-2 py-1 text-slate-800"
          >
            <option value="all">All</option>
            <option value="Invoice Audit">Invoice Audit</option>
            <option value="Contract Review">Contract Review</option>
          </select>
        </label>

        <label className="flex items-center gap-2 text-slate-600">
          <span>Severity:</span>
          <select
            value={severityFilter}
            onChange={(e) =>
              setSeverityFilter(e.target.value as Severity | "all")
            }
            className="rounded border border-slate-300 bg-white px-2 py-1 text-slate-800"
          >
            <option value="all">All</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>
        </label>

        <span className="ml-auto text-slate-500">
          Showing <strong>{filtered.length}</strong> of {issueRows.length} findings
          {passedRows.length > 0 && (
            <> · <span className="text-emerald-700">{passedRows.length} passed checks</span></>
          )}
        </span>
      </div>

      <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
        {isLoading ? (
          <div className="space-y-3 p-5" aria-label="Loading report findings">
            {[0, 1, 2].map((i) => (
              <div
                key={i}
                className="flex items-center justify-between gap-4 border-b border-slate-100 pb-3 last:border-0 last:pb-0"
              >
                <div className="h-4 w-20 animate-pulse rounded bg-slate-200" />
                <div className="h-4 w-56 animate-pulse rounded bg-slate-200" />
                <div className="h-4 w-24 animate-pulse rounded bg-slate-200" />
              </div>
            ))}
          </div>
        ) : error && filtered.length === 0 ? (
          <div className="p-8 text-center text-xs text-slate-500">
            Could not display report findings right now. Use Refresh above to try again.
          </div>
        ) : filtered.length === 0 ? (
          <div className="p-10 text-center">
            <p className="text-sm font-medium text-slate-800">
              No findings match the current view
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Upload or generate documents to screen invoices and contracts.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-4 py-2.5">Severity</th>
                  <th className="px-4 py-2.5">Category</th>
                  <th className="px-4 py-2.5">Finding</th>
                  <th className="px-4 py-2.5">Document</th>
                  <th className="px-4 py-2.5">Page</th>
                  <th className="px-4 py-2.5 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.map((row) => (
                  <tr key={row.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 whitespace-nowrap">
                      <SeverityBadge severity={row.severity} />
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap text-xs text-slate-600">
                      {row.category}
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-900">
                        {row.title}
                      </div>
                      <div className="text-xs text-slate-500">{row.detail}</div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-700">
                      {row.documentName}
                    </td>
                    <td className="px-4 py-3 tabular-nums text-xs text-slate-600">
                      {row.page ?? "—"}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => onOpenDocument(row.documentId)}
                        className="text-xs font-medium text-indigo-700 hover:text-indigo-900"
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

      {/* Passed Checks (excluded from finding counts everywhere) */}
      {!isLoading && passedRows.length > 0 && (
        <div className="overflow-hidden rounded-lg border border-emerald-200 bg-white">
          <div className="flex items-center justify-between border-b border-emerald-100 bg-emerald-50/70 px-4 py-2.5">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-emerald-900">
              Passed Checks ({passedRows.length})
            </h2>
            <span className="text-[11px] text-emerald-700">
              Excluded from open finding counts
            </span>
          </div>
          <ul className="divide-y divide-slate-100 text-xs">
            {passedRows.map((row) => (
              <li
                key={row.id}
                className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5"
              >
                <div>
                  <span className="mr-2 inline-flex rounded border border-emerald-300 bg-emerald-50 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-emerald-800">
                    Passed
                  </span>
                  <span className="font-medium text-slate-900">{row.title}</span>
                  <span className="ml-2 text-slate-500">{row.detail}</span>
                </div>
                <span className="text-slate-400">{row.documentName}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
