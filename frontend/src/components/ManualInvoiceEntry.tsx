"use client";

import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import {
  AuditRunResponse,
  DocumentSummary,
  extractDocumentFields,
  ExtractedDocumentData,
  runAuditCheck,
} from "@/lib/api";
import { computeDocumentPreview } from "@/lib/decimalPreview";
import { formatINR } from "@/lib/format";

interface ManualInvoiceEntryProps {
  poDocs: DocumentSummary[];
  initialPoDocId?: string | null;
  initialPoData?: ExtractedDocumentData | null;
  onCompleted: (payload: {
    poDocId: string | null;
    poData: ExtractedDocumentData;
    invoiceData: ExtractedDocumentData;
    audit: AuditRunResponse;
  }) => void;
  onCancel?: () => void;
}

interface ManualLine {
  description: string;
  quantity: string;
  unit_price: string;
  gst_rate: string;
}

export default function ManualInvoiceEntry({
  poDocs,
  initialPoDocId = null,
  initialPoData = null,
  onCompleted,
  onCancel,
}: ManualInvoiceEntryProps) {
  const [selectedPoId, setSelectedPoId] = useState<string>(
    initialPoDocId ?? poDocs[0]?.id ?? ""
  );
  const [supplierName, setSupplierName] = useState("");
  const [supplierGstin, setSupplierGstin] = useState("");
  const [invoiceNumber, setInvoiceNumber] = useState("");
  const [invoiceDate, setInvoiceDate] = useState("");
  const [placeOfSupply, setPlaceOfSupply] = useState("27 - Maharashtra");
  const [gstRate, setGstRate] = useState("18");
  const [useLineGstRates, setUseLineGstRates] = useState(false);
  const [lines, setLines] = useState<ManualLine[]>([
    { description: "", quantity: "1", unit_price: "0.00", gst_rate: "" },
  ]);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Build draft ExtractedDocumentData purely for live preview using exact BigInt ROUND_HALF_UP
  const draftDoc: ExtractedDocumentData = {
    doc_type: "invoice",
    supplier_name: supplierName.trim() || null,
    supplier_gstin: supplierGstin.trim() || null,
    buyer_name: null,
    buyer_gstin: null,
    doc_number: invoiceNumber.trim() || null,
    doc_date: invoiceDate.trim() || null,
    place_of_supply: placeOfSupply.trim() || null,
    gst_rate: gstRate.trim() || null,
    line_items: lines.map((l) => ({
      description: l.description,
      quantity: l.quantity,
      unit_price: l.unit_price,
      line_total: "0.00",
      gst_rate: useLineGstRates && l.gst_rate.trim() ? l.gst_rate.trim() : null,
      page: null,
      source_text: null,
    })),
    subtotal: null,
    cgst: null,
    sgst: null,
    igst: null,
    grand_total: null,
    provenance: {},
    extraction_status: "Manual entry",
  };

  const preview = computeDocumentPreview(draftDoc);

  const updateLine = (idx: number, key: keyof ManualLine, val: string) => {
    setLines((prev) =>
      prev.map((row, i) => (i === idx ? { ...row, [key]: val } : row))
    );
  };

  const addLine = () => {
    setLines((prev) => [
      ...prev,
      { description: "", quantity: "1", unit_price: "0.00", gst_rate: "" },
    ]);
  };

  const removeLine = (idx: number) => {
    setLines((prev) => prev.filter((_, i) => i !== idx));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (preview.hasErrors) {
      setError("Please fix the invalid negative or non-numeric fields first.");
      return;
    }
    if (lines.length === 0) {
      setError("Add at least one line item.");
      return;
    }
    if (lines.some((l) => !l.description.trim())) {
      setError("Every line item needs a description.");
      return;
    }

    const activePoDataAvailable = Boolean(initialPoData && !selectedPoId);
    if (!selectedPoId && !activePoDataAvailable) {
      setError("Please select a Purchase Order (PO) to check this invoice against.");
      return;
    }

    setIsSubmitting(true);
    try {
      const poData =
        initialPoData && selectedPoId === (initialPoDocId ?? "")
          ? initialPoData
          : await extractDocumentFields(selectedPoId);

      // Attach exact code-calculated totals with NO document evidence (page=None, source_text=None)
      const invoicePayload: ExtractedDocumentData = {
        ...draftDoc,
        line_items: lines.map((l, idx) => ({
          description: l.description.trim(),
          quantity: l.quantity.trim(),
          unit_price: l.unit_price.trim(),
          line_total: preview.lines[idx]?.calculatedLineTotal ?? "0.00",
          gst_rate: useLineGstRates && l.gst_rate.trim() ? l.gst_rate.trim() : null,
          page: null,
          source_text: null,
        })),
        subtotal: preview.totals.subtotal.calculated,
        cgst: preview.isIntraState ? preview.totals.cgst.calculated : "0.00",
        sgst: preview.isIntraState ? preview.totals.sgst.calculated : "0.00",
        igst: preview.isIntraState ? "0.00" : preview.totals.igst.calculated,
        grand_total: preview.totals.grandTotal.calculated,
        provenance: {},
        extraction_status: "Manual entry",
      };

      const audit = await runAuditCheck({
        po_document_id: selectedPoId || null,
        invoice_document_id: null,
        po_data: poData,
        invoice_data: invoicePayload,
      });

      onCompleted({
        poDocId: selectedPoId || null,
        poData,
        invoiceData: invoicePayload,
        audit,
      });
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Could not run checks for this manual invoice."
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <form
      onSubmit={(e) => void handleSubmit(e)}
      className="rounded-xl border border-slate-200 bg-white p-4 sm:p-5 shadow-sm space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <div className="flex items-center gap-2">
            <h3 className="text-sm font-semibold text-slate-900">
              Enter invoice manually
            </h3>
            <span className="rounded border border-slate-300 bg-slate-100 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-slate-700">
              Manual entry
            </span>
          </div>
          <p className="mt-0.5 text-xs text-slate-500">
            Totals calculate automatically. Results are labelled &ldquo;Manual entry&rdquo; with no document evidence.
          </p>
        </div>
        {onCancel && (
          <button
            type="button"
            onClick={onCancel}
            className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Cancel
          </button>
        )}
      </div>

      {/* PO selector */}
      {poDocs.length > 0 && (
        <label className="block text-xs">
          <span className="font-medium text-slate-700">Compare against PO</span>
          <select
            value={selectedPoId}
            onChange={(e) => setSelectedPoId(e.target.value)}
            className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900"
          >
            {poDocs.map((d) => (
              <option key={d.id} value={d.id}>
                {d.original_filename}
              </option>
            ))}
          </select>
        </label>
      )}

      {/* Header fields */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <label className="block text-xs">
          <span className="font-medium text-slate-700">Supplier name</span>
          <input
            type="text"
            value={supplierName}
            onChange={(e) => setSupplierName(e.target.value)}
            placeholder="e.g. Apex Peripherals Pvt Ltd"
            className="mt-1 w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900"
          />
        </label>
        <label className="block text-xs">
          <span className="font-medium text-slate-700">Supplier GSTIN</span>
          <input
            type="text"
            value={supplierGstin}
            onChange={(e) => setSupplierGstin(e.target.value.toUpperCase())}
            placeholder="e.g. 27AABCA1234F1Z5"
            className="mt-1 w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-mono text-slate-900"
          />
        </label>
        <label className="block text-xs">
          <span className="font-medium text-slate-700">Invoice number</span>
          <input
            type="text"
            value={invoiceNumber}
            onChange={(e) => setInvoiceNumber(e.target.value)}
            placeholder="e.g. INV-2026-101"
            className="mt-1 w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-mono text-slate-900"
          />
        </label>
        <label className="block text-xs">
          <span className="font-medium text-slate-700">Invoice date</span>
          <input
            type="date"
            value={invoiceDate}
            onChange={(e) => setInvoiceDate(e.target.value)}
            className="mt-1 w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900"
          />
        </label>
        <label className="block text-xs">
          <span className="font-medium text-slate-700">Place of supply</span>
          <input
            type="text"
            value={placeOfSupply}
            onChange={(e) => setPlaceOfSupply(e.target.value)}
            placeholder="e.g. 27 - Maharashtra"
            className="mt-1 w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900"
          />
        </label>
        <label className="block text-xs">
          <span className="font-medium text-slate-700">GST rate (%)</span>
          <input
            type="text"
            inputMode="decimal"
            value={gstRate}
            onChange={(e) => setGstRate(e.target.value)}
            className={`mt-1 w-full rounded border px-2.5 py-1.5 text-xs font-mono text-slate-900 ${
              preview.gstRateError
                ? "border-red-500 bg-red-50"
                : "border-slate-300 bg-white"
            }`}
          />
          {preview.gstRateError && (
            <span className="mt-0.5 block text-[10px] text-red-700">
              {preview.gstRateError}
            </span>
          )}
        </label>
      </div>

      {/* Line items */}
      <div className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs font-semibold text-slate-700">Line items</span>
          <div className="flex items-center gap-3">
            <label className="inline-flex items-center gap-1.5 text-[11px] font-medium text-slate-600">
              <input
                type="checkbox"
                checked={useLineGstRates}
                onChange={(e) => setUseLineGstRates(e.target.checked)}
                className="h-3.5 w-3.5 accent-indigo-700"
              />
              <span>Different GST rates</span>
            </label>
            <button
              type="button"
              onClick={addLine}
              className="inline-flex items-center gap-1 rounded border border-indigo-300 bg-white px-2.5 py-1 text-[11px] font-semibold text-indigo-700 hover:bg-indigo-50"
            >
              <Plus className="h-3 w-3" />
              Add item
            </button>
          </div>
        </div>

        <div className="overflow-x-auto rounded-lg border border-slate-200">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-[11px] font-semibold text-slate-600">
              <tr>
                <th className="px-2.5 py-2 min-w-[160px]">Description</th>
                <th className="px-2.5 py-2 w-24">Quantity</th>
                <th className="px-2.5 py-2 w-28">Unit price</th>
                {useLineGstRates && (
                  <th className="px-2.5 py-2 w-20">GST %</th>
                )}
                <th className="px-2.5 py-2 text-right w-28">Line total</th>
                <th className="px-2.5 py-2 w-10" aria-label="Remove" />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {lines.map((line, idx) => {
                const prev = preview.lines[idx];
                return (
                  <tr key={idx}>
                    <td className="p-1.5 align-top">
                      <input
                        type="text"
                        value={line.description}
                        onChange={(e) => updateLine(idx, "description", e.target.value)}
                        placeholder="Item name"
                        className="w-full rounded border border-slate-200 px-2 py-1 text-xs"
                      />
                    </td>
                    <td className="p-1.5 align-top">
                      <input
                        type="text"
                        inputMode="decimal"
                        value={line.quantity}
                        onChange={(e) => updateLine(idx, "quantity", e.target.value)}
                        className={`w-full rounded border px-2 py-1 text-xs font-mono ${
                          prev?.qtyError
                            ? "border-red-500 bg-red-50"
                            : "border-slate-200 bg-white"
                        }`}
                      />
                      {prev?.qtyError && (
                        <span className="mt-0.5 block text-[10px] text-red-700">
                          {prev.qtyError}
                        </span>
                      )}
                    </td>
                    <td className="p-1.5 align-top">
                      <input
                        type="text"
                        inputMode="decimal"
                        value={line.unit_price}
                        onChange={(e) => updateLine(idx, "unit_price", e.target.value)}
                        className={`w-full rounded border px-2 py-1 text-xs font-mono ${
                          prev?.priceError
                            ? "border-red-500 bg-red-50"
                            : "border-slate-200 bg-white"
                        }`}
                      />
                      {prev?.priceError && (
                        <span className="mt-0.5 block text-[10px] text-red-700">
                          {prev.priceError}
                        </span>
                      )}
                    </td>
                    {useLineGstRates && (
                      <td className="p-1.5 align-top">
                        <input
                          type="text"
                          inputMode="decimal"
                          value={line.gst_rate}
                          onChange={(e) => updateLine(idx, "gst_rate", e.target.value)}
                          placeholder={gstRate || "0"}
                          className="w-full rounded border border-slate-200 bg-white px-2 py-1 text-xs font-mono"
                        />
                      </td>
                    )}
                    <td className="px-2.5 py-2 text-right align-top font-mono font-medium text-slate-900">
                      {prev?.calculatedLineTotal
                        ? formatINR(prev.calculatedLineTotal)
                        : "—"}
                    </td>
                    <td className="p-1.5 text-center align-top">
                      <button
                        type="button"
                        onClick={() => removeLine(idx)}
                        disabled={lines.length === 1}
                        aria-label={`Remove line ${idx + 1}`}
                        className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-700 disabled:opacity-30"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Automatic totals preview */}
      <div className="grid grid-cols-2 gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs sm:grid-cols-4">
        <div>
          <div className="text-[11px] text-slate-500">Subtotal</div>
          <div className="font-mono font-semibold text-slate-900">
            {formatINR(preview.totals.subtotal.calculated)}
          </div>
        </div>
        {preview.isIntraState ? (
          <>
            <div>
              <div className="text-[11px] text-slate-500">CGST</div>
              <div className="font-mono font-semibold text-slate-900">
                {formatINR(preview.totals.cgst.calculated)}
              </div>
            </div>
            <div>
              <div className="text-[11px] text-slate-500">SGST</div>
              <div className="font-mono font-semibold text-slate-900">
                {formatINR(preview.totals.sgst.calculated)}
              </div>
            </div>
          </>
        ) : (
          <div>
            <div className="text-[11px] text-slate-500">IGST</div>
            <div className="font-mono font-semibold text-slate-900">
              {formatINR(preview.totals.igst.calculated)}
            </div>
          </div>
        )}
        <div>
          <div className="text-[11px] text-slate-500">Grand Total</div>
          <div className="font-mono font-bold text-indigo-900">
            {formatINR(preview.totals.grandTotal.calculated)}
          </div>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800"
        >
          {error}
        </div>
      )}

      <div className="flex flex-wrap items-center justify-end gap-2">
        <button
          type="submit"
          disabled={isSubmitting || preview.hasErrors}
          className="rounded-md bg-indigo-700 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-800 disabled:opacity-50"
        >
          {isSubmitting ? "Running checks…" : "Run checks against PO"}
        </button>
      </div>
    </form>
  );
}
