# LedgerGuard — Technical Documentation

## 1. Local Setup Guide

### Backend Setup
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --host 127.0.0.1 --port 8010
```

### Frontend Setup
```powershell
cd frontend
Copy-Item .env.example .env.local
npm install
npm run dev
```

Verify both services:
- `GET http://localhost:8010/api/health` → `{"status": "ok", ...}`
- `http://localhost:3000/` → Landing page
- `http://localhost:3000/app` → Authentication & workspace portal

---

## 2. Configuration Reference

### Backend (`backend/.env`)
- `DATABASE_URL` — SQLAlchemy connection string (default `sqlite:///./ledgerguard.db`).
- `UPLOAD_DIR` — Local path for UUID-named uploaded files (default `./uploads`).
- `DEMO_WORKSPACE_ID` — Server-side ID for the one-click demo organisation (default `demo-workspace`).
- `CORS_ORIGINS` — Comma-separated allowed browser origins (default `http://localhost:3000,http://127.0.0.1:3000`).
- `MAX_UPLOAD_BYTES` — Maximum upload size in bytes (default `10485760` = 10 MB).
- `MAX_PDF_PAGES` — Maximum allowed PDF pages (default `20`).
- `LLM_API_KEY` — Optional bearer key for OpenAI-compatible LLM/vision fallback. Leave empty to run deterministic rules only.
- `LLM_BASE_URL` — OpenAI-compatible endpoint base URL (e.g., `https://generativelanguage.googleapis.com/v1beta/openai` for Gemini).
- `LLM_MODEL` — Model name (e.g., `gemini-3.8-flash` or `gpt-4o-mini`).
- `GOOGLE_CLIENT_ID` — Google Cloud OAuth 2.0 Web Client ID for backend ID-token verification.

### Frontend (`frontend/.env.local`)
- `NEXT_PUBLIC_API_BASE_URL` — Backend base URL (`http://localhost:8010`).
- `NEXT_PUBLIC_GOOGLE_CLIENT_ID` — Matching Google OAuth 2.0 Web Client ID.

---

## 3. REST API Reference

All mutation endpoints (`POST`, `DELETE`) require the `X-CSRF-Token` header matching the `lg_csrf` cookie once a session cookie (`lg_session`) is active.

### Public Endpoints
- `GET /api/health` — Returns service health, workspace mode, and upload limits.
- `GET /api/samples/{sample_type}` — Streams synthetic PDF attachment for `po`, `invoice`, or `contract`.

### Authentication Endpoints
- `POST /api/auth/register` — Creates an organisation (`admin`) when `organization_name` is supplied, or joins an existing organisation (`member`) when `invite_code` is supplied.
- `POST /api/auth/login` — Verifies email/password (`scrypt`), enforces rate limit, sets HTTP-only session cookie.
- `POST /api/auth/google` — Verifies Google ID token (`credential`) on the backend, signs in or creates/joins organisation.
- `POST /api/auth/demo` — Signs into the offline demo account (`demo-workspace`).
- `POST /api/auth/logout` — Deletes session record and clears cookies.
- `GET /api/auth/me` — Returns current user, role, organisation name/ID, and (for admins) `invite_code`.
- `POST /api/auth/invite/rotate` — Admin-only rotation of the organisation invite code (`403` for members).

### Documents Endpoints
- `POST /api/documents/upload` — Accepts `multipart/form-data` (`file`) for PDF, PNG, or JPG. Validates signature, size, page count, encryption, and extracts page text.
- `GET /api/documents` — Lists documents scoped to the caller's organisation.
- `GET /api/documents/{document_id}` — Returns document metadata and ordered `pages[]`.
- `DELETE /api/documents/{document_id}` — Deletes DB record (cascades pages & invoice record), removes stored file on disk, and appends a `delete` audit event.
- `GET /api/documents/{document_id}/extract` — Runs template-first parsing with optional LLM fallback and grounding verification.

### Invoice Audit Endpoints
- `POST /api/audit/demo-pair` — Generates and audits the synthetic PO & Invoice pair.
- `POST /api/audit/run` — Runs deterministic checks (`missing_field`, `gstin_valid`/`gstin_invalid`, `line_total_mismatch`, `subtotal_mismatch`, `tax_regime_mismatch`, `tax_mismatch`, `grand_total_mismatch`, `duplicate_invoice`, `po_fuzzy_match_pending`, `po_unmatched_item`, `po_price_variance`, `po_quantity_variance`). Accepts user-edited fields and `approved_fuzzy_matches`.
- `POST /api/audit/draft-email` — Builds an editable template vendor discrepancy email (never sends).

### Contract Review Endpoints
- `POST /api/contracts/demo` — Generates and reviews the 2-page synthetic vendor agreement.
- `POST /api/contracts/{document_id}/review` — Runs 9-category keyword detection, optional LLM enhancement with verbatim quote verification, legal-language sanitization, and BM25 checklist retrieval.

### Reports, Audit Log, Demo & Settings Endpoints
- `POST /api/reports/export-pdf` — Generates a downloadable PDF review report with vector LedgerGuard header, findings, reviewer decisions, and non-advice disclaimer.
- `GET /api/audit-log` — Lists up to 200 recent metadata-only events (newest first).
- `POST /api/audit-log` — Records metadata-only user actions (`correction`, `accept`, `dismiss`, etc.).
- `GET /api/audit-log/verify` — Verifies the sequential SHA-256 hash chain for the caller's organisation.
- `POST /api/demo/load` — Replaces earlier demo documents only (never user uploads) and executes the real upload + analysis pipeline.
- `GET /api/settings/org` — Returns organisation profile, member list, and (admin-only) invite code.
- `DELETE /api/settings/org/data` — Admin-only deletion of all documents, stored files, and prior audit events for the caller's organisation.

---

## 4. Standard Error Codes

| Status | Meaning | Common Cause |
| --- | --- | --- |
| `400` | Bad Request | Empty file, invalid signature, spoofed extension, corrupted/encrypted PDF, >20 pages |
| `401` | Unauthorized | Missing/expired session cookie, invalid credentials, failed Google token verification |
| `403` | Forbidden | Missing/invalid `X-CSRF-Token` header or non-admin invoking admin-only route |
| `404` | Not Found | Document/resource missing or belongs to another organisation |
| `409` | Conflict | Registering with an email that already exists |
| `413` | Payload Too Large | Upload exceeds `MAX_UPLOAD_BYTES` (10 MB) |
| `422` | Unprocessable Content | Scanned/image PDF without `LLM_API_KEY`, or vision returned empty text |
| `429` | Too Many Requests | Auth rate limit exceeded (`Retry-After` header included) |

---

## 5. Testing Commands

```powershell
# Backend full suite (68 tests)
cd backend
.\.venv\Scripts\python.exe -m pytest -v

# Single module
.\.venv\Scripts\python.exe -m pytest tests/test_auth_e2e.py -v

# Frontend production build
cd frontend
npm run build
```

> **Note:** Stop `npm run dev` before running `npm run build` so the build does not overwrite the active `.next/` directory used by the dev server.
