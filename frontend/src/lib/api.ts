export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") || "";

export interface HealthResponse {
  status: string;
  service: string;
  workspace_mode: string;
  workspace_id: string;
  limits: {
    max_upload_bytes: number;
    max_pdf_pages: number;
  };
}

export interface DocumentPage {
  page_number: number;
  text_content: string;
  char_count: number;
}

export interface DocumentSummary {
  id: string;
  workspace_id: string;
  is_demo_workspace: boolean;
  original_filename: string;
  stored_filename: string;
  file_size_bytes: number;
  page_count: number;
  sha256_hash: string;
  status: string;
  doc_type?: "po" | "invoice" | "contract" | "unknown" | null;
  paired_po_document_id?: string | null;
  created_at: string;
}

export interface DocumentDetail extends DocumentSummary {
  pages: DocumentPage[];
}

async function parseError(res: Response): Promise<string> {
  try {
    const body = (await res.json()) as { detail?: string };
    if (body && typeof body.detail === "string") {
      return body.detail;
    }
  } catch {
    // ignore JSON parse error
  }
  return `Request failed with status ${res.status}.`;
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie
    .split("; ")
    .find((row) => row.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.split("=").slice(1).join("=")) : null;
}

async function apiFetch(input: string, init: RequestInit = {}): Promise<Response> {
  const method = (init.method || "GET").toUpperCase();
  const headers = new Headers(init.headers);
  if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    const csrf = readCookie("lg_csrf");
    if (csrf && !headers.has("X-CSRF-Token")) {
      headers.set("X-CSRF-Token", csrf);
    }
  }
  return fetch(input, {
    ...init,
    headers,
    credentials: "include",
  });
}

// --- Auth types & helpers (HTTP-only session cookies + double-submit CSRF) ---

export interface AuthUser {
  id: string;
  email: string;
  full_name: string;
  organization_id: string;
  organization_name: string;
  role: "admin" | "member" | string;
  invite_code?: string | null;
  is_demo: boolean;
  google_linked?: boolean;
}

export async function authMe(): Promise<AuthUser | null> {
  const res = await apiFetch(`${API_BASE_URL}/api/auth/me`, { cache: "no-store" });
  if (res.status === 401) return null;
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as AuthUser;
}

