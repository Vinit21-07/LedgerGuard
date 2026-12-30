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
            Standard checks: <strong>{ruleCount}</strong>
          </span>
          <span className="rounded border border-slate-300 bg-white px-2 py-0.5 font-medium text-slate-800">
            AI-assisted checks: <strong>{aiCount}</strong>
          </span>
        </div>
      </div>

      {mode === "invoice-audit" ? (
        <p className="text-[11px] leading-relaxed text-slate-600">
          <strong>How produced:</strong> Every calculation (line totals, subtotal, tax
          type, GST amounts, grand total, duplicate check, and PO difference) is done with
          exact arithmetic checks. AI is only used to help read photos or unusual layouts —
          never to calculate or approve totals. <strong>Limitations:</strong> GSTIN checks
          verify format and checksum only (not government portal verified), and do not
          constitute tax or legal advice.
        </p>
      ) : (
        <p className="text-[11px] leading-relaxed text-slate-600">
          <strong>How produced:</strong> Standard checks look for key clauses across 9
          common risk areas using our built-in checklist. When AI-assisted review is
          enabled, extra findings are kept only if their exact quote appears word-for-word
          in the document. <strong>Limitations:</strong> Flags mean &ldquo;review
          required&rdquo;, not legal advice. Always consult a qualified lawyer before
          signing.
        </p>
      )}
    </div>
  );
}
