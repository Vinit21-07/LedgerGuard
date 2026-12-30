"use client";

import { useCallback, useEffect, useState } from "react";
import AuditLogView from "@/components/AuditLogView";
import AuthScreen from "@/components/AuthScreen";
import AuditPanel from "@/components/AuditPanel";
import ConfirmDeleteDialog from "@/components/ConfirmDeleteDialog";
import ContractReviewPanel from "@/components/ContractReviewPanel";
import DocumentsView from "@/components/DocumentsView";
import NewCheckView from "@/components/NewCheckView";
import OverviewView, {
  DerivedFindingRow,
  WorkspaceStats,
} from "@/components/OverviewView";
import ReportsView from "@/components/ReportsView";
import SettingsView from "@/components/SettingsView";
import Sidebar, { NavSection } from "@/components/Sidebar";
import TopBar from "@/components/TopBar";
import VendorsView from "@/components/VendorsView";
import {
  AuditEventRecord,
  authDemo,
  authLogout,
  authMe,
  AuthUser,
  deleteDocument,
  DocumentDetail,
  DocumentSummary,
  exportReportPdf,
  extractDocumentFields,
  fetchAuditLog,
  fetchAuditMatches,
  fetchHealth,
  getDocument,
  HealthResponse,
  listDocuments,
  loadDemoDataBundle,
  reviewContractDocument,
  runAuditCheck,
  StoredDocType,
  triggerBlobDownload,
  updateDocumentMeta,
  uploadDocument,
} from "@/lib/api";

const EMPTY_STATS: WorkspaceStats = {
  documentsProcessed: 0,
  openFindings: 0,
  invoiceDiscrepancies: 0,
  contractClausesFlagged: 0,
  invoicesToHold: 0,
  holdTotalDiff: null,
  contractsToReview: 0,
};

function parseDecimalToPaise(raw: string | null | undefined): bigint | null {
  if (!raw) return null;
  const match = raw.trim().match(/^([+-])?(\d+)(?:\.(\d{1,2}))?$/);
  if (!match) return null;
  const sign = match[1] === "-" ? BigInt(-1) : BigInt(1);
  const rupees = BigInt(match[2]);
  const paiseStr = (match[3] ?? "").padEnd(2, "0").slice(0, 2);
  return sign * (rupees * BigInt(100) + BigInt(paiseStr));
}

function formatPaiseToSignedDecimal(paise: bigint): string {
  const sign = paise < BigInt(0) ? "-" : paise > BigInt(0) ? "+" : "";
  const abs = paise < BigInt(0) ? -paise : paise;
  const rupees = abs / BigInt(100);
  const rem = (abs % BigInt(100)).toString().padStart(2, "0");
  return `${sign}${rupees.toString()}.${rem}`;
}

