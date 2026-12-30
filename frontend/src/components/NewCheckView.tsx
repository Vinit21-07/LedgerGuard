"use client";

import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  Mail,
  RotateCcw,
  ShieldAlert,
  Upload,
} from "lucide-react";
import {
  AuditFinding,
  AuditRunResponse,
  DocumentSummary,
  draftVendorEmail,
  exportReportPdf,
  extractDocumentFields,
  ExtractedDocumentData,
  formatBytes,
  LineItem,
  runAuditCheck,
  Severity,
  triggerBlobDownload,
  uploadDocument,
} from "@/lib/api";
import LanguageToggle from "@/components/LanguageToggle";
import ManualInvoiceEntry from "@/components/ManualInvoiceEntry";
import { ExplanationLang, getInvoiceExplanation } from "@/lib/explanations";
import { formatINR, formatINRDiff } from "@/lib/format";
import {
  compressImageIfNeeded,
  IMAGE_COMPRESS_LIMIT_BYTES,
} from "@/lib/imageCompress";

interface NewCheckViewProps {
  documents: DocumentSummary[];
  onDocumentsChanged?: () => void;
}

type WizardStep = 1 | 2 | 3;

const ACCEPTED_EXT = [".pdf", ".png", ".jpg", ".jpeg", ".webp", ".docx"];
const DOCX_MIME =
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document";

function isDocxFile(file: File): boolean {
  return (
    file.name.toLowerCase().endsWith(".docx") ||
    (file.type || "").toLowerCase() === DOCX_MIME
  );
}

function isOldDocFile(file: File): boolean {
  const lower = file.name.toLowerCase();
  return (
    lower.endsWith(".doc") ||
    (file.type || "").toLowerCase() === "application/msword"
  );
}

const SEVERITY_ORDER: Record<Severity, number> = {
  critical: 0,
  high: 1,
  medium: 2,
  low: 3,
  info: 4,
};

const SEVERITY_BADGE: Record<Severity, string> = {
  critical: "border-red-300 bg-red-100 text-red-900",
  high: "border-orange-300 bg-orange-100 text-orange-900",
  medium: "border-amber-300 bg-amber-100 text-amber-900",
  low: "border-sky-300 bg-sky-100 text-sky-900",
  info: "border-slate-300 bg-slate-100 text-slate-700",
};

function isAllowedFile(file: File): boolean {
  const lower = file.name.toLowerCase();
  if (ACCEPTED_EXT.some((ext) => lower.endsWith(ext))) return true;
  return [
    "application/pdf",
    "image/png",
    "image/jpeg",
    "image/webp",
    DOCX_MIME,
  ].includes((file.type || "").toLowerCase());
}

function isImageFile(file: File): boolean {
  const mime = (file.type || "").toLowerCase();
  if (
    mime === "image/png" ||
    mime === "image/jpeg" ||
    mime === "image/jpg" ||
    mime === "image/webp"
  ) {
    return true;
  }
  const lower = file.name.toLowerCase();
  return (
    lower.endsWith(".png") ||
    lower.endsWith(".jpg") ||
    lower.endsWith(".jpeg") ||
    lower.endsWith(".webp")
  );
}

function computeVerdict(findings: AuditFinding[]): "HOLD" | "REVIEW" | "LOOKS OK" {
  const issues = findings.filter((f) => f.severity !== "info");
  if (issues.some((f) => f.severity === "critical" || f.severity === "high")) {
    return "HOLD";
  }
  if (issues.some((f) => f.severity === "medium" || f.severity === "low")) {
    return "REVIEW";
  }
  return "LOOKS OK";
}

function topReasons(findings: AuditFinding[], limit = 3): AuditFinding[] {
  return findings
    .filter((f) => f.severity !== "info")
    .slice()
    .sort((a, b) => SEVERITY_ORDER[a.severity] - SEVERITY_ORDER[b.severity])
    .slice(0, limit);
}

function friendlyUploadError(msg: string): string {
  const lower = msg.toLowerCase();
  if (
    lower.includes("busy") ||
    lower.includes("rate limit") ||
    lower.includes("429") ||
    lower.includes("timed out") ||
    lower.includes("timeout")
  ) {
    return `AI reading is busy right now. Wait a few seconds and click Retry. (${msg})`;
  }
  if (lower.includes("vision") || lower.includes("llm_api_key")) {
    return "Could not read text from this image automatically. Please upload a clearer photo or a text-based PDF.";
  }
  return msg;
}