export async function authLogin(payload: {
  email: string;
  password: string;
}): Promise<AuthUser> {
  const res = await apiFetch(`${API_BASE_URL}/api/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as AuthUser;
}

export async function authRegister(payload: {
  email: string;
  password: string;
  full_name: string;
  organization_name?: string;
  invite_code?: string;
}): Promise<AuthUser> {
  const res = await apiFetch(`${API_BASE_URL}/api/auth/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as AuthUser;
}

export async function authGoogle(payload: {
  credential: string;
  organization_name?: string;
  invite_code?: string;
}): Promise<AuthUser> {
  const res = await apiFetch(`${API_BASE_URL}/api/auth/google`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as AuthUser;
}

export async function linkGoogleAccount(credential: string): Promise<AuthUser> {
  const res = await apiFetch(`${API_BASE_URL}/api/auth/google/link`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ credential }),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as AuthUser;
}

export async function rotateInviteCode(): Promise<AuthUser> {
  const res = await apiFetch(`${API_BASE_URL}/api/auth/invite/rotate`, {
    method: "POST",
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as AuthUser;
}

export async function authDemo(): Promise<AuthUser> {
  const res = await apiFetch(`${API_BASE_URL}/api/auth/demo`, { method: "POST" });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as AuthUser;
}

export async function authLogout(): Promise<void> {
  await apiFetch(`${API_BASE_URL}/api/auth/logout`, { method: "POST" });
}

export async function fetchHealth(): Promise<HealthResponse> {
  const res = await apiFetch(`${API_BASE_URL}/api/health`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  return (await res.json()) as HealthResponse;
}

export async function listDocuments(): Promise<DocumentSummary[]> {
  const res = await apiFetch(`${API_BASE_URL}/api/documents`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  return (await res.json()) as DocumentSummary[];
}

export async function getDocument(documentId: string): Promise<DocumentDetail> {
  const res = await apiFetch(`${API_BASE_URL}/api/documents/${encodeURIComponent(documentId)}`, {
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  return (await res.json()) as DocumentDetail;
}

export async function uploadDocument(file: File): Promise<DocumentDetail> {
  const formData = new FormData();
  formData.append("file", file);

  const res = await apiFetch(`${API_BASE_URL}/api/documents/upload`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  return (await res.json()) as DocumentDetail;
}

export async function deleteDocument(documentId: string): Promise<void> {
  const res = await apiFetch(`${API_BASE_URL}/api/documents/${encodeURIComponent(documentId)}`, {
    method: "DELETE",
  });
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

// --- Invoice vs PO Audit types & API helpers ---

export type Severity = "critical" | "high" | "medium" | "low" | "info";

export interface LineItem {
  description: string;
  quantity: string;
  unit_price: string;
  line_total: string;
  gst_rate?: string | null;
  page?: number | null;
  source_text?: string | null;
}

export interface FieldProvenance {
  page?: number | null;
  source_text?: string | null;
}

export interface ExtractedDocumentData {
  doc_type: "po" | "invoice";
  supplier_name: string | null;
  supplier_gstin: string | null;
  buyer_name: string | null;
  buyer_gstin: string | null;
  doc_number: string | null;
  doc_date: string | null;
  place_of_supply: string | null;
  gst_rate: string | null;
  line_items: LineItem[];
  subtotal: string | null;
  cgst: string | null;
  sgst: string | null;
  igst: string | null;
  grand_total: string | null;
  provenance: Record<string, FieldProvenance>;
  extraction_method?: "template" | "llm_fallback" | "template_incomplete_no_llm";
  requires_confirmation?: boolean;
  external_llm_used?: boolean;
  external_llm_notice?: string | null;
  extraction_status?: string | null;
  ungrounded_fields?: string[];
}

export interface AuditFinding {
  code: string;
  title: string;
  severity: Severity;
  expected_value: string | null;
  observed_value: string | null;
  difference: string | null;
  page: number | null;
  source_text: string | null;
  note: string | null;
}

export interface AuditSummary {
  total_findings: number;
  critical: number;
  high: number;
  medium: number;
  low: number;
  info: number;
  issues_count?: number;
  passed_count?: number;
}

export interface ComparisonLineRow {
  description: string;
  po_description: string | null;
  inv_description: string | null;
  po_quantity: string | null;
  inv_quantity: string | null;
  qty_diff: string | null;
  qty_mismatch: boolean;
  po_unit_price: string | null;
  inv_unit_price: string | null;
  unit_price_diff: string | null;
  unit_price_mismatch: boolean;
  po_line_total: string | null;
  inv_line_total: string | null;
  line_total_diff: string | null;
  line_total_mismatch: boolean;
  status: "match" | "mismatch" | "invoice_only" | "po_only";
}

export interface ComparisonTotals {
  po_subtotal: string | null;
  inv_subtotal: string | null;
  subtotal_diff: string | null;
  subtotal_mismatch: boolean;
  po_tax_total: string | null;
  inv_tax_total: string | null;
  tax_total_diff: string | null;
  tax_total_mismatch: boolean;
  po_grand_total: string | null;
  inv_grand_total: string | null;
  grand_total_diff: string | null;
  grand_total_pct: string | null;
  grand_total_mismatch: boolean;
  difference_direction: "higher" | "lower" | "equal" | "missing";
}

export interface AuditComparison {
  rows: ComparisonLineRow[];
  totals: ComparisonTotals;
}

export interface AuditRunResponse {
  summary: AuditSummary;
  findings: AuditFinding[];
  po_data: ExtractedDocumentData;
  invoice_data: ExtractedDocumentData;
  comparison?: AuditComparison | null;
  paired_po_filename?: string | null;
  paired_po_number?: string | null;
}

export interface DemoPairResponse {
  label: string;
  po_document_id: string;
  invoice_document_id: string;
  po_data: ExtractedDocumentData;
  invoice_data: ExtractedDocumentData;
  audit: AuditRunResponse;
}

export async function createDemoPair(): Promise<DemoPairResponse> {
  const res = await apiFetch(`${API_BASE_URL}/api/audit/demo-pair`, {
    method: "POST",
  });
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  return (await res.json()) as DemoPairResponse;
}

export async function extractDocumentFields(
  documentId: string
): Promise<ExtractedDocumentData> {
  const res = await apiFetch(
    `${API_BASE_URL}/api/documents/${encodeURIComponent(documentId)}/extract`,
    { cache: "no-store" }
  );
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  return (await res.json()) as ExtractedDocumentData;
}

export async function runAuditCheck(payload: {
  po_document_id?: string | null;
  invoice_document_id?: string | null;
  po_data: ExtractedDocumentData;
  invoice_data: ExtractedDocumentData;
  approved_fuzzy_matches?: Record<string, string>;
  log_event?: boolean;
  is_correction?: boolean;
}): Promise<AuditRunResponse> {
  const res = await apiFetch(`${API_BASE_URL}/api/audit/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  return (await res.json()) as AuditRunResponse;
}

// --- Contract Review types & API helpers ---

export type ClauseType =
  | "payment"
  | "renewal"
  | "termination"
  | "price_change"
  | "liability"
  | "indemnity"
  | "confidentiality"
  | "ip"
  | "dispute";

export type FindingStatus = "open" | "accepted" | "dismissed";

export interface ContractPageText {
  page_number: number;
  text_content: string;
}

export interface ContractFinding {
  id: string;
  clause_type: ClauseType;
  title: string;
  exact_quote: string;
  page: number;
  severity: Severity;
  explanation: string;
  lawyer_question: string;
  source: "rule" | "llm" | "rule+llm";
  status: FindingStatus;
  checklist_ref_id?: string | null;
  checklist_ref_title?: string | null;
  checklist_ref_source?: string;
}

export interface ContractReviewSummary {
  total_findings: number;
  high_or_critical: number;
  medium: number;
  low_or_info: number;
  discarded_llm_count: number;
}

export interface ContractReviewResponse {
  document_id: string;
  filename: string;
  label: string | null;
  used_llm: boolean;
  llm_status: string;
  pages: ContractPageText[];
  findings: ContractFinding[];
  discarded_llm_count: number;
  summary: ContractReviewSummary;
}

export async function createAndReviewDemoContract(): Promise<ContractReviewResponse> {
  const res = await apiFetch(`${API_BASE_URL}/api/contracts/demo`, {
    method: "POST",
  });
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  return (await res.json()) as ContractReviewResponse;
}

export async function reviewContractDocument(
  documentId: string,
  options?: { runAi?: boolean; logEvent?: boolean }
): Promise<ContractReviewResponse> {
  const params = new URLSearchParams();
  if (options?.runAi === false) params.set("run_ai", "false");
  if (options?.logEvent === false) params.set("log_event", "false");
  const qs = params.toString();
  const res = await apiFetch(
    `${API_BASE_URL}/api/contracts/${encodeURIComponent(documentId)}/review${qs ? `?${qs}` : ""}`,
    { method: "POST" }
  );
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  return (await res.json()) as ContractReviewResponse;
}

// --- Audit Log, PDF Report Export, Vendor Email Draft, Load Demo Data ---

export type AuditEventType =
  | "upload"
  | "analysis"
  | "correction"
  | "accept"
  | "dismiss"
  | "export"
  | "delete";

export interface AuditEventRecord {
  id: number;
  workspace_id: string;
  event_type: AuditEventType | string;
  subject: string;
  summary: string;
  prev_hash?: string;
  entry_hash?: string;
  created_at: string;
}

export interface AuditChainVerifyResult {
  valid: boolean;
  total_checked: number;
  broken_event_id: number | null;
  reason: string | null;
}

export async function verifyAuditLogIntegrity(): Promise<AuditChainVerifyResult> {
  const res = await apiFetch(`${API_BASE_URL}/api/audit-log/verify`, {
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  return (await res.json()) as AuditChainVerifyResult;
}

export async function fetchAuditLog(): Promise<AuditEventRecord[]> {
  const res = await apiFetch(`${API_BASE_URL}/api/audit-log`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  return (await res.json()) as AuditEventRecord[];
}

export async function recordContractDecision(
  documentId: string,
  payload: {
    decision: "accepted" | "dismissed";
    clause_type: string;
    title: string;
    page?: number | null;
  }
): Promise<void> {
  const res = await apiFetch(
    `${API_BASE_URL}/api/contracts/${encodeURIComponent(documentId)}/decision`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }
  );
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
}

export interface ReportFindingPayload {
  document_name?: string;
  title: string;
  category: string;
  severity: string;
  expected_value?: string | null;
  observed_value?: string | null;
  difference?: string | null;
  page?: number | null;
  source_text?: string | null;
  explanation?: string | null;
  decision?: string;
}

export async function exportReportPdf(payload: {
  report_title: string;
  document_names: string[];
  document_ids?: string[];
  use_server_data?: boolean;
  findings: ReportFindingPayload[];
  is_demo_data?: boolean;
}): Promise<Blob> {
  const res = await apiFetch(`${API_BASE_URL}/api/reports/export-pdf`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  return res.blob();
}

export function triggerBlobDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export interface DraftVendorEmailResponse {
  subject: string;
  body: string;
  generated_by: string;
  notice: string;
}

export async function draftVendorEmail(payload: {
  supplier_name?: string | null;
  invoice_number?: string | null;
  po_number?: string | null;
  findings: {
    title: string;
    expected_value?: string | null;
    observed_value?: string | null;
    difference?: string | null;
    page?: number | null;
  }[];
}): Promise<DraftVendorEmailResponse> {
  const res = await apiFetch(`${API_BASE_URL}/api/audit/draft-email`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  return (await res.json()) as DraftVendorEmailResponse;
}

export async function loadDemoDataBundle(): Promise<{
  label: string;
  po_document_id: string;
  invoice_document_id: string;
  contract_document_id: string;
}> {
  const res = await apiFetch(`${API_BASE_URL}/api/demo/load`, { method: "POST" });
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  return (await res.json()) as {
    label: string;
    po_document_id: string;
    invoice_document_id: string;
    contract_document_id: string;
  };
}

// --- Samples & Organisation Settings ---

export function getSampleDownloadUrl(sampleType: "po" | "invoice" | "contract"): string {
  return `${API_BASE_URL}/api/samples/${sampleType}`;
}

export interface OrgMember {
  id: string;
  full_name: string;
  email: string;
  role: "admin" | "member" | string;
  created_at: string;
}

export interface OrgSettingsResponse {
  organization_id: string;
  organization_name: string;
  is_demo: boolean;
  role: "admin" | "member" | string;
  google_linked?: boolean;
  invite_code: string | null;
  members: OrgMember[];
}

export async function fetchOrgSettings(): Promise<OrgSettingsResponse> {
  const res = await apiFetch(`${API_BASE_URL}/api/settings/org`, {
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  return (await res.json()) as OrgSettingsResponse;
}

export async function deleteAllOrgData(): Promise<{
  deleted_documents: number;
  organization_id: string;
}> {
  const res = await apiFetch(`${API_BASE_URL}/api/settings/org/data`, {
    method: "DELETE",
  });
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  return (await res.json()) as {
    deleted_documents: number;
    organization_id: string;
  };
}

// --- AI Document Check (reading accuracy verification) ---

export type AiCheckStatus = "matched" | "needs_review" | "not_found";

export interface AiCheckField {
  field: string;
  label: string;
  value: string | null;
  source_text: string | null;
  page: number | null;
  status: AiCheckStatus;
  reason: string | null;
}

export interface AiArithmeticSummary {
  checked: boolean;
  matches: boolean | null;
  calculated_total: string | null;
  printed_total: string | null;
  difference: string | null;
  note: string | null;
}

export interface AiDocCheckResponse {
  document_id: string;
  filename: string;
  status: "completed" | "failed" | "unavailable";
  error_message: string | null;
  disclaimer: string;
  fields: AiCheckField[];
  arithmetic_check: AiArithmeticSummary;
}

export async function runAiDocumentCheck(
  documentId: string
): Promise<AiDocCheckResponse> {
  const res = await apiFetch(
    `${API_BASE_URL}/api/documents/${encodeURIComponent(documentId)}/ai-check`,
    { method: "POST" }
  );
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  return (await res.json()) as AiDocCheckResponse;
}

// --- Vendors (grouped by supplier GSTIN, org-scoped) ---

export interface VendorInvoiceRow {
  document_id: string;
  original_filename: string;
  doc_number: string | null;
  doc_date: string | null;
  grand_total: string | null;
  flagged_count: number;
}

export interface VendorPricePoint {
  doc_number: string | null;
  doc_date: string | null;
  unit_price: string;
}

export interface VendorItemPriceHistory {
  description: string;
  points: VendorPricePoint[];
}

export interface VendorPriceAlert {
  description: string;
  previous_invoice_number: string | null;
  previous_date: string | null;
  previous_unit_price: string;
  current_invoice_number: string | null;
  current_date: string | null;
  current_unit_price: string;
  difference: string;
  percent_change: string;
}

export interface VendorSummary {
  supplier_gstin: string | null;
  gstin_key: string;
  supplier_name: string;
  invoice_count: number;
  total_billed: string;
  flagged_count: number;
  price_alert_count: number;
  invoices: VendorInvoiceRow[];
  price_alerts: VendorPriceAlert[];
  price_history: VendorItemPriceHistory[];
}

export async function fetchVendors(): Promise<VendorSummary[]> {
  const res = await apiFetch(`${API_BASE_URL}/api/vendors`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  return (await res.json()) as VendorSummary[];
}

export type StoredDocType = "po" | "invoice" | "contract" | "unknown";

export async function updateDocumentMeta(
  documentId: string,
  payload: {
    doc_type?: StoredDocType;
    paired_po_document_id?: string | null;
  }
): Promise<DocumentDetail> {
  const res = await apiFetch(
    `${API_BASE_URL}/api/documents/${encodeURIComponent(documentId)}`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }
  );
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  return (await res.json()) as DocumentDetail;
}

export interface PoCandidate {
  id: string;
  original_filename: string;
  doc_number: string | null;
  supplier_gstin: string | null;
}

export interface InvoiceMatchEntry {
  invoice_document_id: string;
  invoice_filename: string;
  invoice_number: string | null;
  supplier_gstin: string | null;
  po_reference: string | null;
  status: "matched" | "ambiguous" | "unmatched";
  match_reason: string;
  paired_po_document_id: string | null;
  paired_po_filename: string | null;
  paired_po_number: string | null;
  candidates: PoCandidate[];
}

export interface AuditMatchesResponse {
  pos: PoCandidate[];
  invoices: InvoiceMatchEntry[];
}

export async function fetchAuditMatches(): Promise<AuditMatchesResponse> {
  const res = await apiFetch(`${API_BASE_URL}/api/audit/matches`, {
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  return (await res.json()) as AuditMatchesResponse;
}
