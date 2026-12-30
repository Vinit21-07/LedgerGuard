"use client";

import { useEffect, useRef, useState } from "react";
import AiDocumentCheckPanel from "@/components/AiDocumentCheckPanel";
import {
  DocumentDetail,
  DocumentSummary,
  formatBytes,
  StoredDocType,
} from "@/lib/api";
import {
  compressImageIfNeeded,
  IMAGE_COMPRESS_LIMIT_BYTES,
} from "@/lib/imageCompress";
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
  onUploadFile: (file: File) => Promise<boolean>;
  onOpenDocument: (id: string) => void;
  onCloseDetail: () => void;
  onRequestDelete: (doc: DocumentSummary) => void;
  onRetryLoad: () => void;
  onUpdateDocumentType?: (id: string, docType: StoredDocType) => void;
}

const ACCEPTED_EXTENSIONS = [".pdf", ".png", ".jpg", ".jpeg", ".webp", ".docx"];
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

function isAllowedFile(file: File): boolean {
  const lower = file.name.toLowerCase();
  if (ACCEPTED_EXTENSIONS.some((ext) => lower.endsWith(ext))) {
    return true;
  }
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

function getFriendlyUploadError(message: string): {
  heading: string;
  body: string;
  isAiError: boolean;
} {
  const lower = message.toLowerCase();
  const isBusy =
    lower.includes("busy") ||
    lower.includes("rate limit") ||
    lower.includes("429") ||
    lower.includes("timed out") ||
    lower.includes("timeout") ||
    lower.includes("temporarily unavailable") ||
    lower.includes("503") ||
    lower.includes("504");
  const isAiFailure =
    isBusy ||
    lower.includes("vision") ||
    lower.includes("llm_api_key") ||
    lower.includes("could not extract text from image") ||
    lower.includes("ai reading");

  if (isBusy) {
    return {
      heading: "AI reading is busy right now: ",
      body: `${message} Wait a few seconds and click Retry to try again.`,
      isAiError: true,
    };
  }
  if (isAiFailure) {
    return {
      heading: "AI reading failed: ",
      body: `${message} You can click Retry, upload a clearer image, or upload a text-based PDF.`,
      isAiError: true,
    };
  }
  return {
    heading: "Upload rejected: ",
    body: message,
    isAiError: false,
  };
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
  onUpdateDocumentType,
}: DocumentsViewProps) {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [imageDims, setImageDims] = useState<{ width: number; height: number } | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [isCompressing, setIsCompressing] = useState(false);
  const [compressNote, setCompressNote] = useState<string | null>(null);
  const [localError, setLocalError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    return () => {
      if (previewUrl) {
        URL.revokeObjectURL(previewUrl);
      }
    };
  }, [previewUrl]);

  const clearSelection = () => {
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
    }
    setPreviewUrl(null);
    setImageDims(null);
    setSelectedFile(null);
    setCompressNote(null);
    setLocalError(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  const acceptFile = async (rawFile: File | null) => {
    setLocalError(null);
    setCompressNote(null);
    setImageDims(null);

    if (!rawFile) {
      clearSelection();
      return;
    }

    if (isOldDocFile(rawFile)) {
      setLocalError(
        "Old .doc files are not supported. Please save the file as .docx or PDF and upload again."
      );
      return;
    }

    if (!isAllowedFile(rawFile)) {
      setLocalError("Only PDF, JPG, PNG, WEBP, or DOCX files are supported.");
      return;
    }

    let nextFile = rawFile;
    if (isImageFile(rawFile)) {
      setIsCompressing(true);
      try {
        const result = await compressImageIfNeeded(
          rawFile,
          IMAGE_COMPRESS_LIMIT_BYTES
        );
        nextFile = result.file;
        if (result.width > 0 && result.height > 0) {
          setImageDims({ width: result.width, height: result.height });
        }
        if (result.compressed) {
          setCompressNote(
            `Compressed from ${formatBytes(result.originalSize)} to ${formatBytes(
              result.finalSize
            )} to fit the 4 MB limit while keeping text readable.`
          );
        }
      } catch (err) {
        setLocalError(
          err instanceof Error
            ? err.message
            : "Could not compress this image to fit the 4 MB limit."
        );
        setIsCompressing(false);
        return;
      } finally {
        setIsCompressing(false);
      }
    }

    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
    }
    setSelectedFile(nextFile);
    setPreviewUrl(isImageFile(nextFile) ? URL.createObjectURL(nextFile) : null);
  };

  const runUpload = async (fileToUpload: File) => {
    setLocalError(null);
    const ok = await onUploadFile(fileToUpload);
    if (ok) {
      clearSelection();
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFile) {
      setLocalError("Please choose or drop a PDF, JPG, PNG, WEBP, or DOCX file to upload.");
      return;
    }
    await runUpload(selectedFile);
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(false);
    const dropped = e.dataTransfer.files?.[0] ?? null;
    void acceptFile(dropped);
  };

  const activeErrorMessage = localError || uploadError;
  const formattedError = activeErrorMessage
    ? getFriendlyUploadError(activeErrorMessage)
    : null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Documents</h1>
          <p className="text-sm text-slate-500">
            Upload PDF, JPG, PNG, WEBP, or DOCX files (max {maxUploadMb} MB, {maxPages} PDF pages). Large photos are compressed in your browser to fit under 4 MB.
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

      {/* Upload dropzone + preview */}
      <form
        onSubmit={(e) => void handleSubmit(e)}
        className="rounded-lg border border-slate-200 bg-white p-4 space-y-3"
      >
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
          onDrop={handleDrop}
          className={`rounded-lg border-2 border-dashed p-5 text-center transition-colors ${
            isDragging
              ? "border-indigo-500 bg-indigo-50/70"
              : "border-slate-300 bg-slate-50/60 hover:border-slate-400"
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.png,.jpg,.jpeg,.webp,.docx,application/pdf,image/png,image/jpeg,image/webp,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            aria-label="Choose PDF, JPG, PNG, WEBP, or DOCX file"
            onChange={(e) => void acceptFile(e.target.files?.[0] ?? null)}
            className="sr-only"
          />

          <p className="text-sm font-medium text-slate-800">
            {isDragging
              ? "Drop your document here"
              : "Drag and drop a PDF, JPG, PNG, WEBP, or DOCX here"}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            or{" "}
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              className="font-semibold text-indigo-700 underline underline-offset-2 hover:text-indigo-900"
            >
              browse from your computer
            </button>{" "}
            (large images are compressed automatically to fit 4 MB)
          </p>
        </div>

        {isCompressing && (
          <div
            role="status"
            className="rounded border border-indigo-200 bg-indigo-50 px-3 py-2 text-xs text-indigo-800"
          >
            Optimizing image to fit within 4 MB while keeping text readable…
          </div>
        )}

        {/* Preview before upload */}
        {selectedFile && !isCompressing && (
          <div className="flex flex-wrap items-center gap-4 rounded-lg border border-slate-200 bg-slate-50 p-3">
            {previewUrl ? (
              <img
                src={previewUrl}
                alt={`Preview of ${selectedFile.name}`}
                className="h-24 w-24 shrink-0 rounded border border-slate-300 bg-white object-contain"
              />
            ) : (
              <div className="flex h-24 w-20 shrink-0 flex-col items-center justify-center rounded border border-slate-300 bg-white text-xs font-semibold text-slate-700">
                <span>{isDocxFile(selectedFile) ? "DOCX" : "PDF"}</span>
                <span className="mt-0.5 text-[10px] font-normal text-slate-400">
                  Preview
                </span>
              </div>
            )}

            <div className="min-w-0 flex-1 space-y-1">
              <p className="truncate text-sm font-medium text-slate-900">
                {selectedFile.name}
              </p>
              <p className="text-xs text-slate-600">
                {formatBytes(selectedFile.size)}
                {imageDims
                  ? ` · ${imageDims.width} × ${imageDims.height} px`
                  : " · Ready to upload"}
              </p>
              {compressNote && (
                <p className="text-xs font-medium text-emerald-700">
                  {compressNote}
                </p>
              )}
            </div>

            <button
              type="button"
              onClick={clearSelection}
              disabled={isUploading}
              className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-50"
            >
              Remove
            </button>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="text-xs text-slate-500">
            Images and scanned PDFs are read automatically when smart reading is available.
          </span>
          <button
            type="submit"
            disabled={isUploading || isCompressing}
            className="rounded-md bg-indigo-700 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-800 disabled:opacity-50"
          >
            {isUploading ? "Validating & Extracting…" : "Upload Document"}
          </button>
        </div>

        {formattedError && (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-3 rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800"
          >
            <div>
              <strong>{formattedError.heading}</strong>
              {formattedError.body}
            </div>
            {selectedFile && (uploadError || formattedError.isAiError) && (
              <button
                type="button"
                disabled={isUploading || isCompressing}
                onClick={() => void runUpload(selectedFile)}
                className="shrink-0 rounded border border-red-300 bg-white px-3 py-1 text-xs font-semibold text-red-800 hover:bg-red-100 disabled:opacity-50"
              >
                {isUploading ? "Retrying…" : "Retry"}
              </button>
            )}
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
          <div className="space-y-3 p-5" aria-label="Loading documents">
            {[0, 1, 2].map((i) => (
              <div
                key={i}
                className="flex items-center justify-between gap-4 border-b border-slate-100 pb-3 last:border-0 last:pb-0"
              >
                <div className="h-4 w-48 animate-pulse rounded bg-slate-200" />
                <div className="h-4 w-20 animate-pulse rounded bg-slate-200" />
                <div className="h-4 w-16 animate-pulse rounded bg-slate-200" />
              </div>
            ))}
          </div>
        ) : docsError && documents.length === 0 ? (
          <div className="p-8 text-center text-xs text-slate-500">
            Could not display documents right now. Use Refresh above to try again.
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
                      </td>
                      <td className="px-4 py-3 text-slate-600">
                        {onUpdateDocumentType ? (
                          <select
                            aria-label={`Document type for ${doc.original_filename}`}
                            value={doc.doc_type ?? "unknown"}
                            onChange={(e) =>
                              onUpdateDocumentType(
                                doc.id,
                                e.target.value as StoredDocType
                              )
                            }
                            className="rounded border border-slate-300 bg-white px-2 py-0.5 text-xs text-slate-800"
                          >
                            <option value="invoice">Invoice</option>
                            <option value="po">Purchase Order</option>
                            <option value="contract">Contract</option>
                            <option value="unknown">Other</option>
                          </select>
                        ) : (
                          doc.doc_type || inferDocumentType(doc.original_filename)
                        )}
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
        <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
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
              <>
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
                <AiDocumentCheckPanel
                  documentId={selectedDoc.id}
                  filename={selectedDoc.original_filename}
                />
              </>
            )
          )}
        </div>
      )}
    </div>
  );
}
