"use client";

import { useRef, useState } from "react";
import { DocumentDetail, DocumentSummary, formatBytes } from "@/lib/api";
import { formatDate, inferDocumentType } from "@/components/OverviewView";

interface DocumentsViewProps {
  documents: DocumentSummary[];
  selectedDoc: DocumentDetail | null;
  isLoadingDocs: boolean;
  isLoadingDetail: boolean;
  docsError: string | null;
  isUploading: boolean;
  uploadError: string | null;
  uploadSuccess: string | null;
  maxUploadMb: number;
  maxPages: number;
  onUploadFile: (file: File) => Promise<void>;
  onOpenDocument: (id: string) => void;
  onCloseDetail: () => void;
  onRequestDelete: (doc: DocumentSummary) => void;
  onRetryLoad: () => void;
}

export default function DocumentsView({
  documents,
  selectedDoc,
  isLoadingDocs,
  isLoadingDetail,
  docsError,
  isUploading,
  uploadError,
  uploadSuccess,
  maxUploadMb,
  maxPages,
  onUploadFile,
  onOpenDocument,
  onCloseDetail,
  onRequestDelete,
  onRetryLoad,
}: DocumentsViewProps) {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [localError, setLocalError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLocalError(null);
    if (!selectedFile) {
      setLocalError("Please choose a PDF file to upload.");
      return;
    }
    await onUploadFile(selectedFile);
    setSelectedFile(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Documents</h1>
          <p className="text-sm text-slate-500">
            Upload PDF, PNG, or JPG files (max {maxUploadMb} MB, {maxPages} pages). Images and scanned PDFs use external vision extraction when <code className="font-mono text-xs">LLM_API_KEY</code> is set.
          </p>
        </div>
        <button
          type="button"
          onClick={onRetryLoad}
          disabled={isLoadingDocs}
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
        >
          {isLoadingDocs ? "Loading…" : "Refresh"}
        </button>
      </div>

      {/* Upload bar */}
      <form
        onSubmit={(e) => void handleSubmit(e)}
        className="rounded-lg border border-slate-200 bg-white p-4 space-y-3"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-3">
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
              aria-label="Choose PDF, PNG, or JPG file"
              onChange={(e) => {
                setLocalError(null);
                setSelectedFile(e.target.files?.[0] ?? null);
              }}
              className="text-sm text-slate-600 file:mr-3 file:rounded-md file:border file:border-slate-300 file:bg-slate-50 file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-slate-800 hover:file:bg-slate-100"
            />
            {selectedFile && (
              <span className="text-xs text-slate-500">
                {selectedFile.name} ({formatBytes(selectedFile.size)})
              </span>
            )}
          </div>
          <button
            type="submit"
            disabled={isUploading}
            className="rounded-md bg-indigo-700 px-4 py-1.5 text-sm font-medium text-white hover:bg-indigo-800 disabled:opacity-50"
          >
            {isUploading ? "Validating & Extracting…" : "Upload PDF"}
          </button>
        </div>

        {(localError || uploadError) && (
          <div
            role="alert"
            className="rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800"
          >
            <strong>Upload rejected: </strong>
            {localError || uploadError}
          </div>
        )}

        {uploadSuccess && (
          <div
            role="status"
            className="rounded border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800"
          >
            {uploadSuccess}
          </div>
        )}
      </form>

      {docsError && (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
        >
          <strong>Failed to load documents: </strong>
          {docsError}
        </div>
      )}

      {/* Documents Table */}
      <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
        {isLoadingDocs ? (
          <div className="p-8 text-center text-sm text-slate-500">
            Loading documents from database…
          </div>
        ) : documents.length === 0 ? (
          <div className="p-10 text-center">
            <p className="text-sm font-medium text-slate-800">
              No documents uploaded yet
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Upload a PDF above to extract its text and store it in the demo workspace.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-4 py-3">File Name</th>
                  <th className="px-4 py-3">Type</th>
                  <th className="px-4 py-3">Pages</th>
                  <th className="px-4 py-3">Size</th>
                  <th className="px-4 py-3">Upload Date</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {documents.map((doc) => {
                  const isActive = selectedDoc?.id === doc.id;
                  return (
                    <tr
                      key={doc.id}
                      className={isActive ? "bg-indigo-50/50" : "hover:bg-slate-50"}
                    >
                      <td className="px-4 py-3">
                        <div className="font-medium text-slate-900">
                          {doc.original_filename}
                        </div>
                        <div className="font-mono text-[11px] text-slate-400">
                          {doc.stored_filename}
                        </div>
                      </td>
                      <td className="px-4 py-3 text-slate-600">
                        {inferDocumentType(doc.original_filename)}
                      </td>
                      <td className="px-4 py-3 tabular-nums text-slate-600">
                        {doc.page_count}
                      </td>
                      <td className="px-4 py-3 tabular-nums text-slate-600">
                        {formatBytes(doc.file_size_bytes)}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap text-slate-600">
                        {formatDate(doc.created_at)}
                      </td>
                      <td className="px-4 py-3">
                        {doc.status === "vision_extracted" ? (
                          <span className="inline-flex rounded border border-amber-300 bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-900">
                            Read from image, please verify
                          </span>
                        ) : (
                          <span className="inline-flex rounded border border-slate-200 bg-slate-100 px-2 py-0.5 text-[11px] font-medium capitalize text-slate-700">
                            {doc.status}
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap text-right space-x-3">
                        <button
                          type="button"
                          onClick={() => onOpenDocument(doc.id)}
                          className="text-xs font-medium text-indigo-700 hover:text-indigo-900"
                        >
                          Open
                        </button>
                        <button
                          type="button"
                          onClick={() => onRequestDelete(doc)}
                          className="text-xs font-medium text-red-700 hover:text-red-900"
                        >
                          Delete
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Document Text Viewer */}
      {(isLoadingDetail || selectedDoc) && (
        <div className="rounded-lg border border-slate-200 bg-white">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-5 py-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                {isLoadingDetail
                  ? "Loading document text…"
                  : selectedDoc?.original_filename}
              </h2>
              {selectedDoc && (
                <p className="font-mono text-[11px] text-slate-500">
                  SHA-256: {selectedDoc.sha256_hash.slice(0, 16)}… ·{" "}
                  {selectedDoc.page_count} page
                  {selectedDoc.page_count === 1 ? "" : "s"}
                </p>
              )}
            </div>
            <div className="flex items-center gap-3">
              <span className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] text-slate-600">
                Untrusted document text — data only
              </span>
              <button
                type="button"
                onClick={onCloseDetail}
                className="text-xs font-medium text-slate-600 hover:text-slate-900"
              >
                Close
              </button>
            </div>
          </div>

          {isLoadingDetail ? (
            <div className="p-8 text-center text-sm text-slate-500">
              Extracting stored pages…
            </div>
          ) : (
            selectedDoc && (
              <div className="space-y-4 p-4">
                {selectedDoc.pages.map((page) => (
                  <article
                    key={page.page_number}
                    className="overflow-hidden rounded border border-slate-200"
                  >
                    <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50 px-3 py-1.5 text-xs">
                      <span className="font-semibold text-slate-700">
                        Page {page.page_number} of {selectedDoc.page_count}
                      </span>
                      <span className="tabular-nums text-slate-500">
                        {page.char_count} characters
                      </span>
                    </div>
                    <pre className="max-h-72 overflow-auto whitespace-pre-wrap break-words bg-white p-3 font-mono text-xs leading-relaxed text-slate-800">
                      {page.text_content.trim().length > 0
                        ? page.text_content
                        : "[No extractable text on this page]"}
                    </pre>
                  </article>
                ))}
              </div>
            )
          )}
        </div>
      )}
    </div>
  );
}
