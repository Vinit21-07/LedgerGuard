"use client";

import { useEffect, useState } from "react";
import { RefreshCw, ShieldCheck } from "lucide-react";
import {
  AiCheckField,
  AiCheckStatus,
  AiDocCheckResponse,
  runAiDocumentCheck,
} from "@/lib/api";
import { formatINR, formatINRDiff } from "@/lib/format";

interface AiDocumentCheckPanelProps {
  documentId: string;
  filename: string;
}

const STATUS_STYLE: Record<AiCheckStatus, string> = {
  matched: "border-emerald-300 bg-emerald-50 text-emerald-800",
  needs_review: "border-amber-300 bg-amber-50 text-amber-900",
  not_found: "border-slate-300 bg-slate-100 text-slate-600",
};

const STATUS_LABEL: Record<AiCheckStatus, string> = {
  matched: "Matched",
  needs_review: "Needs review",
  not_found: "Not found",
};

export default function AiDocumentCheckPanel({
  documentId,
  filename,
}: AiDocumentCheckPanelProps) {
  const [result, setResult] = useState<AiDocCheckResponse | null>(null);
  const [fields, setFields] = useState<AiCheckField[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setResult(null);
    setFields([]);
    setError(null);
  }, [documentId]);

  const handleRun = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await runAiDocumentCheck(documentId);
      setResult(res);
      setFields(res.fields);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "AI Document Check failed. Please click Retry."
      );
    } finally {
      setIsLoading(false);
    }
  };

  const updateManualValue = (idx: number, nextValue: string) => {
    setFields((prev) =>
      prev.map((f, i) =>
        i === idx
          ? {
              ...f,
              value: nextValue === "" ? null : nextValue,
              status: nextValue.trim() ? "needs_review" : "not_found",
              reason: nextValue.trim()
                ? "Entered manually — please verify against the document."
                : "Not found in document.",
            }
          : f
      )
    );
  };

  const matchedCount = fields.filter((f) => f.status === "matched").length;
  const reviewCount = fields.filter((f) => f.status === "needs_review").length;
  const notFoundCount = fields.filter((f) => f.status === "not_found").length;

  return (
    <div className="border-t border-slate-200 bg-slate-50/60 p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-1.5">
            <ShieldCheck className="h-4 w-4 text-indigo-700" />
            <h3 className="text-sm font-semibold text-slate-900">
              AI Document Check
            </h3>
          </div>
          <p className="mt-0.5 text-xs text-slate-600">
            Extracts key fields as strict JSON and checks them directly against{" "}
            <span className="font-medium text-slate-800">{filename}</span>.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void handleRun()}
          disabled={isLoading}
          className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-indigo-800 disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${isLoading ? "animate-spin" : ""}`} />
          <span>
            {isLoading
              ? "Checking…"
              : result
                ? "Retry AI Document Check"
                : "Run AI Document Check"}
          </span>
        </button>
      </div>

      {/* Explicit disclaimer */}
      <div className="rounded border border-amber-200 bg-amber-50/80 px-3 py-2 text-[11px] text-amber-950">
        <strong>Note:</strong> This checks reading accuracy only, not document
        authenticity or GST registration. Totals are checked by code, not AI.
      </div>

      {(error || result?.error_message) && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-2 rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800"
        >
          <span>{error || result?.error_message}</span>
          <button
            type="button"
            disabled={isLoading}
            onClick={() => void handleRun()}
            className="rounded border border-red-300 bg-white px-2.5 py-1 text-xs font-semibold text-red-800 hover:bg-red-100 disabled:opacity-50"
          >
            Retry
          </button>
        </div>
      )}

      {result && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2 text-[11px]">
            <span className="rounded border border-emerald-300 bg-emerald-50 px-2 py-0.5 font-semibold text-emerald-800">
              Matched: {matchedCount}
            </span>
            <span className="rounded border border-amber-300 bg-amber-50 px-2 py-0.5 font-semibold text-amber-900">
              Needs review: {reviewCount}
            </span>
            <span className="rounded border border-slate-300 bg-slate-100 px-2 py-0.5 font-semibold text-slate-700">
              Not found: {notFoundCount}
            </span>
            {result.arithmetic_check.checked && (
              <span
                className={`rounded border px-2 py-0.5 font-semibold ${
                  result.arithmetic_check.matches
                    ? "border-emerald-300 bg-emerald-50 text-emerald-800"
                    : "border-red-300 bg-red-50 text-red-800"
                }`}
              >
                Code total check:{" "}
                {result.arithmetic_check.matches
                  ? `Matches (${formatINR(result.arithmetic_check.calculated_total)})`
                  : `Differs (${formatINRDiff(result.arithmetic_check.difference)})`}
              </span>
            )}
          </div>

          <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-3 py-2 w-40">Field</th>
                  <th className="px-3 py-2 min-w-[180px]">Value (editable)</th>
                  <th className="px-3 py-2 w-28">Status</th>
                  <th className="px-3 py-2 min-w-[200px]">Source text</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {fields.map((f, idx) => (
                  <tr
                    key={f.field}
                    className={
                      f.status === "needs_review" ? "bg-amber-50/40" : undefined
                    }
                  >
                    <td className="px-3 py-2 font-medium text-slate-800">
                      {f.label}
                    </td>
                    <td className="px-3 py-1.5">
                      <input
                        type="text"
                        value={f.value ?? ""}
                        placeholder="Enter manually"
                        onChange={(e) => updateManualValue(idx, e.target.value)}
                        className="w-full rounded border border-slate-200 bg-white px-2 py-1 text-xs font-mono text-slate-900 focus:border-indigo-600 focus:outline-none"
                      />
                    </td>
                    <td className="px-3 py-2 whitespace-nowrap">
                      <span
                        className={`inline-flex rounded border px-2 py-0.5 text-[10px] font-semibold uppercase ${STATUS_STYLE[f.status]}`}
                      >
                        {STATUS_LABEL[f.status]}
                      </span>
                    </td>
                    <td className="px-3 py-2 font-mono text-[11px] text-slate-600">
                      {f.source_text ? (
                        <span>
                          {f.page ? `[p.${f.page}] ` : ""}
                          {f.source_text}
                        </span>
                      ) : (
                        <span className="italic text-slate-400">
                          {f.reason || "—"}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
