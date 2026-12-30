# PayParakh — Technical Documentation

**Live Frontend:** https://pay-parakh.vercel.app  
**Live Backend API:** https://pay-parakh-api.vercel.app  
**Health Check:** https://pay-parakh-api.vercel.app/api/health  
**OpenAPI Docs:** https://pay-parakh-api.vercel.app/docs

---

## 1. Environment Configuration Reference

### Backend (`backend/` — Vercel Environment Variables)
- `ENVIRONMENT` — `production` on Vercel (enforces Supabase-only, 4 MB cap, `Secure` cookies, no wildcard CORS).
- `DATABASE_URL` — Supabase PostgreSQL Session Pooler URL (port `5432`).
- `STORAGE_BACKEND` — `supabase` in production.
- `SUPABASE_URL` — Supabase project URL.
- `SUPABASE_SERVICE_ROLE_KEY` — Server-only secret key (never exposed to the frontend).
- `SUPABASE_STORAGE_BUCKET` — Private Supabase Storage bucket name.
- `CORS_ORIGINS` — `https://pay-parakh.vercel.app` (exact origin, no trailing slash, no `*`).
- `MAX_UPLOAD_BYTES` — Automatically capped at `4194304` (4 MB) in production (below Vercel's 4.5 MB body limit).
- `MAX_PDF_PAGES` — Maximum allowed PDF pages (default `20`).
- `LLM_API_KEY` — Optional bearer key for OpenAI-compatible vision OCR, extraction fallback, contract enhancement, and AI Document Check.
- `LLM_BASE_URL` — OpenAI-compatible endpoint base URL.
- `LLM_MODEL` — Model name (e.g., `gpt-4o-mini` or Gemini OpenAI-compat model).
- `GOOGLE_CLIENT_ID` — Google OAuth 2.0 Web Client ID for backend ID-token verification.

### Frontend (`frontend/` — Vercel Environment Variables)
- `BACKEND_API_URL` — `https://pay-parakh-api.vercel.app` (used server-side by `next.config.mjs` to proxy `/api/:path*`).
- `NEXT_PUBLIC_API_BASE_URL` — Leave empty in production so browser requests use same-origin `/api/*` paths.
- `NEXT_PUBLIC_GOOGLE_CLIENT_ID` — Matching Google OAuth 2.0 Web Client ID.

---

## 2. Supabase SQL Migrations

Run in order in the Supabase SQL Editor (all idempotent):
1. `backend/migrations/001_initial_schema.sql` — Core tables, foreign keys, indexes, RLS, privilege revocation.
2. `backend/migrations/002_private_storage_bucket.sql` — Private storage bucket (`public = FALSE`).
3. `backend/migrations/003_document_type_and_po_pairing.sql` — `documents.doc_type`, `documents.paired_po_document_id`, and indexes.
4. `backend/migrations/004_contract_decisions.sql` — `contract_finding_decisions` table with unique constraint, index, and RLS.
5. `backend/migrations/005_user_google_sub.sql` — Nullable `users.google_sub` + partial unique index preventing email-only Google account linking.

---

## 3. REST API Reference

Base URL: `https://pay-parakh-api.vercel.app` (proxied via `https://pay-parakh.vercel.app/api/*`).

All mutation endpoints (`POST`, `PATCH`, `DELETE`) require `X-CSRF-Token` matching the `lg_csrf` cookie once `lg_session` is active. CORS allows `GET`, `POST`, `PATCH`, `DELETE`, and `OPTIONS`.

### Public Endpoints
- `GET /api/health` — Returns service health, workspace mode, and upload limits.
- `GET /api/samples/{sample_type}` — Streams synthetic PDF attachment for `po`, `invoice`, or `contract`.

### Authentication Endpoints
- `POST /api/auth/register` — Creates an organisation (`admin`) with `organization_name`, or joins (`member`) with `invite_code` (invite guesses are rate-limited per client IP using Vercel proxy headers).
- `POST /api/auth/login` — Verifies email/password (`scrypt`), enforces DB rate limit, sets HTTP-only cookie.
- `POST /api/auth/google` — Verifies Google ID token on the backend, matches `google_sub`, and returns `409 Conflict` if an existing password account already uses that email (never auto-links by email alone).
- `POST /api/auth/demo` — Creates an isolated temporary demo organisation per visitor (rate-limited, invite codes disabled, auto-cleanup for expired orgs).
- `POST /api/auth/logout` — Deletes session record and clears cookies.
- `GET /api/auth/me` — Returns current user, role, organisation, and (admin-only, non-demo) `invite_code`.
- `POST /api/auth/invite/rotate` — Admin-only invite code rotation (`403` for members and demo orgs).

### Documents Endpoints
- `POST /api/documents/upload` — Accepts `multipart/form-data` (`file`) for PDF, PNG, JPG/JPEG, WEBP, or DOCX. Rejects old `.doc`, validates magic bytes, enforces 4 MB production cap & 20-page PDF cap, classifies `doc_type` from content.
- `GET /api/documents` — Lists documents scoped to the caller's organisation.
- `GET /api/documents/{document_id}` — Returns document metadata and ordered `pages[]`.
- `PATCH /api/documents/{document_id}` — Updates `doc_type` (`po`/`invoice`/`contract`/`unknown`) and/or `paired_po_document_id` (org-scoped).
- `DELETE /api/documents/{document_id}` — Deletes DB record (cascades pages & invoice record), deletes stored object, and appends a `delete` audit event.
- `GET /api/documents/{document_id}/extract` — Template-first parsing with optional LLM fallback and grounding verification.
- `POST /api/documents/{document_id}/ai-check` — Two-pass AI reading accuracy verification (`matched`, `needs_review`, `not_found`).

### Vendors & Invoice Audit Endpoints
- `GET /api/vendors` — Groups the signed-in organisation's invoices by supplier GSTIN using `Decimal` math, returning totals, flagged counts, unit-price history, and price-increase alerts.
- `GET /api/audit/matches` — Returns PO candidates and invoice-to-PO match status (`matched`, `ambiguous`, `unmatched`).
- `POST /api/audit/demo-pair` — Generates or reuses synthetic PO & Invoice pair and runs real checks.
- `POST /api/audit/run` — Runs deterministic `Decimal` checks (line totals, subtotal, GST regime with state names/codes + unreadable PoS warning, mixed per-line GST rates, separate CGST/SGST rounding, whole-rupee round-off `low` ≤ ₹0.50, grand total, PO grand total, 1-to-1 repeated items, GSTIN mod-36, DB duplicate check). Ignores client-supplied `existing_invoices` and verifies submitted document IDs belong to the org.
- `POST /api/audit/draft-email` — Builds an editable template vendor discrepancy email (never sends).

### Contract Review Endpoints
- `POST /api/contracts/demo` — Generates or reuses and reviews the 2-page synthetic vendor agreement.
- `POST /api/contracts/{document_id}/review` — 9-category rules, optional LLM enhancement with quote verification and overlap deduplication, legal-language sanitization, and BM25 checklist retrieval.
- `POST /api/contracts/{document_id}/decision` — Persists `accepted` or `dismissed` decision for a contract finding in `contract_finding_decisions`.

### Reports, Audit Log, Demo & Settings Endpoints
- `POST /api/reports/export-pdf` — Generates a downloadable Unicode PDF report on the server (renders `₹`, wraps text, groups by document, separates passed checks, includes saved decisions).
- `GET /api/audit-log` — Lists recent metadata-only events (server-side writes only; public `POST /api/audit-log` was removed).
- `GET /api/audit-log/verify` — Verifies the sequential SHA-256 hash chain for the caller's organisation.
- `POST /api/demo/load` — Seeds or reuses synthetic demo bundle and runs the real pipeline.
- `GET /api/settings/org` — Returns organisation profile, members, and (admin-only, non-demo) invite code.
- `DELETE /api/settings/org/data` — Admin-only deletion of organisation documents (blocked with `403` in demo mode; preserves audit log chain and appends a deletion event).

---

## 4. Standard Error Codes

| Status | Meaning | Common Cause |
| --- | --- | --- |
| `400` | Bad Request | Empty file, invalid magic bytes, spoofed extension, old `.doc`, corrupted/encrypted PDF, >20 pages |
| `401` | Unauthorized | Missing/expired session cookie, invalid credentials, failed Google token verification |
| `403` | Forbidden | Missing/invalid `X-CSRF-Token`, non-admin calling admin route, or restricted action in demo mode |
| `404` | Not Found | Document/resource missing, invalid invite code, or belongs to another organisation |
| `409` | Conflict | Registering with an existing email, or Google sign-in matching an existing password account by email |
| `413` | Payload Too Large | Upload exceeds 4 MB in production |
| `422` | Unprocessable Content | Scanned/image PDF without `LLM_API_KEY`, or vision returned empty text |
| `429` | Too Many Requests | Auth or invite-code rate limit exceeded (`Retry-After` header included) |

---

## 5. Testing & CI Verification

Automated via GitHub Actions (`.github/workflows/ci.yml`):

```powershell
# Backend full suite (127 tests)
cd backend
.\.venv\Scripts\python.exe -m pytest -v

# Single test module
.\.venv\Scripts\python.exe -m pytest tests/test_audit_and_auth_hardening.py -v

# Frontend production build (compile, lint, type-check)
cd frontend
npm run build
```
