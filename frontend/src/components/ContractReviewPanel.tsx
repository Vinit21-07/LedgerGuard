"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import AboutResultPanel from "@/components/AboutResultPanel";
import LanguageToggle from "@/components/LanguageToggle";
import { ExplanationLang, getContractExplanation } from "@/lib/explanations";
import {
  ContractFinding,
  ContractReviewResponse,
  createAndReviewDemoContract,
  DocumentSummary,
  exportReportPdf,
  FindingStatus,
  logAuditEvent,
  reviewContractDocument,
  Severity,
  triggerBlobDownload,
} from "@/lib/api";

interface ContractReviewPanelProps {
  documents: DocumentSummary[];
  onDocumentsChanged?: () => void;
}

const SEVERITY_STYLE: Record<Severity, string> = {
  critical: "border-red-300 bg-red-100 text-red-900",
  high: "border-orange-300 bg-orange-100 text-orange-900",
  medium: "border-amber-300 bg-amber-100 text-amber-900",
  low: "border-sky-300 bg-sky-100 text-sky-900",
  info: "border-slate-300 bg-slate-100 text-slate-700",
};

const CLAUSE_LABEL: Record<string, string> = {
  payment: "Payment",
  renewal: "Renewal",
  termination: "Termination",
  price_change: "Price Change",
  liability: "Liability",
  indemnity: "Indemnity",
  confidentiality: "Confidentiality",
  ip: "IP",
  dispute: "Dispute",
};

/**
 * Render plain text safely with a whitespace-tolerant highlight for the active quote.
 * Never uses dangerouslySetInnerHTML so untrusted PDF text cannot execute markup/scripts.
 */
function HighlightedPageText({
  text,
  quote,
}: {
  text: string;
  quote: string | null;
}) {
  const parts = useMemo(() => {
    if (!quote || !quote.trim()) {
      return [{ text, highlight: false }];
    }
    const tokens = quote
      .trim()
      .split(/\s+/)
      .map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
    if (tokens.length === 0) {
      return [{ text, highlight: false }];
    }
    const pattern = new RegExp(tokens.join("\\s+"), "i");
    const match = pattern.exec(text);
    if (!match) {
      return [{ text, highlight: false }];
    }
    const start = match.index;
    const end = start + match[0].length;
    return [
      { text: text.slice(0, start), highlight: false },
      { text: text.slice(start, end), highlight: true },
      { text: text.slice(end), highlight: false },
    ].filter((seg) => seg.text.length > 0);
  }, [text, quote]);

  return (
    <pre className="max-h-[540px] overflow-auto whitespace-pre-wrap break-words bg-white p-4 font-mono text-xs leading-relaxed text-slate-800">
      {parts.map((seg, i) =>
        seg.highlight ? (
          <mark
            key={i}
            className="rounded bg-amber-200 px-0.5 text-slate-950 ring-1 ring-amber-400"
          >
            {seg.text}
          </mark>
        ) : (
          <span key={i}>{seg.text}</span>
        )
      )}
    </pre>
  );
}

