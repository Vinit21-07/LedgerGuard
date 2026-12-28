"use client";

import { useCallback, useEffect, useState } from "react";
import AboutResultPanel from "@/components/AboutResultPanel";
import {
  AuditRunResponse,
  createDemoPair,
  DocumentSummary,
  draftVendorEmail,
  exportReportPdf,
  extractDocumentFields,
  ExtractedDocumentData,
  LineItem,
  logAuditEvent,
  runAuditCheck,
  Severity,
  triggerBlobDownload,
} from "@/lib/api";

interface AuditPanelProps {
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

function FieldEditor({
  title,
  badge,
  data,
  onChange,
}: {
  title: string;
  badge: string;
  data: ExtractedDocumentData;
  onChange: (next: ExtractedDocumentData) => void;
}) {
  const setField = (key: keyof ExtractedDocumentData, value: string) => {
    onChange({ ...data, [key]: value === "" ? null : value });
  };

  const setItemField = (idx: number, key: keyof LineItem, value: string) => {
    const nextItems = data.line_items.map((item, i) =>
      i === idx ? { ...item, [key]: value } : item
    );
    onChange({ ...data, line_items: nextItems });
  };

  return (
    <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-4 space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
        <span className="rounded border border-amber-300 bg-amber-50 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-amber-800">
          {badge}
        </span>
      </div>

      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        {(
          [
            ["doc_number", "Document #"],
            ["doc_date", "Date"],
            ["supplier_name", "Supplier"],
            ["supplier_gstin", "Supplier GSTIN"],
            ["buyer_name", "Buyer"],
            ["buyer_gstin", "Buyer GSTIN"],
            ["place_of_supply", "Place of Supply"],
            ["gst_rate", "GST Rate (%)"],
          ] as [keyof ExtractedDocumentData, string][]
        ).map(([key, label]) => {
          const isUngrounded = (data.ungrounded_fields ?? []).includes(key);
          return (
            <label key={key} className="block text-xs">
              <span className="flex items-center justify-between gap-1 font-medium text-slate-600">
                <span>{label}</span>
                {isUngrounded && (
                  <span className="rounded bg-amber-100 px-1 py-0.5 text-[9px] font-semibold uppercase text-amber-900">
                    Not in page text
                  </span>
                )}
              </span>
              <input
                type="text"
                value={(data[key] as string | null) ?? ""}
                onChange={(e) => setField(key, e.target.value)}
                className={`mt-0.5 w-full rounded border px-2 py-1 text-xs text-slate-900 focus:border-blue-700 focus:outline-none ${
                  isUngrounded
                    ? "border-amber-500 bg-amber-50"
                    : "border-slate-300 bg-white"
                }`}
              />
            </label>
          );
        })}
      </div>

      <div className="space-y-1.5">
        <div className="text-xs font-medium text-slate-600">Line Items</div>
        <div className="overflow-x-auto rounded border border-slate-200 bg-white">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-100 text-slate-600">
              <tr>
                <th className="px-2 py-1">Description</th>
                <th className="px-2 py-1 w-16">Qty</th>
                <th className="px-2 py-1 w-24">Unit Price</th>
                <th className="px-2 py-1 w-24">Line Total</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.line_items.map((item, idx) => (
                <tr key={idx}>
                  <td className="p-1">
                    <input
                      type="text"
                      value={item.description}
                      onChange={(e) => setItemField(idx, "description", e.target.value)}
                      className="w-full rounded border border-slate-200 px-1.5 py-0.5 text-xs"
                    />
                  </td>
                  <td className="p-1">
                    <input
                      type="text"
                      value={String(item.quantity)}
                      onChange={(e) => setItemField(idx, "quantity", e.target.value)}
                      className="w-full rounded border border-slate-200 px-1.5 py-0.5 text-xs font-mono"
                    />
                  </td>
                  <td className="p-1">
                    <input
                      type="text"
                      value={String(item.unit_price)}
                      onChange={(e) => setItemField(idx, "unit_price", e.target.value)}
                      className="w-full rounded border border-slate-200 px-1.5 py-0.5 text-xs font-mono"
                    />
                  </td>
                  <td className="p-1">
                    <input
                      type="text"
                      value={String(item.line_total)}
                      onChange={(e) => setItemField(idx, "line_total", e.target.value)}
                      className="w-full rounded border border-slate-200 px-1.5 py-0.5 text-xs font-mono"
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
        {(
          [
            ["subtotal", "Subtotal"],
            ["cgst", "CGST"],
            ["sgst", "SGST"],
            ["igst", "IGST"],
            ["grand_total", "Grand Total"],
          ] as [keyof ExtractedDocumentData, string][]
        ).map(([key, label]) => (
          <label key={key} className="block text-xs">
            <span className="font-medium text-slate-600">{label}</span>
            <input
              type="text"
              value={(data[key] as string | null) ?? ""}
              onChange={(e) => setField(key, e.target.value)}
              className="mt-0.5 w-full rounded border border-slate-300 bg-white px-2 py-1 text-xs font-mono text-slate-900 focus:border-indigo-500 focus:outline-none"
            />
          </label>
        ))}
      </div>
    </div>
  );
}

export default function AuditPanel({
  documents,
  onDocumentsChanged,
}: AuditPanelProps) {
  const [poDocId, setPoDocId] = useState<string | null>(null);
  const [invDocId, setInvDocId] = useState<string | null>(null);
  const [poData, setPoData] = useState<ExtractedDocumentData | null>(null);
  const [invData, setInvData] = useState<ExtractedDocumentData | null>(null);
  const [audit, setAudit] = useState<AuditRunResponse | null>(null);
  const [label, setLabel] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [emailSubject, setEmailSubject] = useState<string | null>(null);
  const [emailBody, setEmailBody] = useState<string>("");
  const [emailNotice, setEmailNotice] = useState<string>("");
  const [copiedEmail, setCopiedEmail] = useState(false);
  const [isExporting, setIsExporting] = useState(false);
  const [fieldsConfirmed, setFieldsConfirmed] = useState(true);
  const [approvedMatches, setApprovedMatches] = useState<Record<string, string>>({});

  const poDocs = documents.filter((d) => {
    const lower = d.original_filename.toLowerCase();
    return lower.includes("po_") || lower.includes("purchase");
  });
  const invoiceDocs = documents.filter((d) => {
    const lower = d.original_filename.toLowerCase();
    return lower.includes("inv_") || lower.includes("invoice");
  });

  const loadSavedPair = useCallback(async (selectedPoId: string, selectedInvId: string) => {
    setError(null);
    setIsLoading(true);
    try {
      const [poExtracted, invExtracted] = await Promise.all([
        extractDocumentFields(selectedPoId),
        extractDocumentFields(selectedInvId),
      ]);
      const result = await runAuditCheck({
        po_document_id: selectedPoId,
        invoice_document_id: selectedInvId,
        po_data: poExtracted,
        invoice_data: invExtracted,
      });
      setPoDocId(selectedPoId);
      setInvDocId(selectedInvId);
      setPoData(poExtracted);
      setInvData(invExtracted);
      setAudit(result);
      const needsConfirm = Boolean(
        poExtracted.requires_confirmation || invExtracted.requires_confirmation
      );
      setFieldsConfirmed(!needsConfirm);
      const invMeta = documents.find((d) => d.id === selectedInvId);
      setLabel(invMeta?.original_filename.toUpperCase().includes("SYNTHETIC") ? "SYNTHETIC" : null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load saved PO/Invoice pair.");
    } finally {
      setIsLoading(false);
    }
  }, [documents]);

  // Automatically load the latest saved PO + Invoice pair on open.
  useEffect(() => {
    if (!audit && !isLoading && poDocs.length > 0 && invoiceDocs.length > 0) {
      void loadSavedPair(poDocs[0].id, invoiceDocs[0].id);
    }
  }, [audit, isLoading, poDocs, invoiceDocs, loadSavedPair]);

  const handleLoadDemo = async () => {
    setError(null);
    setIsLoading(true);
    try {
      const res = await createDemoPair();
      setLabel(res.label);
      setPoDocId(res.po_document_id);
      setInvDocId(res.invoice_document_id);
      setPoData(res.po_data);
      setInvData(res.invoice_data);
      setAudit(res.audit);
      onDocumentsChanged?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load demo pair.");
    } finally {
      setIsLoading(false);
    }
  };

  const handleRerun = async () => {
    if (!poData || !invData) return;
    setError(null);
    setIsLoading(true);
    try {
      const res = await runAuditCheck({
        po_document_id: poDocId,
        invoice_document_id: invDocId,
        po_data: poData,
        invoice_data: invData,
        approved_fuzzy_matches: approvedMatches,
      });
      setAudit(res);
      void logAuditEvent({
        event_type: "correction",
        subject: invData.doc_number || "Invoice vs PO",
        summary: `Re-ran invoice vs PO audit after field correction (${res.summary.issues_count ?? res.summary.total_findings} findings)`,
      }).catch(() => {});
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to re-run audit checks.");
    } finally {
      setIsLoading(false);
    }
  };

  const handleDraftEmail = async () => {
    if (!audit || !invData || !poData) return;
    setError(null);
    setCopiedEmail(false);
    try {
      const discrepancyFindings = audit.findings
        .filter((f) => f.severity !== "info")
        .map((f) => ({
          title: f.title,
          expected_value: f.expected_value,
          observed_value: f.observed_value,
          difference: f.difference,
          page: f.page,
        }));
      const draft = await draftVendorEmail({
        supplier_name: invData.supplier_name,
        invoice_number: invData.doc_number,
        po_number: poData.doc_number,
        findings: discrepancyFindings,
      });
      setEmailSubject(draft.subject);
      setEmailBody(draft.body);
      setEmailNotice(draft.notice);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to draft vendor email.");
    }
  };

  const handleCopyEmail = async () => {
    if (!emailSubject) return;
    try {
      await navigator.clipboard.writeText(`Subject: ${emailSubject}\n\n${emailBody}`);
      setCopiedEmail(true);
      setTimeout(() => setCopiedEmail(false), 2000);
    } catch {
      setError("Could not access clipboard. Select and copy the text manually.");
    }
  };

  const handleExportPdf = async () => {
    if (!audit) return;
    setError(null);
    setIsExporting(true);
    try {
      const blob = await exportReportPdf({
        report_title: "LedgerGuard — Invoice vs PO Audit Report",
        document_names: [
          poData?.doc_number ? `PO ${poData.doc_number}` : "Purchase Order",
          invData?.doc_number ? `Invoice ${invData.doc_number}` : "Invoice",
        ],
        findings: audit.findings.map((f) => ({
          title: f.title,
          category: "Invoice Audit",
          severity: f.severity,
          expected_value: f.expected_value,
          observed_value: f.observed_value,
          difference: f.difference,
          page: f.page,
          source_text: f.source_text,
          decision: "open",
        })),
        is_demo_data: label === "SYNTHETIC",
      });
      triggerBlobDownload(blob, "ledgerguard-invoice-audit-report.pdf");
      onDocumentsChanged?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to export PDF report.");
    } finally {
      setIsExporting(false);
    }
  };

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-base font-semibold text-slate-900">
              Invoice vs Purchase Order Audit
            </h2>
            {label && (
              <span className="rounded-full border border-amber-300 bg-amber-50 px-2.5 py-0.5 text-[11px] font-semibold text-amber-800">
                {label} DATA
              </span>
            )}
          </div>
          <p className="text-xs text-slate-500">
            Deterministic Decimal checks (no LLM math). Edit any extracted field and re-run checks.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={isLoading}
            onClick={() => void handleLoadDemo()}
            className="rounded-md bg-amber-600 px-4 py-2 text-xs font-medium text-white hover:bg-amber-700 disabled:opacity-50"
          >
            {isLoading ? "Running…" : "Generate & Load SYNTHETIC Demo Pair"}
          </button>
          {poData && invData && (
              <button
                type="button"
                disabled={isLoading || !fieldsConfirmed}
                title={!fieldsConfirmed ? "Confirm extracted fields first" : undefined}
                onClick={() => void handleRerun()}
                className="rounded bg-blue-700 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-blue-800 disabled:opacity-50"
              >
                Re-run Audit Checks
              </button>
          )}
          {audit && (
            <>
              <button
                type="button"
                disabled={isLoading}
                onClick={() => void handleDraftEmail()}
                className="rounded-md border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                Draft vendor email
              </button>
              <button
                type="button"
                disabled={isExporting}
                onClick={() => void handleExportPdf()}
                className="rounded-md border border-indigo-700 bg-white px-3 py-2 text-xs font-medium text-indigo-700 hover:bg-indigo-50 disabled:opacity-50"
              >
                {isExporting ? "Exporting…" : "Export PDF Report"}
              </button>
            </>
          )}
        </div>
      </div>

      {poDocs.length > 0 && invoiceDocs.length > 0 && (
        <div className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs">
          <label className="flex items-center gap-1.5 text-slate-600">
            <span>Saved PO:</span>
            <select
              value={poDocId ?? poDocs[0].id}
              onChange={(e) =>
                void loadSavedPair(e.target.value, invDocId ?? invoiceDocs[0].id)
              }
              className="rounded border border-slate-300 bg-white px-2 py-1 text-slate-800"
            >
              {poDocs.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.original_filename}
                </option>
              ))}
            </select>
          </label>
          <label className="flex items-center gap-1.5 text-slate-600">
            <span>Saved Invoice:</span>
            <select
              value={invDocId ?? invoiceDocs[0].id}
              onChange={(e) =>
                void loadSavedPair(poDocId ?? poDocs[0].id, e.target.value)
              }
              className="rounded border border-slate-300 bg-white px-2 py-1 text-slate-800"
            >
              {invoiceDocs.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.original_filename}
                </option>
              ))}
            </select>
          </label>
        </div>
      )}

      {poData && invData && (poData.requires_confirmation || invData.requires_confirmation) && (
        <div className="rounded border border-amber-300 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-950 space-y-2">
          <div>
            <strong>External provider &amp; confirmation notice: </strong>
            {invData.external_llm_notice ||
              poData.external_llm_notice ||
              "Document text is sent to an external LLM provider when template parsing is incomplete. Highlighted fields were not found verbatim in the page text."}
          </div>
          {(invData.extraction_status || poData.extraction_status) && (
            <div className="font-mono text-[11px] text-amber-900">
              Status: {invData.extraction_status || poData.extraction_status}
            </div>
          )}
          <label className="flex items-center gap-2 font-medium">
            <input
              type="checkbox"
              checked={fieldsConfirmed}
              onChange={(e) => setFieldsConfirmed(e.target.checked)}
              className="h-3.5 w-3.5 accent-blue-700"
            />
            <span>
              I have reviewed and confirmed all extracted fields (including any highlighted fields) before running checks.
            </span>
          </label>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800"
        >
          <strong>Audit error:</strong> {error}
        </div>
      )}

      {poData && invData && (
        <>
          {/* PO vs Invoice Summary Side by Side */}
          <div className="grid gap-3 md:grid-cols-2">
            {[
              { title: "Purchase Order Summary", d: poData },
              { title: "Invoice Summary", d: invData },
            ].map(({ title, d }) => (
              <div
                key={title}
                className="overflow-hidden rounded border border-slate-200 bg-white"
              >
                <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50 px-3 py-2">
                  <span className="text-xs font-semibold uppercase tracking-wide text-slate-700">
                    {title}
                  </span>
                  <span className="font-mono text-[11px] font-medium text-slate-600">
                    {d.doc_number || "—"}
                  </span>
                </div>
                <dl className="grid grid-cols-2 gap-x-3 gap-y-1.5 px-3 py-2.5 text-[11px]">
                  <div>
                    <dt className="text-slate-500">Supplier</dt>
                    <dd className="truncate font-medium text-slate-900">
                      {d.supplier_name || "—"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Supplier GSTIN</dt>
                    <dd className="font-mono text-slate-800">
                      {d.supplier_gstin || "—"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Date</dt>
                    <dd className="text-slate-800">{d.doc_date || "—"}</dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Place of Supply</dt>
                    <dd className="truncate text-slate-800">
                      {d.place_of_supply || "—"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Subtotal</dt>
                    <dd className="font-mono text-slate-900">
                      {d.subtotal ?? "—"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Grand Total</dt>
                    <dd className="font-mono font-semibold text-slate-900">
                      {d.grand_total ?? "—"}
                    </dd>
                  </div>
                </dl>
              </div>
            ))}
          </div>

          {/* Line-Item Comparison Table (mismatches highlighted) */}
          <div className="overflow-hidden rounded border border-slate-200 bg-white">
            <div className="border-b border-slate-200 bg-slate-50 px-3 py-2 text-xs font-semibold uppercase tracking-wide text-slate-700">
              Line-Item Comparison (PO vs Invoice)
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50/60 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-3 py-2">Description</th>
                    <th className="px-3 py-2 text-right">PO Qty</th>
                    <th className="px-3 py-2 text-right">Inv Qty</th>
                    <th className="px-3 py-2 text-right">PO Rate</th>
                    <th className="px-3 py-2 text-right">Inv Rate</th>
                    <th className="px-3 py-2 text-right">PO Total</th>
                    <th className="px-3 py-2 text-right">Inv Total</th>
                    <th className="px-3 py-2 text-right">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {invData.line_items.map((invItem, idx) => {
                    const poItem = poData.line_items.find(
                      (p) =>
                        p.description.trim().toLowerCase() ===
                        invItem.description.trim().toLowerCase()
                    );
                    const qtyMismatch =
                      poItem && Number(poItem.quantity) !== Number(invItem.quantity);
                    const rateMismatch =
                      poItem && Number(poItem.unit_price) !== Number(invItem.unit_price);
                    const totalMismatch =
                      poItem && Number(poItem.line_total) !== Number(invItem.line_total);
                    const hasIssue = !poItem || qtyMismatch || rateMismatch || totalMismatch;
                    return (
                      <tr
                        key={`${invItem.description}-${idx}`}
                        className={hasIssue ? "bg-red-50/60" : "hover:bg-slate-50"}
                      >
                        <td className="px-3 py-2 font-medium text-slate-900">
                          {invItem.description}
                        </td>
                        <td className="px-3 py-2 text-right font-mono text-slate-700">
                          {poItem ? poItem.quantity : "—"}
                        </td>
                        <td
                          className={`px-3 py-2 text-right font-mono ${
                            qtyMismatch ? "font-semibold text-red-800" : "text-slate-700"
                          }`}
                        >
                          {invItem.quantity}
                        </td>
                        <td className="px-3 py-2 text-right font-mono text-slate-700">
                          {poItem ? poItem.unit_price : "—"}
                        </td>
                        <td
                          className={`px-3 py-2 text-right font-mono ${
                            rateMismatch ? "font-semibold text-red-800" : "text-slate-700"
                          }`}
                        >
                          {invItem.unit_price}
                        </td>
                        <td className="px-3 py-2 text-right font-mono text-slate-700">
                          {poItem ? poItem.line_total : "—"}
                        </td>
                        <td
                          className={`px-3 py-2 text-right font-mono ${
                            totalMismatch ? "font-semibold text-red-800" : "text-slate-700"
                          }`}
                        >
                          {invItem.line_total}
                        </td>
                        <td className="px-3 py-2 text-right">
                          {hasIssue ? (
                            <span className="inline-flex rounded border border-red-300 bg-red-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-red-800">
                              {!poItem ? "Unmatched" : "Mismatch"}
                            </span>
                          ) : (
                            <span className="inline-flex rounded border border-emerald-300 bg-emerald-50 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-emerald-800">
                              Match
                            </span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <FieldEditor
              title="Purchase Order Fields (Editable)"
              badge={label || "EXTRACTED"}
              data={poData}
              onChange={setPoData}
            />
            <FieldEditor
              title="Invoice Fields (Editable)"
              badge={label || "EXTRACTED"}
              data={invData}
              onChange={setInvData}
            />
          </div>
        </>
      )}

      {audit && (() => {
        const issueFindings = audit.findings.filter((f) => f.severity !== "info");
        const passedChecks = audit.findings.filter((f) => f.severity === "info");
        return (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="font-semibold text-slate-800">
                Findings ({issueFindings.length}):
              </span>
              <span className="rounded border border-red-300 bg-red-100 px-2 py-0.5 text-red-900">
                Critical: {audit.summary.critical}
              </span>
              <span className="rounded border border-orange-300 bg-orange-100 px-2 py-0.5 text-orange-900">
                High: {audit.summary.high}
              </span>
              <span className="rounded border border-amber-300 bg-amber-100 px-2 py-0.5 text-amber-900">
                Medium: {audit.summary.medium}
              </span>
              <span className="rounded border border-emerald-300 bg-emerald-50 px-2 py-0.5 text-emerald-800">
                Passed checks: {passedChecks.length}
              </span>
            </div>

            <div className="space-y-2">
              {issueFindings.map((f, idx) => (
                <div
                  key={`${f.code}-${idx}`}
                  className="rounded-lg border border-slate-200 bg-white p-3 text-xs space-y-1.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span
                        className={`rounded border px-2 py-0.5 text-[10px] font-bold uppercase ${SEVERITY_STYLE[f.severity]}`}
                      >
                        {f.severity}
                      </span>
                      <span className="font-semibold text-slate-900">{f.title}</span>
                    </div>
                    <span className="font-mono text-[11px] text-slate-400">
                      {f.page ? `Page ${f.page}` : "Page —"} · {f.code}
                    </span>
                  </div>

                  <div className="grid grid-cols-1 gap-1 sm:grid-cols-3 text-[11px]">
                    <div>
                      <span className="text-slate-500">Expected: </span>
                      <span className="font-mono font-medium text-slate-800">
                        {f.expected_value ?? "—"}
                      </span>
                    </div>
                    <div>
                      <span className="text-slate-500">Observed: </span>
                      <span className="font-mono font-medium text-slate-800">
                        {f.observed_value ?? "—"}
                      </span>
                    </div>
                    <div>
                      <span className="text-slate-500">Difference: </span>
                      <span className="font-mono font-semibold text-red-700">
                        {f.difference ?? "—"}
                      </span>
                    </div>
                  </div>

                  {f.source_text && (
                    <p className="rounded bg-slate-50 px-2 py-1 font-mono text-[11px] text-slate-600">
                      Source: {f.source_text}
                    </p>
                  )}

                  {f.note && (
                    <p className="text-[11px] italic text-amber-800">{f.note}</p>
                  )}

                  {f.code === "po_fuzzy_match_pending" &&
                    f.observed_value &&
                    f.expected_value &&
                    poData &&
                    invData && (
                      <div className="pt-1">
                        <button
                          type="button"
                          onClick={() => {
                            const nextApprovals = {
                              ...approvedMatches,
                              [f.observed_value as string]: f.expected_value as string,
                            };
                            setApprovedMatches(nextApprovals);
                            setIsLoading(true);
                            void runAuditCheck({
                              po_document_id: poDocId,
                              invoice_document_id: invDocId,
                              po_data: poData,
                              invoice_data: invData,
                              approved_fuzzy_matches: nextApprovals,
                            })
                              .then((res) => setAudit(res))
                              .catch((err) =>
                                setError(
                                  err instanceof Error
                                    ? err.message
                                    : "Failed to approve fuzzy match."
                                )
                              )
                              .finally(() => setIsLoading(false));
                          }}
                          className="rounded bg-blue-700 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-blue-800"
                        >
                          Approve match &amp; re-check
                        </button>
                      </div>
                    )}
                </div>
              ))}
            </div>

            {passedChecks.length > 0 && (
              <div className="rounded-lg border border-emerald-200 bg-emerald-50/40 p-3 space-y-2">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-emerald-900">
                  Passed Checks ({passedChecks.length}) — excluded from finding counts
                </h3>
                <div className="space-y-1.5">
                  {passedChecks.map((f, idx) => (
                    <div
                      key={`pass-${f.code}-${idx}`}
                      className="rounded border border-emerald-200 bg-white px-3 py-2 text-xs"
                    >
                      <span className="mr-2 rounded border border-emerald-300 bg-emerald-50 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-emerald-800">
                        Passed
                      </span>
                      <span className="font-medium text-slate-900">{f.title}</span>
                      <span className="ml-2 font-mono text-[11px] text-slate-600">
                        {f.observed_value ?? ""}
                      </span>
                      {f.note && (
                        <span className="ml-2 italic text-amber-800">({f.note})</span>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}

            <AboutResultPanel
              mode="invoice-audit"
              ruleCount={audit.findings.length}
              aiCount={
                poData?.external_llm_used || invData?.external_llm_used ? 1 : 0
              }
              llmStatus={invData?.extraction_status || poData?.extraction_status}
            />
          </div>
        );
      })()}

      {emailSubject !== null && (
        <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">
                Draft vendor email (template — no LLM)
              </h3>
              <p className="text-[11px] text-slate-500">
                {emailNotice || "Draft only — never sent automatically."}
              </p>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => void handleCopyEmail()}
                className="rounded-md bg-indigo-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-800"
              >
                {copiedEmail ? "Copied!" : "Copy email"}
              </button>
              <button
                type="button"
                onClick={() => setEmailSubject(null)}
                className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-700 hover:bg-slate-100"
              >
                Close
              </button>
            </div>
          </div>

          <label className="block text-xs">
            <span className="font-medium text-slate-600">Subject</span>
            <input
              type="text"
              value={emailSubject}
              onChange={(e) => setEmailSubject(e.target.value)}
              className="mt-1 w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900"
            />
          </label>

          <label className="block text-xs">
            <span className="font-medium text-slate-600">Body (editable)</span>
            <textarea
              rows={9}
              value={emailBody}
              onChange={(e) => setEmailBody(e.target.value)}
              className="mt-1 w-full rounded border border-slate-300 bg-white p-2.5 font-mono text-xs leading-relaxed text-slate-900"
            />
          </label>
        </div>
      )}
    </section>
  );
}