export default function HomePage() {
  const [authUser, setAuthUser] = useState<AuthUser | null>(null);
  const [isCheckingAuth, setIsCheckingAuth] = useState(true);
  const [activeSection, setActiveSection] = useState<NavSection>("overview");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [isLoadingDocs, setIsLoadingDocs] = useState(true);
  const [docsError, setDocsError] = useState<string | null>(null);

  const [auditEvents, setAuditEvents] = useState<AuditEventRecord[]>([]);
  const [isLoadingLog, setIsLoadingLog] = useState(false);
  const [logError, setLogError] = useState<string | null>(null);

  const [selectedDoc, setSelectedDoc] = useState<DocumentDetail | null>(null);
  const [isLoadingDetail, setIsLoadingDetail] = useState(false);

  const [isUploading, setIsUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null);

  const [deleteTarget, setDeleteTarget] = useState<DocumentSummary | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const [stats, setStats] = useState<WorkspaceStats>(EMPTY_STATS);
  const [reportRows, setReportRows] = useState<DerivedFindingRow[]>([]);
  const [isLoadingStats, setIsLoadingStats] = useState(false);
  const [statsError, setStatsError] = useState<string | null>(null);

  const [isLoadingDemo, setIsLoadingDemo] = useState(false);
  const [isExportingReport, setIsExportingReport] = useState(false);
  const [hasExportedReport, setHasExportedReport] = useState(false);

  const refreshAuditLog = useCallback(async () => {
    setIsLoadingLog(true);
    setLogError(null);
    try {
      const events = await fetchAuditLog();
      setAuditEvents(events);
    } catch (err) {
      setLogError(
        err instanceof Error ? err.message : "Failed to load audit log."
      );
    } finally {
      setIsLoadingLog(false);
    }
  }, []);

  const computeMetricsFromDb = useCallback(async (docs: DocumentSummary[]) => {
    setIsLoadingStats(true);
    setStatsError(null);

    if (docs.length === 0) {
      setStats(EMPTY_STATS);
      setReportRows([]);
      setIsLoadingStats(false);
      return;
    }

    try {
      const derivedRows: DerivedFindingRow[] = [];
      let invoiceDiscrepancies = 0;
      let contractClausesFlagged = 0;
      let invoicesToHold = 0;
      let contractsToReview = 0;
      let holdDiffPaise = BigInt(0);
      let hasHoldDiff = false;

      const contractDocs = docs.filter((d) => d.doc_type === "contract");
      const matchesResp = await fetchAuditMatches();

      for (const match of matchesResp.invoices) {
        if (match.status !== "matched" || !match.paired_po_document_id) {
          // Zero or multiple POs match: never guess poDocs[0].
          continue;
        }
        const [poData, invData] = await Promise.all([
          extractDocumentFields(match.paired_po_document_id),
          extractDocumentFields(match.invoice_document_id),
        ]);
        const audit = await runAuditCheck({
          po_document_id: match.paired_po_document_id,
          invoice_document_id: match.invoice_document_id,
          po_data: poData,
          invoice_data: invData,
          log_event: false,
        });
        const pairedPoLabel =
          audit.paired_po_filename || match.paired_po_filename || "PO";
        const shouldHold = audit.findings.some(
          (f) => f.severity === "critical" || f.severity === "high"
        );
        if (shouldHold) {
          invoicesToHold += 1;
          const parsedDiff = parseDecimalToPaise(
            audit.comparison?.totals.grand_total_diff
          );
          if (parsedDiff !== null) {
            holdDiffPaise += parsedDiff;
            hasHoldDiff = true;
          }
        }
        for (const f of audit.findings) {
          if (f.severity !== "info") {
            invoiceDiscrepancies += 1;
          }
          derivedRows.push({
            id: `inv-${match.invoice_document_id}-${f.code}-${derivedRows.length}`,
            documentId: match.invoice_document_id,
            documentName: match.invoice_filename,
            category: "Invoice Audit",
            title: f.title,
            severity: f.severity,
            detail: [
              `PO: ${pairedPoLabel}`,
              f.expected_value ? `Expected: ${f.expected_value}` : null,
              f.observed_value ? `Observed: ${f.observed_value}` : null,
              f.difference ? `Diff: ${f.difference}` : null,
            ]
              .filter(Boolean)
              .join(" · "),
            page: f.page,
            status: "open",
          });
        }
      }

      for (const cDoc of contractDocs) {
        const review = await reviewContractDocument(cDoc.id, {
          runAi: false,
          logEvent: false,
        });
        if (review.findings.length > 0) {
          contractsToReview += 1;
        }
        contractClausesFlagged += review.findings.length;
        for (const f of review.findings) {
          derivedRows.push({
            id: `con-${cDoc.id}-${f.id}`,
            documentId: cDoc.id,
            documentName: cDoc.original_filename,
            category: "Contract Review",
            title: f.title,
            severity: f.severity,
            detail: f.explanation,
            page: f.page,
            status: f.status,
          });
        }
      }

      setReportRows(derivedRows);
      setStats({
        documentsProcessed: docs.length,
        openFindings: invoiceDiscrepancies + contractClausesFlagged,
        invoiceDiscrepancies,
        contractClausesFlagged,
        invoicesToHold,
        holdTotalDiff: hasHoldDiff
          ? formatPaiseToSignedDecimal(holdDiffPaise)
          : null,
        contractsToReview,
      });
    } catch (err) {
      setStatsError(
        err instanceof Error
          ? err.message
          : "Failed to calculate database metrics."
      );
    } finally {
      setIsLoadingStats(false);
    }
  }, []);

  const refreshAll = useCallback(async () => {
    setIsLoadingDocs(true);
    setDocsError(null);
    try {
      const h = await fetchHealth();
      setHealth(h);
      setHealthError(null);
    } catch (err) {
      setHealth(null);
      setHealthError(
        err instanceof Error ? err.message : "Backend API unreachable."
      );
    }

    try {
      const docs = await listDocuments();
      setDocuments(docs);
      void computeMetricsFromDb(docs);
      void refreshAuditLog();
    } catch (err) {
      setDocsError(
        err instanceof Error ? err.message : "Failed to load documents."
      );
      setStats(EMPTY_STATS);
      setReportRows([]);
    } finally {
      setIsLoadingDocs(false);
    }
  }, [computeMetricsFromDb, refreshAuditLog]);

  useEffect(() => {
    const wantsDemo =
      typeof window !== "undefined" &&
      new URLSearchParams(window.location.search).get("demo") === "1";

    void authMe()
      .then((user) => {
        if (user) {
          setAuthUser(user);
          return;
        }
        if (wantsDemo) {
          return authDemo().then((demoUser) => {
            setAuthUser(demoUser);
            if (typeof window !== "undefined") {
              window.history.replaceState({}, "", "/app");
            }
          });
        }
        setAuthUser(null);
      })
      .catch(() => setAuthUser(null))
      .finally(() => setIsCheckingAuth(false));
  }, []);

  useEffect(() => {
    if (authUser) {
      void refreshAll();
    }
  }, [authUser, refreshAll]);

  const handleLogout = async () => {
    await authLogout().catch(() => {});
    setAuthUser(null);
    setDocuments([]);
    setSelectedDoc(null);
    setAuditEvents([]);
    setReportRows([]);
    setStats(EMPTY_STATS);
    setActiveSection("overview");
  };

  const handleLoadDemoData = async () => {
    setIsLoadingDemo(true);
    setStatsError(null);
    try {
      await loadDemoDataBundle();
      await refreshAll();
    } catch (err) {
      setStatsError(
        err instanceof Error ? err.message : "Failed to load demo data."
      );
    } finally {
      setIsLoadingDemo(false);
    }
  };

  const handleExportConsolidatedPdf = async () => {
    setIsExportingReport(true);
    setStatsError(null);
    try {
      const blob = await exportReportPdf({
        report_title: "PayParakh — Consolidated Review Report",
        document_names: documents.map((d) => d.original_filename),
        document_ids: documents.map((d) => d.id),
        use_server_data: true,
        findings: [],
        is_demo_data: documents.some((d) =>
          d.original_filename.toUpperCase().includes("SYNTHETIC")
        ),
      });
      triggerBlobDownload(blob, "payparakh-consolidated-report.pdf");
      setHasExportedReport(true);
      void refreshAuditLog();
    } catch (err) {
      setStatsError(
        err instanceof Error ? err.message : "Failed to export PDF report."
      );
    } finally {
      setIsExportingReport(false);
    }
  };

  const handleOpenDocument = async (id: string) => {
    setActiveSection("documents");
    setIsLoadingDetail(true);
    setDocsError(null);
    try {
      const detail = await getDocument(id);
      setSelectedDoc(detail);
    } catch (err) {
      setDocsError(
        err instanceof Error ? err.message : "Failed to open document."
      );
    } finally {
      setIsLoadingDetail(false);
    }
  };

  const handleUploadFile = async (file: File): Promise<boolean> => {
    setUploadError(null);
    setUploadSuccess(null);
    setIsUploading(true);
    try {
      const created = await uploadDocument(file);
      setSelectedDoc(created);
      setUploadSuccess(
        `Extracted ${created.page_count} page${
          created.page_count === 1 ? "" : "s"
        } from "${created.original_filename}".`
      );
      await refreshAll();
      return true;
    } catch (err) {
      setUploadError(
        err instanceof Error ? err.message : "Upload failed. Please try again."
      );
      return false;
    } finally {
      setIsUploading(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    setIsDeleting(true);
    setDeleteError(null);
    try {
      await deleteDocument(deleteTarget.id);
      if (selectedDoc?.id === deleteTarget.id) {
        setSelectedDoc(null);
      }
      setDeleteTarget(null);
      await refreshAll();
    } catch (err) {
      setDeleteError(
        err instanceof Error ? err.message : "Failed to delete document."
      );
    } finally {
      setIsDeleting(false);
    }
  };

  const maxUploadMb = health
    ? Math.round(health.limits.max_upload_bytes / (1024 * 1024))
    : 10;
  const maxPages = health ? health.limits.max_pdf_pages : 20;

  if (isCheckingAuth) {
    return (
      <div className="flex h-screen items-center justify-center bg-slate-100 text-sm text-slate-600">
        Checking session…
      </div>
    );
  }

  if (!authUser) {
    return <AuthScreen onAuthenticated={(u) => setAuthUser(u)} />;
  }

  return (
    <div className="flex h-screen overflow-hidden lg-dashboard-bg text-[#0B1026]">
      <Sidebar
        active={activeSection}
        onSelect={setActiveSection}
        documentCount={documents.length}
        openFindingsCount={stats.openFindings}
        apiHealthy={health ? true : healthError ? false : null}
        workspaceId={authUser.organization_name}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
      />

      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <TopBar
          section={activeSection}
          apiHealthy={health ? true : healthError ? false : null}
          orgName={authUser.organization_name}
          userRole={authUser.role}
          isDemo={authUser.is_demo}
          onLogout={() => void handleLogout()}
          onOpenMenu={() => setMobileMenuOpen(true)}
        />

        <main className="min-w-0 flex-1 overflow-y-auto overflow-x-hidden px-3 py-3 sm:px-5 sm:py-4">
          {healthError && (
            <div
              role="alert"
              className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-800"
            >
              <span>
                <strong className="font-semibold">Backend offline: </strong>
                {healthError}
              </span>
              <button
                type="button"
                onClick={() => void refreshAll()}
                className="rounded border border-red-300 bg-white px-2.5 py-1 text-xs font-medium text-red-800 hover:bg-red-100"
              >
                Retry
              </button>
            </div>
          )}

          <div className="mx-auto max-w-[1200px]">
            {activeSection === "overview" && (
              <OverviewView
                stats={stats}
                reportRows={reportRows}
                documents={documents}
                isLoading={isLoadingDocs}
                isLoadingStats={isLoadingStats}
                isLoadingDemo={isLoadingDemo}
                error={docsError || statsError}
                onRetry={() => void refreshAll()}
                onNavigate={setActiveSection}
                onOpenDocument={(id) => void handleOpenDocument(id)}
                onLoadDemoData={() => void handleLoadDemoData()}
                hasExportedReport={
                  hasExportedReport ||
                  auditEvents.some((e) => e.event_type === "export")
                }
              />
            )}

          {activeSection === "new-check" && (
            <NewCheckView
              documents={documents}
              onDocumentsChanged={() => void refreshAll()}
            />
          )}

          {activeSection === "invoice-audit" && (
            <AuditPanel
              documents={documents}
              onDocumentsChanged={() => void refreshAll()}
            />
          )}

          {activeSection === "contract-review" && (
            <ContractReviewPanel
              documents={documents}
              onDocumentsChanged={() => void refreshAll()}
            />
          )}

          {activeSection === "documents" && (
            <DocumentsView
              documents={documents}
              selectedDoc={selectedDoc}
              isLoadingDocs={isLoadingDocs}
              isLoadingDetail={isLoadingDetail}
              docsError={docsError}
              isUploading={isUploading}
              uploadError={uploadError}
              uploadSuccess={uploadSuccess}
              maxUploadMb={maxUploadMb}
              maxPages={maxPages}
              onUploadFile={handleUploadFile}
              onOpenDocument={(id) => void handleOpenDocument(id)}
              onCloseDetail={() => setSelectedDoc(null)}
              onRequestDelete={(doc) => {
                setDeleteError(null);
                setDeleteTarget(doc);
              }}
              onRetryLoad={() => void refreshAll()}
              onUpdateDocumentType={(id, docType: StoredDocType) => {
                void updateDocumentMeta(id, { doc_type: docType })
                  .then(() => refreshAll())
                  .catch((err) =>
                    setDocsError(
                      err instanceof Error
                        ? err.message
                        : "Failed to update document type."
                    )
                  );
              }}
            />
          )}

          {activeSection === "vendors" && (
            <VendorsView
              onOpenDocument={(id) => void handleOpenDocument(id)}
            />
          )}

          {activeSection === "reports" && (
            <ReportsView
              rows={reportRows}
              isLoading={isLoadingDocs || isLoadingStats}
              isExporting={isExportingReport}
              error={docsError || statsError}
              onRetry={() => void refreshAll()}
              onExportPdf={() => void handleExportConsolidatedPdf()}
              onOpenDocument={(id) => void handleOpenDocument(id)}
            />
          )}

          {activeSection === "audit-log" && (
            <AuditLogView
              events={auditEvents}
              isLoading={isLoadingLog}
              error={logError}
              onRetry={() => void refreshAuditLog()}
            />
          )}

          {activeSection === "settings" && (
            <SettingsView
              onDataDeleted={() => {
                setSelectedDoc(null);
                setHasExportedReport(false);
                void refreshAll();
              }}
            />
          )}
          </div>
        </main>
      </div>

      {deleteTarget && (
        <ConfirmDeleteDialog
          filename={deleteTarget.original_filename}
          isDeleting={isDeleting}
          error={deleteError}
          onCancel={() => {
            if (!isDeleting) {
              setDeleteTarget(null);
              setDeleteError(null);
            }
          }}
          onConfirm={() => void handleConfirmDelete()}
        />
      )}
    </div>
  );
}
