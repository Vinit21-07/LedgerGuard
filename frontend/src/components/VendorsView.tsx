"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Building2, RefreshCw, TrendingUp } from "lucide-react";
import { fetchVendors, VendorSummary } from "@/lib/api";
import { formatINR, formatINRDiff } from "@/lib/format";

interface VendorsViewProps {
  onOpenDocument?: (docId: string) => void;
}

export default function VendorsView({ onOpenDocument }: VendorsViewProps) {
  const [vendors, setVendors] = useState<VendorSummary[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expandedKey, setExpandedKey] = useState<string | null>(null);

  const load = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const data = await fetchVendors();
      setVendors(data);
      if (data.length > 0 && !expandedKey) {
        setExpandedKey(data[0].gstin_key);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load vendors.");
    } finally {
      setIsLoading(false);
    }
  }, [expandedKey]);

  useEffect(() => {
    void load();
  }, [load]);

  const totalAlerts = vendors.reduce((sum, v) => sum + v.price_alert_count, 0);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Vendors</h1>
          <p className="text-sm text-slate-500">
            Invoices grouped by supplier GSTIN with totals, flagged counts, and unit-price changes over time.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void load()}
          disabled={isLoading}
          className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${isLoading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {totalAlerts > 0 && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-xs text-amber-950"
        >
          <TrendingUp className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
          <div>
            <strong>
              {totalAlerts} unit-price increase alert{totalAlerts === 1 ? "" : "s"}
            </strong>{" "}
            detected compared to each vendor&apos;s previous invoice. Review highlighted vendors below.
          </div>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800"
        >
          <strong>Failed to load vendors: </strong>
          {error}
        </div>
      )}

      {isLoading ? (
        <div className="space-y-3" aria-label="Loading vendors">
          {[0, 1].map((i) => (
            <div
              key={i}
              className="rounded-xl border border-slate-200 bg-white p-5 space-y-3"
            >
              <div className="h-5 w-48 animate-pulse rounded bg-slate-200" />
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                {[0, 1, 2, 3].map((j) => (
                  <div key={j} className="h-10 animate-pulse rounded bg-slate-100" />
                ))}
              </div>
            </div>
          ))}
        </div>
      ) : vendors.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center">
          <Building2 className="mx-auto h-7 w-7 text-slate-400" />
          <p className="mt-2 text-sm font-semibold text-slate-800">
            No vendors found yet
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Upload invoices on the Documents page to group them by supplier GSTIN and track price changes.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {vendors.map((v) => {
            const isOpen = expandedKey === v.gstin_key;
            return (
              <section
                key={v.gstin_key}
                className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm"
              >
                <button
                  type="button"
                  onClick={() => setExpandedKey(isOpen ? null : v.gstin_key)}
                  className="flex w-full flex-wrap items-center justify-between gap-4 px-4 py-4 text-left hover:bg-slate-50/70 sm:px-5"
                >
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="truncate text-sm font-semibold text-slate-900">
                        {v.supplier_name}
                      </h2>
                      {v.price_alert_count > 0 && (
                        <span className="inline-flex items-center gap-1 rounded border border-amber-300 bg-amber-100 px-2 py-0.5 text-[10px] font-bold uppercase text-amber-900">
                          <AlertTriangle className="h-3 w-3" />
                          {v.price_alert_count} Price increase
                          {v.price_alert_count === 1 ? "" : "s"}
                        </span>
                      )}
                    </div>
                    <p className="mt-0.5 font-mono text-xs text-slate-500">
                      GSTIN: {v.supplier_gstin || "Missing GSTIN"}
                    </p>
                  </div>

                  <div className="grid grid-cols-3 gap-4 text-right text-xs sm:gap-6">
                    <div>
                      <div className="text-[10px] uppercase tracking-wide text-slate-500">
                        Invoices
                      </div>
                      <div className="font-mono text-sm font-semibold text-slate-900">
                        {v.invoice_count}
                      </div>
                    </div>
                    <div>
                      <div className="text-[10px] uppercase tracking-wide text-slate-500">
                        Total billed
                      </div>
                      <div className="font-mono text-sm font-semibold text-slate-900">
                        {formatINR(v.total_billed)}
                      </div>
                    </div>
                    <div>
                      <div className="text-[10px] uppercase tracking-wide text-slate-500">
                        Flagged
                      </div>
                      <div
                        className={`font-mono text-sm font-semibold ${
                          v.flagged_count > 0 ? "text-red-700" : "text-emerald-700"
                        }`}
                      >
                        {v.flagged_count}
                      </div>
                    </div>
                  </div>
                </button>

                {isOpen && (
                  <div className="border-t border-slate-200 bg-slate-50/40 p-4 space-y-4 sm:p-5">
                    {/* Price Increase Alerts */}
                    {v.price_alerts.length > 0 && (
                      <div className="space-y-2">
                        <h3 className="text-xs font-semibold uppercase tracking-wide text-amber-900">
                          Unit-price increase alerts
                        </h3>
                        <div className="space-y-1.5">
                          {v.price_alerts.map((alert, idx) => (
                            <div
                              key={`${alert.description}-${idx}`}
                              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-950"
                            >
                              <div>
                                <strong>{alert.description}</strong> rose from{" "}
                                <span className="font-mono">
                                  {formatINR(alert.previous_unit_price)}
                                </span>{" "}
                                ({alert.previous_invoice_number || "previous"}) to{" "}
                                <span className="font-mono font-semibold">
                                  {formatINR(alert.current_unit_price)}
                                </span>{" "}
                                ({alert.current_invoice_number || "latest"})
                              </div>
                              <span className="font-mono font-bold text-red-700">
                                {formatINRDiff(alert.difference)} ({alert.percent_change})
                              </span>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Vendor Invoices Table */}
                    <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
                      <table className="w-full text-left text-xs">
                        <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                          <tr>
                            <th className="px-3 py-2">Invoice #</th>
                            <th className="px-3 py-2">Date</th>
                            <th className="px-3 py-2 text-right">Total</th>
                            <th className="px-3 py-2 text-right">Flagged</th>
                            <th className="px-3 py-2 text-right">Action</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {v.invoices.map((inv) => (
                            <tr key={inv.document_id} className="hover:bg-slate-50">
                              <td className="px-3 py-2 font-mono font-medium text-slate-900">
                                {inv.doc_number || inv.original_filename}
                              </td>
                              <td className="px-3 py-2 text-slate-600">
                                {inv.doc_date || "—"}
                              </td>
                              <td className="px-3 py-2 text-right font-mono text-slate-900">
                                {formatINR(inv.grand_total)}
                              </td>
                              <td className="px-3 py-2 text-right font-mono">
                                <span
                                  className={
                                    inv.flagged_count > 0
                                      ? "font-semibold text-red-700"
                                      : "text-emerald-700"
                                  }
                                >
                                  {inv.flagged_count}
                                </span>
                              </td>
                              <td className="px-3 py-2 text-right">
                                {onOpenDocument && (
                                  <button
                                    type="button"
                                    onClick={() => onOpenDocument(inv.document_id)}
                                    className="font-medium text-indigo-700 hover:text-indigo-900"
                                  >
                                    Open
                                  </button>
                                )}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>

                    {/* Unit-Price History Over Time */}
                    {v.price_history.length > 0 && (
                      <div className="space-y-2">
                        <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                          Unit-price history over time
                        </h3>
                        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
                          <table className="w-full text-left text-xs">
                            <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                              <tr>
                                <th className="px-3 py-2">Item</th>
                                <th className="px-3 py-2">Price timeline</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100">
                              {v.price_history.map((item) => (
                                <tr key={item.description}>
                                  <td className="px-3 py-2 font-medium text-slate-900">
                                    {item.description}
                                  </td>
                                  <td className="px-3 py-2">
                                    <div className="flex flex-wrap items-center gap-2">
                                      {item.points.map((pt, i) => (
                                        <span
                                          key={`${pt.doc_number}-${i}`}
                                          className="inline-flex items-center gap-1 rounded border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-[11px] text-slate-800"
                                        >
                                          <span className="text-slate-500">
                                            {pt.doc_date || pt.doc_number || `#${i + 1}`}:
                                          </span>
                                          <strong>{formatINR(pt.unit_price)}</strong>
                                        </span>
                                      ))}
                                    </div>
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </section>
            );
          })}
        </div>
      )}
    </div>
  );
}
