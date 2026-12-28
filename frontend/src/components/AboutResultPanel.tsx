"use client";

import { Info } from "lucide-react";

interface AboutResultPanelProps {
  mode: "invoice-audit" | "contract-review";
  ruleCount: number;
  aiCount: number;
  llmStatus?: string | null;
}

export default function AboutResultPanel({
  mode,
  ruleCount,
  aiCount,
  llmStatus,
}: AboutResultPanelProps) {
  return (
    <div className="rounded border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-700 space-y-1.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 font-semibold text-slate-900">
          <Info className="h-3.5 w-3.5 text-blue-700" />
          <span>About this result</span>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-[11px]">
          <span className="rounded border border-slate-300 bg-white px-2 py-0.5 font-medium text-slate-800">
            Deterministic rules: <strong>{ruleCount}</strong>
          </span>
          <span className="rounded border border-slate-300 bg-white px-2 py-0.5 font-medium text-slate-800">
            AI / LLM: <strong>{aiCount}</strong>
          </span>
          {llmStatus && (
            <span className="font-mono text-[10px] text-slate-500">
              {llmStatus}
            </span>
          )}
        </div>
      </div>

      {mode === "invoice-audit" ? (
        <p className="text-[11px] leading-relaxed text-slate-600">
          <strong>How produced:</strong> Every arithmetic check (line totals, subtotal, tax
          regime, GST amounts, grand total, duplicate detection, and PO variance) is computed
          by deterministic Python <code className="font-mono">Decimal</code> rules. An LLM is
          only used optionally as an extraction fallback for non-template layouts or images,
          never to calculate or approve totals. <strong>Limitations:</strong> GSTIN checks are
          format and mod-36 checksum only (not government verified), with no ITC eligibility
          check and no tax or legal advice.
        </p>
      ) : (
        <p className="text-[11px] leading-relaxed text-slate-600">
          <strong>How produced:</strong> Findings marked <code className="font-mono">rule</code>{" "}
          are matched by deterministic keyword rules across 9 clause types, with references
          retrieved via pure-Python BM25 from our local clause checklist. Findings marked{" "}
          <code className="font-mono">llm</code> come from the optional external LLM provider
          and are kept only when their exact quote appears verbatim in the extracted page text.{" "}
          <strong>Limitations:</strong> Flags mean &ldquo;review required&rdquo;, not legal
          advice. Always consult a qualified lawyer before signing.
        </p>
      )}
    </div>
  );
}