function CompactFieldEditor({
  title,
  data,
  onChange,
}: {
  title: string;
  data: ExtractedDocumentData;
  onChange: (next: ExtractedDocumentData) => void;
}) {
  const setField = (key: keyof ExtractedDocumentData, value: string) => {
    onChange({ ...data, [key]: value === "" ? null : value });
  };

  const setItem = (idx: number, key: keyof LineItem, value: string) => {
    const nextItems = data.line_items.map((item, i) =>
      i === idx ? { ...item, [key]: value } : item
    );
    onChange({ ...data, line_items: nextItems });
  };

  return (
    <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5 space-y-3">
      <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        {(
          [
            ["doc_number", "Document #"],
            ["doc_date", "Date"],
            ["supplier_name", "Supplier"],
            ["supplier_gstin", "Supplier GSTIN"],
            ["subtotal", "Subtotal"],
            ["grand_total", "Grand Total"],
          ] as [keyof ExtractedDocumentData, string][]
        ).map(([key, label]) => (
          <label key={key} className="block text-xs">
            <span className="font-medium text-slate-600">{label}</span>
            <input
              type="text"
              value={(data[key] as string | null) ?? ""}
              onChange={(e) => setField(key, e.target.value)}
              className="mt-0.5 w-full rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-900 focus:border-indigo-600 focus:outline-none"
            />
          </label>
        ))}
      </div>

      {data.line_items.length > 0 && (
        <div className="overflow-x-auto rounded border border-slate-200 bg-white">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-100 text-slate-600">
              <tr>
                <th className="px-2 py-1">Item</th>
                <th className="px-2 py-1 w-16">Qty</th>
                <th className="px-2 py-1 w-24">Price</th>
                <th className="px-2 py-1 w-24">Total</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.line_items.map((item, idx) => (
                <tr key={idx}>
                  <td className="p-1">
                    <input
                      type="text"
                      value={item.description}
                      onChange={(e) => setItem(idx, "description", e.target.value)}
                      className="w-full min-w-[120px] rounded border border-slate-200 px-1.5 py-0.5 text-xs"
                    />
                  </td>
                  <td className="p-1">
                    <input
                      type="text"
                      value={String(item.quantity)}
                      onChange={(e) => setItem(idx, "quantity", e.target.value)}
                      className="w-full rounded border border-slate-200 px-1.5 py-0.5 text-xs font-mono"
                    />
                  </td>
                  <td className="p-1">
                    <input
                      type="text"
                      value={String(item.unit_price)}
                      onChange={(e) => setItem(idx, "unit_price", e.target.value)}
                      className="w-full rounded border border-slate-200 px-1.5 py-0.5 text-xs font-mono"
                    />
                  </td>
                  <td className="p-1">
                    <input
                      type="text"
                      value={String(item.line_total)}
                      onChange={(e) => setItem(idx, "line_total", e.target.value)}
                      className="w-full rounded border border-slate-200 px-1.5 py-0.5 text-xs font-mono"
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function StepUploadCard({
  label,
  hint,
  existingDocs,
  isBusy,
  error,
  onUploaded,
}: {
  label: string;
  hint: string;
  existingDocs: DocumentSummary[];
  isBusy: boolean;
  error: string | null;
  onUploaded: (docId: string, extracted: ExtractedDocumentData, filename: string) => void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [compressNote, setCompressNote] = useState<string | null>(null);
  const [localError, setLocalError] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [isWorking, setIsWorking] = useState(false);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const chooseFile = async (raw: File | null) => {
    setLocalError(null);
    setCompressNote(null);
    if (!raw) return;
    if (isOldDocFile(raw)) {
      setLocalError(
        "Old .doc files are not supported. Please save the file as .docx or PDF and upload again."
      );
      return;
    }
    if (!isAllowedFile(raw)) {
      setLocalError("Only PDF, JPG, PNG, WEBP, or DOCX files are supported.");
      return;
    }

    let next = raw;
    if (isImageFile(raw)) {
      try {
        const res = await compressImageIfNeeded(raw, IMAGE_COMPRESS_LIMIT_BYTES);
        next = res.file;
        if (res.compressed) {
          setCompressNote(
            `Compressed from ${formatBytes(res.originalSize)} to ${formatBytes(res.finalSize)}.`
          );
        }
      } catch (err) {
        setLocalError(err instanceof Error ? err.message : "Could not compress image.");
        return;
      }
    }

    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setFile(next);
    setPreviewUrl(isImageFile(next) ? URL.createObjectURL(next) : null);
  };

  const handleUpload = async () => {
    if (!file) {
      setLocalError("Please choose or drop a PDF or photo first.");
      return;
    }
    setLocalError(null);
    setIsWorking(true);
    try {
      const created = await uploadDocument(file);
      const extracted = await extractDocumentFields(created.id);
      onUploaded(created.id, extracted, created.original_filename);
    } catch (err) {
      setLocalError(
        friendlyUploadError(err instanceof Error ? err.message : "Upload failed.")
      );
    } finally {
      setIsWorking(false);
    }
  };

  const handlePickExisting = async (docId: string) => {
    if (!docId) return;
    setLocalError(null);
    setIsWorking(true);
    try {
      const extracted = await extractDocumentFields(docId);
      const meta = existingDocs.find((d) => d.id === docId);
      onUploaded(docId, extracted, meta?.original_filename ?? "Document");
    } catch (err) {
      setLocalError(
        err instanceof Error ? err.message : "Could not read this document."
      );
    } finally {
      setIsWorking(false);
    }
  };

  const working = isBusy || isWorking;
  const shownError = localError || error;

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 sm:p-6 shadow-sm space-y-4">
      <div>
        <h2 className="text-base font-semibold text-slate-900">{label}</h2>
        <p className="mt-0.5 text-xs text-slate-500">{hint}</p>
      </div>

      <div
        onDragEnter={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragOver={(e) => {
          e.preventDefault();
          if (!isDragging) setIsDragging(true);
        }}
        onDragLeave={(e) => {
          e.preventDefault();
          setIsDragging(false);
        }}
        onDrop={(e) => {
          e.preventDefault();
          e.stopPropagation();
          setIsDragging(false);
          void chooseFile(e.dataTransfer.files?.[0] ?? null);
        }}
        className={`rounded-lg border-2 border-dashed p-6 text-center transition-colors ${
          isDragging
            ? "border-indigo-500 bg-indigo-50/70"
            : "border-slate-300 bg-slate-50/60 hover:border-slate-400"
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".pdf,.png,.jpg,.jpeg,.webp,.docx,application/pdf,image/png,image/jpeg,image/webp,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
          onChange={(e) => void chooseFile(e.target.files?.[0] ?? null)}
          className="sr-only"
        />
        <Upload className="mx-auto h-6 w-6 text-indigo-600" />
        <p className="mt-2 text-sm font-medium text-slate-800">
          Drag and drop a PDF, JPG, PNG, WEBP, or DOCX here
        </p>
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          className="mt-1 text-xs font-semibold text-indigo-700 underline underline-offset-2 hover:text-indigo-900"
        >
          Browse from your device
        </button>
      </div>

      {file && (
        <div className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3">
          {previewUrl ? (
            <img
              src={previewUrl}
              alt={`Preview of ${file.name}`}
              className="h-20 w-20 rounded border border-slate-300 bg-white object-contain"
            />
          ) : (
            <div className="flex h-20 w-16 items-center justify-center rounded border border-slate-300 bg-white text-xs font-semibold text-slate-700">
              {isDocxFile(file) ? "DOCX" : "PDF"}
            </div>
          )}
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium text-slate-900">{file.name}</p>
            <p className="text-xs text-slate-500">{formatBytes(file.size)}</p>
            {compressNote && (
              <p className="text-xs font-medium text-emerald-700">{compressNote}</p>
            )}
          </div>
          <button
            type="button"
            disabled={working}
            onClick={() => void handleUpload()}
            className="rounded-md bg-indigo-700 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-800 disabled:opacity-50"
          >
            {working ? "Reading…" : "Upload Document"}
          </button>
        </div>
      )}

      {shownError && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800"
        >
          <span>{shownError}</span>
          {file && (
            <button
              type="button"
              disabled={working}
              onClick={() => void handleUpload()}
              className="rounded border border-red-300 bg-white px-2.5 py-1 text-xs font-semibold text-red-800 hover:bg-red-100 disabled:opacity-50"
            >
              Retry
            </button>
          )}
        </div>
      )}

      {existingDocs.length > 0 && (
        <div className="border-t border-slate-200 pt-3">
          <label className="block text-xs text-slate-600">
            <span className="font-medium">Or pick an existing document:</span>
            <select
              defaultValue=""
              disabled={working}
              onChange={(e) => void handlePickExisting(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800"
            >
              <option value="">Select a saved document…</option>
              {existingDocs.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.original_filename}
                </option>
              ))}
            </select>
          </label>
        </div>
      )}
    </div>
  );
}

export default function NewCheckView({
  documents,
  onDocumentsChanged,
}: NewCheckViewProps) {
  const [step, setStep] = useState<WizardStep>(1);
  const [poDocId, setPoDocId] = useState<string | null>(null);
  const [invDocId, setInvDocId] = useState<string | null>(null);
  const [poName, setPoName] = useState<string>("");
  const [invName, setInvName] = useState<string>("");
  const [poData, setPoData] = useState<ExtractedDocumentData | null>(null);
  const [invData, setInvData] = useState<ExtractedDocumentData | null>(null);
  const [fieldsConfirmed, setFieldsConfirmed] = useState(false);
  const [audit, setAudit] = useState<AuditRunResponse | null>(null);
  const [isRunning, setIsRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [emailSubject, setEmailSubject] = useState<string | null>(null);
  const [emailBody, setEmailBody] = useState("");
  const [emailNotice, setEmailNotice] = useState("");
  const [copiedEmail, setCopiedEmail] = useState(false);
  const [isExporting, setIsExporting] = useState(false);
  const [explanationLang, setExplanationLang] = useState<ExplanationLang>("en");
  const [isManualInvoice, setIsManualInvoice] = useState(false);
  const [showManualForm, setShowManualForm] = useState(false);

  const poDocs = documents.filter((d) => {
    const lower = d.original_filename.toLowerCase();
    return lower.includes("po_") || lower.includes("purchase");
  });
  const invDocs = documents.filter((d) => {
    const lower = d.original_filename.toLowerCase();
    return lower.includes("inv_") || lower.includes("invoice");
  });

  const handleRunCheck = async () => {
    if (!poData || !invData || !fieldsConfirmed) return;
    setError(null);
    setIsRunning(true);
    try {
      const res = await runAuditCheck({
        po_document_id: poDocId,
        invoice_document_id: invDocId,
        po_data: poData,
        invoice_data: invData,
      });
      setAudit(res);
      setStep(3);
      onDocumentsChanged?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not complete check.");
    } finally {
      setIsRunning(false);
    }
  };

  const handleDraftEmail = async () => {
    if (!audit || !invData || !poData) return;
    setError(null);
    setCopiedEmail(false);
    try {
      const draft = await draftVendorEmail({
        supplier_name: invData.supplier_name,
        invoice_number: invData.doc_number,
        po_number: poData.doc_number,
        findings: audit.findings
          .filter((f) => f.severity !== "info")
          .map((f) => ({
            title: f.title,
            expected_value: f.expected_value,
            observed_value: f.observed_value,
            difference: f.difference,
            page: f.page,
          })),
      });
      setEmailSubject(draft.subject);
      setEmailBody(draft.body);
      setEmailNotice(draft.notice);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not draft email.");
    }
  };

  const handleDownloadReport = async () => {
    if (!audit) return;
    setError(null);
    setIsExporting(true);
    try {
      const blob = await exportReportPdf({
        report_title: isManualInvoice
          ? "PayParakh — Payment Check Recommendation Report (Manual entry)"
          : "PayParakh — Payment Check Recommendation Report",
        document_names: [
          poName || "Purchase Order",
          isManualInvoice ? "Manual entry (no document file)" : invName || "Invoice",
        ],
        findings: audit.findings.map((f) => ({
          title: f.title,
          category: isManualInvoice ? "Manual entry" : "Invoice Check",
          severity: f.severity,
          expected_value: f.expected_value,
          observed_value: f.observed_value,
          difference: f.difference,
          page: isManualInvoice ? null : f.page,
          source_text: isManualInvoice ? null : f.source_text,
          decision: "open",
        })),
        is_demo_data:
          poName.toUpperCase().includes("SYNTHETIC") ||
          invName.toUpperCase().includes("SYNTHETIC"),
      });
      triggerBlobDownload(blob, "payparakh-check-report.pdf");
      onDocumentsChanged?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not download report.");
    } finally {
      setIsExporting(false);
    }
  };

  const resetAll = () => {
    setStep(1);
    setPoDocId(null);
    setInvDocId(null);
    setPoName("");
    setInvName("");
    setPoData(null);
    setInvData(null);
    setFieldsConfirmed(false);
    setAudit(null);
    setError(null);
    setEmailSubject(null);
    setIsManualInvoice(false);
    setShowManualForm(false);
  };

  const steps: { id: WizardStep; title: string }[] = [
    { id: 1, title: "Upload PO" },
    { id: 2, title: "Upload Invoice" },
    { id: 3, title: "See Result" },
  ];

  const verdict = audit ? computeVerdict(audit.findings) : null;
  const reasons = audit ? topReasons(audit.findings, 3) : [];
  const totals = audit?.comparison?.totals;

  return (
    <div className="space-y-5">
      {/* Header + stepper */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">New Check</h1>
          <p className="text-sm text-slate-500">
            Upload your PO and invoice, confirm the extracted details, and get a recommendation.
          </p>
        </div>
        {(poData || invData || audit) && (
          <button
            type="button"
            onClick={resetAll}
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Start over
          </button>
        )}
      </div>

      <ol className="grid grid-cols-1 gap-2 sm:grid-cols-3">
        {steps.map((s) => {
          const isCurrent = step === s.id;
          const isDone = step > s.id;
          return (
            <li
              key={s.id}
              className={`flex items-center gap-2.5 rounded-lg border px-3.5 py-2.5 text-xs font-semibold ${
                isCurrent
                  ? "border-indigo-500 bg-indigo-50 text-indigo-900"
                  : isDone
                    ? "border-emerald-300 bg-emerald-50 text-emerald-900"
                    : "border-slate-200 bg-white text-slate-500"
              }`}
            >
              <span
                className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[11px] font-bold ${
                  isCurrent
                    ? "bg-indigo-700 text-white"
                    : isDone
                      ? "bg-emerald-600 text-white"
                      : "bg-slate-200 text-slate-600"
                }`}
              >
                {s.id}
              </span>
              <span>{s.title}</span>
            </li>
          );
        })}
      </ol>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800"
        >
          {error}
        </div>
      )}

      {/* Step 1: Upload PO */}
      {step === 1 && (
        <StepUploadCard
          label="Step 1 — Upload Purchase Order (PO)"
          hint="Upload a PDF or photo of the PO. Large photos are compressed automatically to fit 4 MB."
          existingDocs={poDocs}
          isBusy={isRunning}
          error={null}
          onUploaded={(id, extracted, name) => {
            setPoDocId(id);
            setPoData({ ...extracted, doc_type: "po" });
            setPoName(name);
            setFieldsConfirmed(false);
            setAudit(null);
            setStep(2);
            onDocumentsChanged?.();
          }}
        />
      )}

      {/* Step 2: Upload Invoice + Confirm Extracted Fields */}
      {step === 2 && !invData && (
        <div className="space-y-3">
          {poName && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-xs text-emerald-900">
              <span>
                <strong>PO ready:</strong> {poName}
              </span>
              <button
                type="button"
                onClick={() => setStep(1)}
                className="font-semibold underline underline-offset-2"
              >
                Change PO
              </button>
            </div>
          )}
          <StepUploadCard
            label="Step 2 — Upload Invoice"
            hint="Upload a PDF, JPG, PNG, WEBP, or DOCX of the supplier invoice to compare against the PO."
            existingDocs={invDocs}
            isBusy={isRunning}
            error={null}
            onUploaded={(id, extracted, name) => {
              setInvDocId(id);
              setInvData({ ...extracted, doc_type: "invoice" });
              setInvName(name);
              setIsManualInvoice(false);
              setShowManualForm(false);
              setFieldsConfirmed(false);
              setAudit(null);
              onDocumentsChanged?.();
            }}
          />

          <div className="flex items-center justify-between rounded-lg border border-dashed border-slate-300 bg-white px-4 py-3 text-xs">
            <span className="text-slate-600">No invoice file handy?</span>
            <button
              type="button"
              onClick={() => setShowManualForm((v) => !v)}
              className="rounded-md border border-slate-300 bg-slate-50 px-3 py-1.5 font-semibold text-slate-800 hover:bg-slate-100"
            >
              {showManualForm ? "Hide manual form" : "Enter invoice manually"}
            </button>
          </div>

          {showManualForm && (
            <ManualInvoiceEntry
              poDocs={poDocs}
              initialPoDocId={poDocId}
              initialPoData={poData}
              onCancel={() => setShowManualForm(false)}
              onCompleted={({ poData: nextPo, invoiceData: nextInv, audit: nextAudit }) => {
                setPoData(nextPo);
                setInvData(nextInv);
                setInvDocId(null);
                setInvName("Manual entry");
                setIsManualInvoice(true);
                setShowManualForm(false);
                setFieldsConfirmed(true);
                setAudit(nextAudit);
                setStep(3);
              }}
            />
          )}
        </div>
      )}

      {/* Confirm extracted fields before checks run */}
      {step === 2 && poData && invData && (
        <div className="rounded-xl border border-slate-200 bg-white p-4 sm:p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                Confirm Extracted Fields
              </h2>
              <p className="text-xs text-slate-500">
                Please double-check the PO and invoice values below before running the checks. You can edit any field.
              </p>
            </div>
            <button
              type="button"
              onClick={() => setInvData(null)}
              className="text-xs font-medium text-indigo-700 hover:underline"
            >
              Change invoice
            </button>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <CompactFieldEditor
              title={`Purchase Order (${poName || "PO"})`}
              data={poData}
              onChange={(next) => {
                setPoData(next);
                setFieldsConfirmed(false);
              }}
            />
            <CompactFieldEditor
              title={`Invoice (${invName || "Invoice"})`}
              data={invData}
              onChange={(next) => {
                setInvData(next);
                setFieldsConfirmed(false);
              }}
            />
          </div>

          <label className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs font-medium text-amber-950">
            <input
              type="checkbox"
              checked={fieldsConfirmed}
              onChange={(e) => setFieldsConfirmed(e.target.checked)}
              className="mt-0.5 h-4 w-4 shrink-0 accent-indigo-700"
            />
            <span>
              I have reviewed and confirmed the extracted PO and invoice fields above are accurate before running checks.
            </span>
          </label>

          <div className="flex flex-wrap items-center justify-end gap-2">
            <button
              type="button"
              disabled={!fieldsConfirmed || isRunning}
              onClick={() => void handleRunCheck()}
              className="rounded-md bg-indigo-700 px-5 py-2 text-sm font-semibold text-white hover:bg-indigo-800 disabled:opacity-50"
            >
              {isRunning ? "Checking…" : "Run Check & See Result"}
            </button>
          </div>
        </div>
      )}

      {/* Step 3: See Result */}
      {step === 3 && audit && verdict && (
        <div className="space-y-4">
          {/* Verdict Banner */}
          <div
            className={`rounded-xl border-2 p-5 ${
              verdict === "HOLD"
                ? "border-red-400 bg-red-50 text-red-950"
                : verdict === "REVIEW"
                  ? "border-amber-400 bg-amber-50 text-amber-950"
                  : "border-emerald-400 bg-emerald-50 text-emerald-950"
            }`}
          >
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="flex items-start gap-3">
                {verdict === "HOLD" ? (
                  <ShieldAlert className="mt-0.5 h-8 w-8 shrink-0 text-red-700" />
                ) : verdict === "REVIEW" ? (
                  <AlertTriangle className="mt-0.5 h-8 w-8 shrink-0 text-amber-700" />
                ) : (
                  <CheckCircle2 className="mt-0.5 h-8 w-8 shrink-0 text-emerald-700" />
                )}
                <div>
                  <div className="flex flex-wrap items-center gap-2 text-[11px] font-semibold uppercase tracking-wider opacity-80">
                    <span>Recommendation</span>
                    {isManualInvoice && (
                      <span className="rounded border border-slate-400 bg-white/80 px-1.5 py-0.5 text-[10px] text-slate-800">
                        Manual entry
                      </span>
                    )}
                  </div>
                  <div className="text-2xl font-extrabold tracking-tight">
                    {verdict}
                  </div>
                  <p className="mt-1 text-xs font-medium opacity-90">
                    Recommendation only — PayParakh never blocks or makes payments.
                  </p>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => void handleDraftEmail()}
                  className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-50"
                >
                  <Mail className="h-3.5 w-3.5" />
                  Draft vendor email
                </button>
                <button
                  type="button"
                  disabled={isExporting}
                  onClick={() => void handleDownloadReport()}
                  className="inline-flex items-center gap-1.5 rounded-md bg-indigo-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-800 disabled:opacity-50"
                >
                  <Download className="h-3.5 w-3.5" />
                  {isExporting ? "Preparing…" : "Download report"}
                </button>
              </div>
            </div>
          </div>

          {/* Totals cards (strictly from backend Decimal comparison) */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                PO Total
              </div>
              <div className="mt-1 font-mono text-xl font-bold text-slate-900">
                {formatINR(totals?.po_grand_total ?? poData?.grand_total)}
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                Invoice Total
              </div>
              <div className="mt-1 font-mono text-xl font-bold text-slate-900">
                {formatINR(totals?.inv_grand_total ?? invData?.grand_total)}
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                Difference
              </div>
              <div
                className={`mt-1 font-mono text-xl font-bold ${
                  totals?.difference_direction === "higher"
                    ? "text-red-700"
                    : totals?.difference_direction === "lower"
                      ? "text-amber-700"
                      : "text-emerald-700"
                }`}
              >
                {totals?.difference_direction === "missing"
                  ? "—"
                  : `${formatINRDiff(totals?.grand_total_diff ?? "0.00")}${
                      totals?.grand_total_pct ? ` (${totals.grand_total_pct})` : ""
                    }`}
              </div>
            </div>
          </div>

          {/* Top 3 Reasons */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 sm:p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-slate-900">
                {reasons.length > 0 ? "Top reasons" : "No issues found"}
              </h2>
              <div className="flex items-center gap-3">
                <LanguageToggle
                  value={explanationLang}
                  onChange={setExplanationLang}
                />
                <button
                  type="button"
                  onClick={() => setStep(2)}
                  className="text-xs font-medium text-indigo-700 hover:underline"
                >
                  Back to edit fields
                </button>
              </div>
            </div>

            {reasons.length === 0 ? (
              <p className="text-xs text-emerald-800">
                All checks passed with no discrepancies between the PO and invoice.
              </p>
            ) : (
              <div className="space-y-2.5">
                {reasons.map((f, idx) => (
                  <div
                    key={`${f.code}-${idx}`}
                    className="rounded-lg border border-slate-200 bg-slate-50/60 p-3 text-xs space-y-1.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span
                          className={`rounded border px-2 py-0.5 text-[10px] font-bold uppercase ${SEVERITY_BADGE[f.severity]}`}
                        >
                          {f.severity}
                        </span>
                        <span className="font-semibold text-slate-900">{f.title}</span>
                      </div>
                      <span className="text-[11px] text-slate-500">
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

                    {isManualInvoice ? (
                      <p className="rounded bg-white px-2.5 py-1.5 text-[11px] italic text-slate-600 border border-slate-200">
                        Manual entry — no document evidence attached.
                      </p>
                    ) : f.source_text ? (
                      <p className="rounded bg-white px-2.5 py-1.5 font-mono text-[11px] text-slate-600 border border-slate-200">
                        Source: {f.source_text}
                      </p>
                    ) : null}
                  </div>
                ))}
              </div>
            )}
          </div>

          {emailSubject !== null && (
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">
                    Draft vendor email
                  </h3>
                  <p className="text-[11px] text-slate-500">
                    {emailNotice || "Draft only — never sent automatically."}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      void navigator.clipboard
                        .writeText(`Subject: ${emailSubject}\n\n${emailBody}`)
                        .then(() => {
                          setCopiedEmail(true);
                          setTimeout(() => setCopiedEmail(false), 2000);
                        })
                        .catch(() =>
                          setError("Could not copy automatically. Select and copy manually.")
                        );
                    }}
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
              <input
                type="text"
                value={emailSubject}
                onChange={(e) => setEmailSubject(e.target.value)}
                className="w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900"
              />
              <textarea
                rows={8}
                value={emailBody}
                onChange={(e) => setEmailBody(e.target.value)}
                className="w-full rounded border border-slate-300 bg-white p-2.5 font-mono text-xs leading-relaxed text-slate-900"
              />
            </div>
          )}
        </div>
      )}
    </div>
  );
}
