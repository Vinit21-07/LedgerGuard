"use client";

import { useCallback, useEffect, useState } from "react";
import AboutResultPanel from "@/components/AboutResultPanel";
import LanguageToggle from "@/components/LanguageToggle";
import ManualInvoiceEntry from "@/components/ManualInvoiceEntry";
import { computeDocumentPreview } from "@/lib/decimalPreview";
import { ExplanationLang, getInvoiceExplanation } from "@/lib/explanations";
import { formatINR, formatINRDiff } from "@/lib/format";
import {
  AuditRunResponse,
  createDemoPair,
  DocumentSummary,
  draftVendorEmail,
  exportReportPdf,
  extractDocumentFields,
  ExtractedDocumentData,
  fetchAuditMatches,
  InvoiceMatchEntry,
  LineItem,
  runAuditCheck,
  Severity,
  triggerBlobDownload,
  updateDocumentMeta,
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
  printedData,
  onChange,
}: {
  title: string;
  badge: string;
  data: ExtractedDocumentData;
  printedData: ExtractedDocumentData;
  onChange: (next: ExtractedDocumentData) => void;
}) {
  const preview = computeDocumentPreview(data, printedData);
  const hasParsedLineRates = data.line_items.some(
    (item) => item.gst_rate !== null && item.gst_rate !== undefined && item.gst_rate !== ""
  );
  const [showLineGstRates, setShowLineGstRates] = useState(hasParsedLineRates);
  const showGstCol = showLineGstRates || hasParsedLineRates;

  const setGstRate = (value: string) => {
    onChange({ ...data, gst_rate: value === "" ? null : value });
  };

  const setItemField = (
    idx: number,
    key: "description" | "quantity" | "unit_price" | "gst_rate",
    value: string
  ) => {
    const nextItems = data.line_items.map((item, i) =>
      i === idx
        ? { ...item, [key]: key === "gst_rate" && value === "" ? null : value }
        : item
    );
    onChange({ ...data, line_items: nextItems });
  };

  const addLineItem = () => {
    onChange({
      ...data,
      line_items: [
        ...data.line_items,
        {
          description: "",
          quantity: "1",
          unit_price: "0.00",
          line_total: "0.00",
        },
      ],
    });
  };

  const removeLineItem = (idx: number) => {
    onChange({
      ...data,
      line_items: data.line_items.filter((_, i) => i !== idx),
    });
  };

  const totalRows = preview.isIntraState
    ? [
        preview.totals.subtotal,
        preview.totals.cgst,
        preview.totals.sgst,
        preview.totals.grandTotal,
      ]
    : [
        preview.totals.subtotal,
        preview.totals.igst,
        preview.totals.grandTotal,
      ];

  return (
    <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
        <span className="rounded border border-amber-300 bg-amber-50 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-amber-800">
          {badge}
        </span>
      </div>

      {/* Read-only document metadata */}
      <dl className="grid grid-cols-1 gap-x-3 gap-y-1.5 rounded border border-slate-200 bg-white px-3 py-2 text-[11px] sm:grid-cols-2">
        <div>
          <dt className="text-slate-500">Document #</dt>
          <dd className="font-mono text-slate-900">{data.doc_number || "—"}</dd>
        </div>
        <div>
          <dt className="text-slate-500">Date</dt>
          <dd className="text-slate-900">{data.doc_date || "—"}</dd>
        </div>
        <div>
          <dt className="text-slate-500">Supplier</dt>
          <dd className="truncate font-medium text-slate-900">{data.supplier_name || "—"}</dd>
        </div>
        <div>
          <dt className="text-slate-500">Supplier GSTIN</dt>
          <dd className="font-mono text-slate-900">{data.supplier_gstin || "—"}</dd>
        </div>
        <div>
          <dt className="text-slate-500">Buyer</dt>
          <dd className="truncate text-slate-900">{data.buyer_name || "—"}</dd>
        </div>
        <div>
          <dt className="text-slate-500">Place of Supply</dt>
          <dd className="truncate text-slate-900">{data.place_of_supply || "—"}</dd>
        </div>
      </dl>

      {/* Editable GST Rate */}
      <div className="max-w-[200px]">
        <label className="block text-xs">
          <span className="font-medium text-slate-700">GST Rate (%) — editable</span>
          <input
            type="text"
            inputMode="decimal"
            value={data.gst_rate ?? ""}
            onChange={(e) => setGstRate(e.target.value)}
            className={`mt-0.5 w-full rounded border px-2 py-1 text-xs font-mono text-slate-900 focus:outline-none ${
              preview.gstRateError
                ? "border-red-500 bg-red-50 focus:border-red-600"
                : "border-slate-300 bg-white focus:border-indigo-600"
            }`}
          />
          {preview.gstRateError && (
            <span className="mt-0.5 block text-[11px] font-medium text-red-700">
              {preview.gstRateError}
            </span>
          )}
        </label>
      </div>

      {/* Editable Line Items (description, quantity, unit price only) */}
      <div className="space-y-1.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs font-medium text-slate-700">
            Line Items (edit description, quantity &amp; unit price)
          </span>
          <div className="flex items-center gap-3">
            <label className="inline-flex items-center gap-1.5 text-[11px] font-medium text-slate-600">
              <input
                type="checkbox"
                checked={showGstCol}
                onChange={(e) => setShowLineGstRates(e.target.checked)}
                className="h-3.5 w-3.5 accent-indigo-700"
              />
              <span>Different GST rates</span>
            </label>
            <button
              type="button"
              onClick={addLineItem}
              className="rounded border border-indigo-300 bg-white px-2 py-0.5 text-[11px] font-semibold text-indigo-700 hover:bg-indigo-50"
            >
              + Add item
            </button>
          </div>
        </div>
        <div className="overflow-x-auto rounded border border-slate-200 bg-white">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-100 text-[11px] text-slate-600">
              <tr>
                <th className="px-2 py-1.5 min-w-[140px]">Description</th>
                <th className="px-2 py-1.5 w-20">Qty</th>
                <th className="px-2 py-1.5 w-24">Unit Price</th>
                {showGstCol && <th className="px-2 py-1.5 w-20">GST %</th>}
                <th className="px-2 py-1.5 text-right w-28">Calculated</th>
                <th className="px-2 py-1.5 text-right w-28">Printed on document</th>
                <th className="px-2 py-1.5 w-10" aria-label="Remove" />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.line_items.map((item, idx) => {
                const linePrev = preview.lines[idx];
                return (
                  <tr
                    key={idx}
                    className={linePrev?.differs ? "bg-amber-50/70" : undefined}
                  >
                    <td className="p-1 align-top">
                      <input
                        type="text"
                        value={item.description}
                        onChange={(e) => setItemField(idx, "description", e.target.value)}
                        className="w-full rounded border border-slate-200 px-1.5 py-1 text-xs"
                      />
                    </td>
                    <td className="p-1 align-top">
                      <input
                        type="text"
                        inputMode="decimal"
                        value={String(item.quantity)}
                        onChange={(e) => setItemField(idx, "quantity", e.target.value)}
                        className={`w-full rounded border px-1.5 py-1 text-xs font-mono ${
                          linePrev?.qtyError
                            ? "border-red-500 bg-red-50"
                            : "border-slate-200 bg-white"
                        }`}
                      />
                      {linePrev?.qtyError && (
                        <span className="mt-0.5 block text-[10px] text-red-700">
                          {linePrev.qtyError}
                        </span>
                      )}
                    </td>
                    <td className="p-1 align-top">
                      <input
                        type="text"
                        inputMode="decimal"
                        value={String(item.unit_price)}
                        onChange={(e) => setItemField(idx, "unit_price", e.target.value)}
                        className={`w-full rounded border px-1.5 py-1 text-xs font-mono ${
                          linePrev?.priceError
                            ? "border-red-500 bg-red-50"
                            : "border-slate-200 bg-white"
                        }`}
                      />
                      {linePrev?.priceError && (
                        <span className="mt-0.5 block text-[10px] text-red-700">
                          {linePrev.priceError}
                        </span>
                      )}
                    </td>
                    {showGstCol && (
                      <td className="p-1 align-top">
                        <input
                          type="text"
                          inputMode="decimal"
                          value={item.gst_rate ?? ""}
                          onChange={(e) => setItemField(idx, "gst_rate", e.target.value)}
                          placeholder={data.gst_rate ?? "0"}
                          className="w-full rounded border border-slate-200 bg-white px-1.5 py-1 text-xs font-mono"
                        />
                      </td>
                    )}
                    <td
                      className={`px-2 py-1.5 text-right align-top font-mono ${
                        linePrev?.differs
                          ? "font-semibold text-red-800"
                          : "text-slate-900"
                      }`}
                    >
                      {linePrev?.calculatedLineTotal
                        ? formatINR(linePrev.calculatedLineTotal)
                        : "—"}
                      {linePrev?.differs && linePrev.diff && (
                        <span className="block text-[10px] font-semibold text-red-700">
                          ({formatINRDiff(linePrev.diff)})
                        </span>
                      )}
                    </td>
                    <td className="px-2 py-1.5 text-right align-top font-mono text-slate-600">
                      {formatINR(linePrev?.printedLineTotal)}
                    </td>
                    <td className="p-1 text-center align-top">
                      <button
                        type="button"
                        onClick={() => removeLineItem(idx)}
                        aria-label={`Remove ${item.description || `item ${idx + 1}`}`}
                        className="rounded px-1.5 py-0.5 text-xs font-semibold text-slate-400 hover:bg-red-50 hover:text-red-700"
                      >
                        ×
                      </button>
                    </td>
                  </tr>
                );
              })}
              {data.line_items.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-3 py-3 text-center text-slate-500">
                    No line items. Click &ldquo;+ Add item&rdquo; to add one.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Calculated vs Printed on document totals (never overwrites printed values) */}
      <div className="overflow-x-auto rounded border border-slate-200 bg-white">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-100 text-[11px] text-slate-600">
            <tr>
              <th className="px-2.5 py-1.5">Amount</th>
              <th className="px-2.5 py-1.5 text-right">Calculated</th>
              <th className="px-2.5 py-1.5 text-right">Printed on document</th>
              <th className="px-2.5 py-1.5 text-right">Difference</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {totalRows.map((row) => (
              <tr
                key={row.label}
                className={
                  row.differs
                    ? "bg-red-50/70"
                    : row.label === "Grand Total"
                      ? "bg-slate-50 font-semibold"
                      : undefined
                }
              >
                <td className="px-2.5 py-1.5 font-medium text-slate-800">
                  {row.label}
                </td>
                <td
                  className={`px-2.5 py-1.5 text-right font-mono ${
                    row.differs ? "font-semibold text-red-800" : "text-slate-900"
                  }`}
                >
                  {formatINR(row.calculated)}
                </td>
                <td className="px-2.5 py-1.5 text-right font-mono text-slate-600">
                  {formatINR(row.printed)}
                </td>
                <td
                  className={`px-2.5 py-1.5 text-right font-mono font-semibold ${
                    row.differs ? "text-red-700" : "text-emerald-700"
                  }`}
                >
                  {row.printed === null
                    ? "—"
                    : row.differs
                      ? formatINRDiff(row.diff)
                      : "Match"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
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
  const [printedPoData, setPrintedPoData] = useState<ExtractedDocumentData | null>(null);
  const [printedInvData, setPrintedInvData] = useState<ExtractedDocumentData | null>(null);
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
  const [explanationLang, setExplanationLang] = useState<ExplanationLang>("en");
  const [showManualEntry, setShowManualEntry] = useState(false);
  const [unpairedInvoices, setUnpairedInvoices] = useState<InvoiceMatchEntry[]>([]);

  const poDocs = documents.filter((d) =>
    d.doc_type ? d.doc_type === "po" : false
  );
  const invoiceDocs = documents.filter((d) =>
    d.doc_type ? d.doc_type === "invoice" : false
  );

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
        log_event: false,
      });
      setPoDocId(selectedPoId);
      setInvDocId(selectedInvId);
      setPoData(poExtracted);
      setInvData(invExtracted);
      setPrintedPoData(poExtracted);
      setPrintedInvData(invExtracted);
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

  // Automatically load the first cleanly matched PO + Invoice pair; never guess ambiguous ones.
  useEffect(() => {
    if (audit || isLoading || documents.length === 0) return;
    let cancelled = false;
    void fetchAuditMatches()
      .then((res) => {
        if (cancelled) return;
        setUnpairedInvoices(res.invoices.filter((m) => m.status !== "matched"));
        const firstMatched = res.invoices.find(
          (m) => m.status === "matched" && m.paired_po_document_id
        );
        if (firstMatched && firstMatched.paired_po_document_id) {
          void loadSavedPair(
            firstMatched.paired_po_document_id,
            firstMatched.invoice_document_id
          );
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [audit, isLoading, documents.length, loadSavedPair]);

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
      setPrintedPoData(res.po_data);
      setPrintedInvData(res.invoice_data);
      setAudit(res.audit);
      onDocumentsChanged?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load demo pair.");
    } finally {
      setIsLoading(false);
    }
  };

  const hasInputErrors = Boolean(
    (poData && computeDocumentPreview(poData, printedPoData).hasErrors) ||
      (invData && computeDocumentPreview(invData, printedInvData).hasErrors)
  );

  const handleRerun = async () => {
    if (!poData || !invData || hasInputErrors) return;
    setError(null);
    setIsLoading(true);
    try {
      const res = await runAuditCheck({
        po_document_id: poDocId,
        invoice_document_id: invDocId,
        po_data: poData,
        invoice_data: invData,
        approved_fuzzy_matches: approvedMatches,
        is_correction: true,
      });
      setAudit(res);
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
      const hasStoredDocs = Boolean(poDocId && invDocId);
      const blob = await exportReportPdf({
        report_title: "PayParakh — Invoice vs PO Audit Report",
        document_names: [
          poData?.doc_number ? `PO ${poData.doc_number}` : "Purchase Order",
          invData?.doc_number ? `Invoice ${invData.doc_number}` : "Invoice",
        ],
        document_ids: hasStoredDocs ? [poDocId as string, invDocId as string] : [],
        use_server_data: hasStoredDocs,
        findings: hasStoredDocs
          ? []
          : audit.findings.map((f) => ({
              document_name: invData?.doc_number || "Manual entry",
              title: f.title,
              category: "Invoice Audit",
              severity: f.severity,
              expected_value: f.expected_value,
              observed_value: f.observed_value,
              difference: f.difference,
              page: f.page,
              source_text: f.source_text,
              explanation: f.note,
              decision: "open",
            })),
        is_demo_data: label === "SYNTHETIC",
      });
      triggerBlobDownload(blob, "payparakh-invoice-audit-report.pdf");
      onDocumentsChanged?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to export PDF report.");
    } finally {
      setIsExporting(false);
    }
  };

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-4 sm:p-6 shadow-sm space-y-5">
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
            Exact arithmetic checks on your invoice and PO. Edit any field below and re-run checks.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={isLoading}
            onClick={() => setShowManualEntry((v) => !v)}
            className="rounded-md border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-50"
          >
            {showManualEntry ? "Close manual entry" : "Enter invoice manually"}
          </button>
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
                disabled={isLoading || !fieldsConfirmed || hasInputErrors}
                title={
                  hasInputErrors
                    ? "Fix negative or non-numeric inputs first"
                    : !fieldsConfirmed
                      ? "Confirm extracted fields first"
                      : undefined
                }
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

      {showManualEntry && (
        <ManualInvoiceEntry
          poDocs={poDocs}
          initialPoDocId={poDocId}
          initialPoData={poData}
          onCancel={() => setShowManualEntry(false)}
          onCompleted={({ poDocId: nextPoId, poData: nextPo, invoiceData: nextInv, audit: nextAudit }) => {
            setPoDocId(nextPoId);
            setInvDocId(null);
            setPoData(nextPo);
            setInvData(nextInv);
            setPrintedPoData(nextPo);
            setPrintedInvData(nextInv);
            setAudit(nextAudit);
            setLabel("Manual entry");
            setFieldsConfirmed(true);
            setShowManualEntry(false);
          }}
        />
      )}

      {unpairedInvoices.length > 0 && (
        <div className="rounded-lg border border-amber-300 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-950 space-y-2">
          <div className="font-semibold">
            Choose a Purchase Order for unmatched or ambiguous invoices:
          </div>
          {unpairedInvoices.map((entry) => (
            <div
              key={entry.invoice_document_id}
              className="flex flex-wrap items-center justify-between gap-2"
            >
              <span>
                <strong>{entry.invoice_filename}</strong>{" "}
                <span className="text-amber-800">
                  ({entry.status === "ambiguous" ? "multiple POs match" : "no matching PO"})
                </span>
              </span>
              <select
                defaultValue=""
                aria-label={`Select PO for ${entry.invoice_filename}`}
                onChange={(e) => {
                  const chosenPoId = e.target.value;
                  if (!chosenPoId) return;
                  void updateDocumentMeta(entry.invoice_document_id, {
                    paired_po_document_id: chosenPoId,
                  })
                    .then(() => {
                      setUnpairedInvoices((prev) =>
                        prev.filter(
                          (x) => x.invoice_document_id !== entry.invoice_document_id
                        )
                      );
                      void loadSavedPair(chosenPoId, entry.invoice_document_id);
                      onDocumentsChanged?.();
                    })
                    .catch((err) =>
                      setError(
                        err instanceof Error ? err.message : "Failed to save PO choice."
                      )
                    );
                }}
                className="rounded border border-amber-400 bg-white px-2 py-1 text-xs text-slate-900"
              >
                <option value="">Choose PO…</option>
                {entry.candidates.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.original_filename}
                    {c.doc_number ? ` (${c.doc_number})` : ""}
                  </option>
                ))}
              </select>
            </div>
          ))}
        </div>
      )}

      {audit?.paired_po_filename && (
        <div className="text-xs text-slate-600">
          Paired PO: <strong className="text-slate-900">{audit.paired_po_filename}</strong>
          {audit.paired_po_number ? ` (${audit.paired_po_number})` : ""}
        </div>
      )}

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
            <strong>Please review before running checks: </strong>
            Some fields were read automatically or need verification. Highlighted fields could not be confirmed verbatim on the document page.
          </div>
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
          {/* Total Difference Banner (computed in backend with Decimal) */}
          {audit?.comparison && (() => {
            const totals = audit.comparison.totals;
            const dir = totals.difference_direction;
            const bannerClass =
              dir === "higher"
                ? "border-red-300 bg-red-50 text-red-950"
                : dir === "lower"
                  ? "border-amber-300 bg-amber-50 text-amber-950"
                  : dir === "equal"
                    ? "border-emerald-300 bg-emerald-50 text-emerald-950"
                    : "border-slate-300 bg-slate-50 text-slate-800";
            return (
              <div
                className={`flex flex-wrap items-center justify-between gap-4 rounded-lg border px-4 py-3 ${bannerClass}`}
              >
                <div>
                  <div className="text-[11px] font-semibold uppercase tracking-wide opacity-80">
                    Total Difference (Invoice vs PO)
                  </div>
                  <div className="mt-0.5 flex flex-wrap items-baseline gap-2">
                    <span className="font-mono text-lg font-bold">
                      {dir === "missing"
                        ? "Unavailable"
                        : `${formatINRDiff(totals.grand_total_diff ?? "0.00")}${
                            totals.grand_total_pct ? ` (${totals.grand_total_pct})` : ""
                          }`}
                    </span>
                    <span className="text-xs font-medium">
                      {dir === "higher"
                        ? "Invoice grand total is higher than matched PO"
                        : dir === "lower"
                          ? "Invoice grand total is lower than matched PO"
                          : dir === "equal"
                            ? "Invoice grand total matches PO exactly"
                            : "Grand total missing on PO or invoice"}
                    </span>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-4 text-xs">
                  <div>
                    <div className="text-[10px] uppercase tracking-wide opacity-75">
                      PO Grand Total
                    </div>
                    <div className="font-mono font-semibold">
                      {formatINR(totals.po_grand_total)}
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] uppercase tracking-wide opacity-75">
                      Invoice Grand Total
                    </div>
                    <div className="font-mono font-semibold">
                      {formatINR(totals.inv_grand_total)}
                    </div>
                  </div>
                </div>
              </div>
            );
          })()}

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
                    <dd
                      className={`font-mono ${
                        audit?.comparison?.totals.subtotal_mismatch
                          ? "font-semibold text-red-800"
                          : "text-slate-900"
                      }`}
                    >
                      {formatINR(d.subtotal)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Grand Total</dt>
                    <dd
                      className={`font-mono font-semibold ${
                        audit?.comparison?.totals.grand_total_mismatch
                          ? "text-red-800"
                          : "text-slate-900"
                      }`}
                    >
                      {formatINR(d.grand_total)}
                    </dd>
                  </div>
                </dl>
              </div>
            ))}
          </div>

          {/* Side-by-Side Line-Item & Totals Comparison Table (100% backend Decimal math) */}
          <div className="overflow-hidden rounded border border-slate-200 bg-white">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-3 py-2">
              <span className="text-xs font-semibold uppercase tracking-wide text-slate-700">
                Side-by-Side Comparison (PO vs Invoice)
              </span>
              <span className="text-[11px] text-slate-500">
                All amounts verified with exact calculations
              </span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50/60 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-3 py-2">Item</th>
                    <th className="px-3 py-2 text-right">PO Qty</th>
                    <th className="px-3 py-2 text-right">Inv Qty</th>
                    <th className="px-3 py-2 text-right">PO Price</th>
                    <th className="px-3 py-2 text-right">Inv Price</th>
                    <th className="px-3 py-2 text-right">PO Total</th>
                    <th className="px-3 py-2 text-right">Inv Total</th>
                    <th className="px-3 py-2 text-right">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(audit?.comparison?.rows ?? []).length > 0 ? (
                    (audit?.comparison?.rows ?? []).map((row, idx) => {
                      const hasIssue = row.status !== "match";
                      const badgeLabel =
                        row.status === "invoice_only"
                          ? "Invoice only"
                          : row.status === "po_only"
                            ? "PO only"
                            : row.status === "mismatch"
                              ? "Mismatch"
                              : "Match";
                      return (
                        <tr
                          key={`${row.description}-${idx}`}
                          className={hasIssue ? "bg-red-50/60" : "hover:bg-slate-50"}
                        >
                          <td className="px-3 py-2 font-medium text-slate-900">
                            {row.description}
                          </td>
                          <td className="px-3 py-2 text-right font-mono text-slate-700">
                            {row.po_quantity ?? "—"}
                          </td>
                          <td
                            className={`px-3 py-2 text-right font-mono ${
                              row.qty_mismatch
                                ? "bg-red-100/70 font-semibold text-red-900"
                                : "text-slate-700"
                            }`}
                          >
                            <div>{row.inv_quantity ?? "—"}</div>
                            {row.qty_mismatch && row.qty_diff && (
                              <div className="text-[10px] font-semibold text-red-700">
                                ({row.qty_diff})
                              </div>
                            )}
                          </td>
                          <td className="px-3 py-2 text-right font-mono text-slate-700">
                            {formatINR(row.po_unit_price)}
                          </td>
                          <td
                            className={`px-3 py-2 text-right font-mono ${
                              row.unit_price_mismatch
                                ? "bg-red-100/70 font-semibold text-red-900"
                                : "text-slate-700"
                            }`}
                          >
                            <div>{formatINR(row.inv_unit_price)}</div>
                            {row.unit_price_mismatch && row.unit_price_diff && (
                              <div className="text-[10px] font-semibold text-red-700">
                                ({formatINRDiff(row.unit_price_diff)})
                              </div>
                            )}
                          </td>
                          <td className="px-3 py-2 text-right font-mono text-slate-700">
                            {formatINR(row.po_line_total)}
                          </td>
                          <td
                            className={`px-3 py-2 text-right font-mono ${
                              row.line_total_mismatch
                                ? "bg-red-100/70 font-semibold text-red-900"
                                : "text-slate-700"
                            }`}
                          >
                            <div>{formatINR(row.inv_line_total)}</div>
                            {row.line_total_mismatch && row.line_total_diff && (
                              <div className="text-[10px] font-semibold text-red-700">
                                ({formatINRDiff(row.line_total_diff)})
                              </div>
                            )}
                          </td>
                          <td className="px-3 py-2 text-right">
                            {hasIssue ? (
                              <span className="inline-flex rounded border border-red-300 bg-red-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-red-800">
                                {badgeLabel}
                              </span>
                            ) : (
                              <span className="inline-flex rounded border border-emerald-300 bg-emerald-50 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-emerald-800">
                                Match
                              </span>
                            )}
                          </td>
                        </tr>
                      );
                    })
                  ) : (
                    <tr>
                      <td colSpan={8} className="px-3 py-4 text-center text-slate-500">
                        Run audit checks to compute side-by-side comparison.
                      </td>
                    </tr>
                  )}
                </tbody>
                {audit?.comparison && (() => {
                  const t = audit.comparison.totals;
                  return (
                    <tfoot className="border-t-2 border-slate-200 bg-slate-50 text-xs">
                      <tr className={t.subtotal_mismatch ? "bg-red-50/70" : ""}>
                        <td colSpan={5} className="px-3 py-2 font-medium text-slate-700">
                          Subtotal
                        </td>
                        <td className="px-3 py-2 text-right font-mono text-slate-800">
                          {formatINR(t.po_subtotal)}
                        </td>
                        <td
                          className={`px-3 py-2 text-right font-mono ${
                            t.subtotal_mismatch
                              ? "font-semibold text-red-800"
                              : "text-slate-800"
                          }`}
                        >
                          {formatINR(t.inv_subtotal)}
                        </td>
                        <td className="px-3 py-2 text-right font-mono text-[11px] font-semibold text-red-700">
                          {t.subtotal_mismatch ? formatINRDiff(t.subtotal_diff) : "—"}
                        </td>
                      </tr>
                      <tr className={t.tax_total_mismatch ? "bg-red-50/70" : ""}>
                        <td colSpan={5} className="px-3 py-2 font-medium text-slate-700">
                          Tax Total (CGST + SGST + IGST)
                        </td>
                        <td className="px-3 py-2 text-right font-mono text-slate-800">
                          {formatINR(t.po_tax_total)}
                        </td>
                        <td
                          className={`px-3 py-2 text-right font-mono ${
                            t.tax_total_mismatch
                              ? "font-semibold text-red-800"
                              : "text-slate-800"
                          }`}
                        >
                          {formatINR(t.inv_tax_total)}
                        </td>
                        <td className="px-3 py-2 text-right font-mono text-[11px] font-semibold text-red-700">
                          {t.tax_total_mismatch ? formatINRDiff(t.tax_total_diff) : "—"}
                        </td>
                      </tr>
                      <tr className={t.grand_total_mismatch ? "bg-red-100/70" : "bg-emerald-50/60"}>
                        <td colSpan={5} className="px-3 py-2 font-bold text-slate-900">
                          Grand Total
                        </td>
                        <td className="px-3 py-2 text-right font-mono font-bold text-slate-900">
                          {formatINR(t.po_grand_total)}
                        </td>
                        <td
                          className={`px-3 py-2 text-right font-mono font-bold ${
                            t.grand_total_mismatch
                              ? "text-red-900"
                              : "text-emerald-900"
                          }`}
                        >
                          {formatINR(t.inv_grand_total)}
                        </td>
                        <td
                          className={`px-3 py-2 text-right font-mono text-[11px] font-bold ${
                            t.grand_total_mismatch
                              ? "text-red-800"
                              : "text-emerald-800"
                          }`}
                        >
                          {t.difference_direction === "missing"
                            ? "—"
                            : t.grand_total_mismatch
                              ? `${formatINRDiff(t.grand_total_diff)}${t.grand_total_pct ? ` (${t.grand_total_pct})` : ""}`
                              : "Match"}
                        </td>
                      </tr>
                    </tfoot>
                  );
                })()}
              </table>
            </div>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <FieldEditor
              title="Purchase Order Fields"
              badge={label || "EXTRACTED"}
              data={poData}
              printedData={printedPoData ?? poData}
              onChange={setPoData}
            />
            <FieldEditor
              title="Invoice Fields"
              badge={label || "EXTRACTED"}
              data={invData}
              printedData={printedInvData ?? invData}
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
              <span className="ml-auto">
                <LanguageToggle
                  value={explanationLang}
                  onChange={setExplanationLang}
                />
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
                      {f.page ? `Page ${f.page}` : "Page —"}
                    </span>
                  </div>

                  <div className="grid grid-cols-1 gap-1 sm:grid-cols-3 text-[11px]">
                    <div>
                      <span className="text-slate-500">Expected: </span>
                      <span className="font-mono font-medium text-slate-800">
                        {formatINR(f.expected_value)}
                      </span>
                    </div>
                    <div>
                      <span className="text-slate-500">Observed: </span>
                      <span className="font-mono font-medium text-slate-800">
                        {formatINR(f.observed_value)}
                      </span>
                    </div>
                    <div>
                      <span className="text-slate-500">Difference: </span>
                      <span className="font-mono font-semibold text-red-700">
                        {formatINRDiff(f.difference)}
                      </span>
                    </div>
                  </div>

                  {getInvoiceExplanation(f.code, explanationLang) && (
                    <p className="text-[11px] text-slate-700">
                      {getInvoiceExplanation(f.code, explanationLang)}
                    </p>
                  )}

                  {label === "Manual entry" ? (
                    <p className="rounded bg-slate-50 px-2 py-1 text-[11px] italic text-slate-600">
                      Manual entry — no document evidence attached.
                    </p>
                  ) : f.source_text ? (
                    <p className="rounded bg-slate-50 px-2 py-1 font-mono text-[11px] text-slate-600">
                      Source: {f.source_text}
                    </p>
                  ) : null}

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