export default function ContractReviewPanel({
  documents,
  onDocumentsChanged,
}: ContractReviewPanelProps) {
  const [review, setReview] = useState<ContractReviewResponse | null>(null);
  const [findings, setFindings] = useState<ContractFinding[]>([]);
  const [activePage, setActivePage] = useState<number>(1);
  const [selectedFindingId, setSelectedFindingId] = useState<string | null>(null);
  const [selectedDocId, setSelectedDocId] = useState<string>("");
  const [severityFilter, setSeverityFilter] = useState<Severity | "all">("all");
  const [isLoading, setIsLoading] = useState(false);
  const [isExporting, setIsExporting] = useState(false);
  const [explanationLang, setExplanationLang] = useState<ExplanationLang>("en");
  const [error, setError] = useState<string | null>(null);

  const applyReview = useCallback((res: ContractReviewResponse) => {
    setReview(res);
    setFindings(res.findings);
    const first = res.findings[0];
    setActivePage(first ? first.page : res.pages[0]?.page_number ?? 1);
    setSelectedFindingId(first ? first.id : null);
    setSelectedDocId(res.document_id);
  }, []);

  const contractDocs = useMemo(
    () =>
      documents.filter((d) => {
        const lower = d.original_filename.toLowerCase();
        return lower.includes("agreement") || lower.includes("contract");
      }),
    [documents]
  );

  // Auto-load the latest saved contract review when opening the page.
  useEffect(() => {
    if (!review && !isLoading && contractDocs.length > 0) {
      const latestId = contractDocs[0].id;
      setIsLoading(true);
      setError(null);
      void reviewContractDocument(latestId)
        .then((res) => applyReview(res))
        .catch((err) =>
          setError(
            err instanceof Error
              ? err.message
              : "Failed to load latest saved contract."
          )
        )
        .finally(() => setIsLoading(false));
    }
  }, [review, isLoading, contractDocs, applyReview]);

  const handleLoadDemo = async () => {
    setError(null);
    setIsLoading(true);
    try {
      const res = await createAndReviewDemoContract();
      applyReview(res);
      onDocumentsChanged?.();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to run synthetic contract review."
      );
    } finally {
      setIsLoading(false);
    }
  };

  const handleReviewExisting = async () => {
    if (!selectedDocId) return;
    setError(null);
    setIsLoading(true);
    try {
      const res = await reviewContractDocument(selectedDocId);
      applyReview(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to review document.");
    } finally {
      setIsLoading(false);
    }
  };

  const setFindingStatus = (id: string, status: FindingStatus) => {
    setFindings((prev) =>
      prev.map((f) => (f.id === id ? { ...f, status } : f))
    );
    const target = findings.find((f) => f.id === id);
    if (target && (status === "accepted" || status === "dismissed")) {
      void logAuditEvent({
        event_type: status === "accepted" ? "accept" : "dismiss",
        subject: review?.filename || "Contract Review",
        summary: `Marked ${target.clause_type} finding "${target.title}" (page ${target.page}) as ${status}`,
      }).catch(() => {});
    }
  };

  const handleExportPdf = async () => {
    if (!review) return;
    setError(null);
    setIsExporting(true);
    try {
      const blob = await exportReportPdf({
        report_title: "PayParakh — Contract Review Report",
        document_names: [review.filename],
        findings: findings.map((f) => ({
          title: f.title,
          category: `Contract (${CLAUSE_LABEL[f.clause_type] ?? f.clause_type})`,
          severity: f.severity,
          expected_value: "Review required",
          observed_value: f.explanation,
          difference: null,
          page: f.page,
          source_text: f.exact_quote,
          decision: f.status,
        })),
        is_demo_data: review.label === "SYNTHETIC",
      });
      triggerBlobDownload(blob, "payparakh-contract-review-report.pdf");
      onDocumentsChanged?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to export PDF report.");
    } finally {
      setIsExporting(false);
    }
  };

  const handleCardClick = (finding: ContractFinding) => {
    setSelectedFindingId(finding.id);
    setActivePage(finding.page);
  };

  const activePageObj = review?.pages.find((p) => p.page_number === activePage) ?? null;
  const activeFinding = findings.find((f) => f.id === selectedFindingId) ?? null;
  const highlightQuote =
    activeFinding && activeFinding.page === activePage
      ? activeFinding.exact_quote
      : null;

  const acceptedCount = findings.filter((f) => f.status === "accepted").length;
  const dismissedCount = findings.filter((f) => f.status === "dismissed").length;
  const visibleFindings = findings.filter(
    (f) => severityFilter === "all" || f.severity === severityFilter
  );

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-base font-semibold text-slate-900">
              Contract Risk Review
            </h2>
            {review?.label && (
              <span className="rounded-full border border-amber-300 bg-amber-50 px-2.5 py-0.5 text-[11px] font-semibold text-amber-800">
                {review.label} DATA
              </span>
            )}
            <span className="rounded border border-slate-200 bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-600">
              Flags mean &quot;review required&quot; — not legal advice
            </span>
          </div>
          <p className="text-xs text-slate-500">
            Keyword rules across payment, renewal, termination, price change, liability,
            indemnity, confidentiality, IP, and dispute clauses. Every quote is verified
            word-for-word against the page text.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={isLoading}
            onClick={() => void handleLoadDemo()}
            className="rounded-md bg-amber-600 px-4 py-2 text-xs font-medium text-white hover:bg-amber-700 disabled:opacity-50"
          >
            {isLoading ? "Reviewing…" : "Generate & Review SYNTHETIC Agreement"}
          </button>

          {review && (
            <button
              type="button"
              disabled={isExporting}
              onClick={() => void handleExportPdf()}
              className="rounded-md border border-indigo-700 bg-white px-3 py-2 text-xs font-medium text-indigo-700 hover:bg-indigo-50 disabled:opacity-50"
            >
              {isExporting ? "Exporting…" : "Export PDF Report"}
            </button>
          )}

          {documents.length > 0 && (
            <div className="flex items-center gap-1.5">
              <select
                value={selectedDocId}
                onChange={(e) => setSelectedDocId(e.target.value)}
                className="rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs text-slate-700"
              >
                <option value="">Review uploaded PDF…</option>
                {documents.map((doc) => (
                  <option key={doc.id} value={doc.id}>
                    {doc.original_filename}
                  </option>
                ))}
              </select>
              <button
                type="button"
                disabled={!selectedDocId || isLoading}
                onClick={() => void handleReviewExisting()}
                className="rounded-md border border-indigo-600 bg-white px-3 py-1.5 text-xs font-medium text-indigo-700 hover:bg-indigo-50 disabled:opacity-50"
              >
                Review
              </button>
            </div>
          )}
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800"
        >
          <strong>Contract review error:</strong> {error}
        </div>
      )}

      {review && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs">
            <div className="flex flex-wrap items-center gap-3">
              <span className="font-semibold text-slate-800">
                {review.filename}
              </span>
              <span className="text-slate-600">
                Findings: <strong>{findings.length}</strong>
              </span>
              <span className="text-emerald-700">
                Accepted: <strong>{acceptedCount}</strong>
              </span>
              <span className="text-slate-500">
                Dismissed: <strong>{dismissedCount}</strong>
              </span>
              {review.discarded_llm_count > 0 && (
                <span className="text-red-700">
                  Unverified LLM quotes discarded:{" "}
                  <strong>{review.discarded_llm_count}</strong>
                </span>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <LanguageToggle
                value={explanationLang}
                onChange={setExplanationLang}
              />
              <span className="text-[11px] font-medium text-slate-500">
                {review.used_llm
                  ? "AI-assisted review included"
                  : "Standard clause check"}
              </span>
            </div>
          </div>

          <div className="grid gap-4 lg:grid-cols-12">
            {/* Left: Page text with quote highlighting */}
            <div className="overflow-hidden rounded-lg border border-slate-200 lg:col-span-6">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-3 py-2">
                <div className="flex items-center gap-1.5">
                  {review.pages.map((p) => (
                    <button
                      key={p.page_number}
                      type="button"
                      onClick={() => setActivePage(p.page_number)}
                      className={`rounded px-2.5 py-1 text-xs font-medium ${
                        activePage === p.page_number
                          ? "bg-indigo-600 text-white"
                          : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-100"
                      }`}
                    >
                      Page {p.page_number}
                    </button>
                  ))}
                </div>
                <span className="text-[11px] font-medium text-amber-800">
                  Untrusted text — data only
                </span>
              </div>

              {activePageObj ? (
                <HighlightedPageText
                  text={activePageObj.text_content}
                  quote={highlightQuote}
                />
              ) : (
                <div className="p-6 text-center text-xs text-slate-500">
                  No page text available.
                </div>
              )}
            </div>

            {/* Right: Finding cards */}
            <div className="space-y-2.5 lg:col-span-6">
              <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs">
                <span className="font-medium text-slate-700">
                  Filter by severity:
                </span>
                <div className="flex flex-wrap items-center gap-1">
                  {(["all", "critical", "high", "medium", "low"] as const).map(
                    (lvl) => (
                      <button
                        key={lvl}
                        type="button"
                        onClick={() => setSeverityFilter(lvl)}
                        className={`rounded px-2 py-0.5 text-[11px] font-medium capitalize ${
                          severityFilter === lvl
                            ? "bg-blue-700 text-white"
                            : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-100"
                        }`}
                      >
                        {lvl}
                      </button>
                    )
                  )}
                </div>
              </div>

              <div className="max-h-[540px] space-y-2.5 overflow-auto pr-1">
              {visibleFindings.length === 0 ? (
                <div className="rounded-lg border border-dashed border-slate-200 p-8 text-center text-xs text-slate-500">
                  No clauses match the selected severity filter.
                </div>
              ) : (
                visibleFindings.map((f) => {
                  const isSelected = f.id === selectedFindingId;
                  return (
                    <article
                      key={f.id}
                      onClick={() => handleCardClick(f)}
                      className={`cursor-pointer rounded-lg border p-3 text-xs transition space-y-2 ${
                        f.status === "dismissed"
                          ? "border-slate-200 bg-slate-50 opacity-60"
                          : isSelected
                          ? "border-indigo-500 bg-indigo-50/40 ring-1 ring-indigo-200"
                          : "border-slate-200 bg-white hover:border-slate-300"
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span
                            className={`rounded border px-1.5 py-0.5 text-[10px] font-bold uppercase ${SEVERITY_STYLE[f.severity]}`}
                          >
                            {f.severity}
                          </span>
                          <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-slate-700">
                            {CLAUSE_LABEL[f.clause_type] ?? f.clause_type}
                          </span>
                          <span className="font-semibold text-slate-900">
                            {f.title}
                          </span>
                        </div>
                        <span className="font-mono text-[10px] text-slate-500">
                          Page {f.page} · {f.source}
                        </span>
                      </div>

                      <blockquote className="rounded border-l-2 border-amber-400 bg-amber-50/60 px-2.5 py-1.5 font-mono text-[11px] text-slate-800">
                        &ldquo;{f.exact_quote}&rdquo;
                      </blockquote>

                      <p className="text-slate-700">
                        {getContractExplanation(
                          f.clause_type,
                          explanationLang,
                          f.explanation
                        )}
                      </p>

                      <p className="rounded bg-slate-50 px-2 py-1 text-[11px] text-slate-600">
                        <strong className="text-slate-800">
                          Ask a lawyer:{" "}
                        </strong>
                        {f.lawyer_question}
                      </p>

                      <p className="rounded border border-slate-200 bg-slate-50/70 px-2 py-1 text-[11px] text-slate-600">
                        <strong className="text-slate-800">
                          Reference:{" "}
                        </strong>
                        {f.checklist_ref_source || "no reference found"}
                      </p>

                      <div className="flex items-center justify-between pt-1">
                        <span className="text-[10px] font-medium uppercase tracking-wide text-slate-500">
                          Status:{" "}
                          <span
                            className={
                              f.status === "accepted"
                                ? "text-emerald-700"
                                : f.status === "dismissed"
                                ? "text-slate-500"
                                : "text-indigo-700"
                            }
                          >
                            {f.status}
                          </span>
                        </span>
                        <div
                          className="flex items-center gap-2"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <button
                            type="button"
                            onClick={() => setFindingStatus(f.id, "accepted")}
                            className={`rounded px-2.5 py-1 text-[11px] font-medium ${
                              f.status === "accepted"
                                ? "bg-emerald-600 text-white"
                                : "border border-emerald-300 bg-emerald-50 text-emerald-800 hover:bg-emerald-100"
                            }`}
                          >
                            Accept
                          </button>
                          <button
                            type="button"
                            onClick={() => setFindingStatus(f.id, "dismissed")}
                            className={`rounded px-2.5 py-1 text-[11px] font-medium ${
                              f.status === "dismissed"
                                ? "bg-slate-600 text-white"
                                : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-100"
                            }`}
                          >
                            Dismiss
                          </button>
                        </div>
                      </div>
                    </article>
                  );
                })
              )}
              </div>
            </div>
          </div>

          <AboutResultPanel
            mode="contract-review"
            ruleCount={findings.filter((f) => f.source === "rule").length}
            aiCount={findings.filter((f) => f.source === "llm").length}
            llmStatus={review.llm_status}
          />
        </div>
      )}
    </section>
  );
}
