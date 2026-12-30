"use client";

import { useState } from "react";
import {
  AuditChainVerifyResult,
  AuditEventRecord,
  verifyAuditLogIntegrity,
} from "@/lib/api";
import { formatDate } from "@/components/OverviewView";

interface AuditLogViewProps {
  events: AuditEventRecord[];
  isLoading: boolean;
  error: string | null;
  onRetry: () => void;
}

const EVENT_BADGE: Record<string, string> = {
  upload: "border-indigo-200 bg-indigo-50 text-indigo-800",
  analysis: "border-slate-300 bg-slate-100 text-slate-800",
  correction: "border-amber-300 bg-amber-50 text-amber-800",
  accept: "border-emerald-300 bg-emerald-50 text-emerald-800",
  dismiss: "border-slate-300 bg-slate-100 text-slate-600",
  export: "border-sky-300 bg-sky-50 text-sky-800",
  delete: "border-red-300 bg-red-50 text-red-800",
};

export default function AuditLogView({
  events,
  isLoading,
  error,
  onRetry,
}: AuditLogViewProps) {
  const [verifyResult, setVerifyResult] = useState<AuditChainVerifyResult | null>(null);
  const [isVerifying, setIsVerifying] = useState(false);
  const [verifyError, setVerifyError] = useState<string | null>(null);

  const handleVerify = async () => {
    setIsVerifying(true);
    setVerifyError(null);
    try {
      const res = await verifyAuditLogIntegrity();
      setVerifyResult(res);
    } catch (err) {
      setVerifyError(
        err instanceof Error ? err.message : "Failed to verify audit log integrity."
      );
    } finally {
      setIsVerifying(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Audit Log</h1>
          <p className="text-sm text-slate-500">
            Tamper-evident metadata log (SHA-256 hash chain; not a blockchain). No document text is stored.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void handleVerify()}
            disabled={isVerifying || isLoading}
            className="rounded-md bg-blue-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-800 disabled:opacity-50"
          >
            {isVerifying ? "Verifying…" : "Verify integrity"}
          </button>
          <button
            type="button"
            onClick={onRetry}
            disabled={isLoading}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            {isLoading ? "Loading…" : "Refresh"}
          </button>
        </div>
      </div>

      {verifyError && (
        <div
          role="alert"
          className="rounded border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-800"
        >
          <strong>Verification error: </strong>
          {verifyError}
        </div>
      )}

      {verifyResult && (
        <div
          role="status"
          className={`rounded border px-4 py-2.5 text-xs ${
            verifyResult.valid
              ? "border-emerald-300 bg-emerald-50 text-emerald-900"
              : "border-red-300 bg-red-50 text-red-900"
          }`}
        >
          {verifyResult.valid ? (
            <span>
              <strong>Integrity verified:</strong> All{" "}
              <strong>{verifyResult.total_checked}</strong> audit log entries
              match their chained SHA-256 hashes.
            </span>
          ) : (
            <span>
              <strong>Integrity check failed:</strong> {verifyResult.reason}
            </span>
          )}
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
        >
          <strong>Failed to load audit log: </strong>
          {error}
        </div>
      )}

      <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
        {isLoading ? (
          <div className="space-y-3 p-5" aria-label="Loading audit log">
            {[0, 1, 2, 3].map((i) => (
              <div
                key={i}
                className="flex items-center justify-between gap-4 border-b border-slate-100 pb-3 last:border-0 last:pb-0"
              >
                <div className="h-4 w-28 animate-pulse rounded bg-slate-200" />
                <div className="h-4 w-16 animate-pulse rounded bg-slate-200" />
                <div className="h-4 w-44 animate-pulse rounded bg-slate-200" />
              </div>
            ))}
          </div>
        ) : error && events.length === 0 ? (
          <div className="p-8 text-center text-xs text-slate-500">
            Could not display audit events right now. Use Refresh above to try again.
          </div>
        ) : events.length === 0 ? (
          <div className="p-10 text-center">
            <p className="text-sm font-medium text-slate-800">
              No audit events recorded yet
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Upload a document, load demo data, or run an analysis to record entries here.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-4 py-2.5">Timestamp</th>
                  <th className="px-4 py-2.5">Event</th>
                  <th className="px-4 py-2.5">Document / Subject</th>
                  <th className="px-4 py-2.5">Summary</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {events.map((entry) => (
                  <tr key={entry.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 whitespace-nowrap text-xs text-slate-600">
                      {formatDate(entry.created_at)}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <span
                        className={`inline-flex rounded border px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide ${
                          EVENT_BADGE[entry.event_type] ??
                          "border-slate-200 bg-slate-100 text-slate-700"
                        }`}
                      >
                        {entry.event_type}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-medium text-slate-900">
                      {entry.subject}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {entry.summary}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
