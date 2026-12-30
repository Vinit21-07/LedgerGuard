# PayParakh

**Deterministic Contract & Invoice Risk-Screening Platform for Indian MSMEs**

**Live Website:** https://pay-parakh.vercel.app  
**Live Backend API:** https://pay-parakh-api.vercel.app  
**API Health Check:** https://pay-parakh-api.vercel.app/api/health  
**Interactive API Docs:** https://pay-parakh-api.vercel.app/docs

PayParakh helps Indian Micro, Small, and Medium Enterprises (MSMEs) catch billing errors, purchase-order discrepancies, GST format anomalies, vendor price hikes, and risky contract clauses **before** approving payment or signing an agreement. Every monetary calculation runs in fixed-point Python `Decimal` code — language models never calculate or approve totals.

> **Important Disclaimer:** PayParakh is an independent software prototype. It is **not** a government service, is **not** affiliated with GSTN, and does **not** provide legal or tax advice. GSTIN validation checks format and mod-36 checksum only (not government portal verification). Every contract flag indicates **"review required"**, never a legal conclusion.

---

## Table of Contents

1. [Live Deployment](#live-deployment)
2. [Problem Statement & Pain Points](#problem-statement--pain-points)
3. [Core Engineering Principles](#core-engineering-principles)
4. [Key Capabilities](#key-capabilities)
5. [Full Tech Stack](#full-tech-stack)
6. [End-to-End Workflows](#end-to-end-workflows)
7. [System Architecture](#system-architecture)
8. [Security & Data Integrity](#security--data-integrity)
9. [Project Structure](#project-structure)
10. [Environment Variables](#environment-variables)
11. [Supabase Migrations](#supabase-migrations)
12. [API Surface Overview](#api-surface-overview)
13. [Testing & CI Verification](#testing--ci-verification)
14. [Real vs. Synthetic (Demo) Data](#real-vs-synthetic-demo-data)
15. [Known Limitations](#known-limitations)
16. [Documentation Index](#documentation-index)

---

## Live Deployment

| Service | Production URL | Stack |
| --- | --- | --- |
| **Frontend Web App** | https://pay-parakh.vercel.app | Next.js 15 (App Router) on Vercel |
| **Backend REST API** | https://pay-parakh-api.vercel.app | FastAPI (`@vercel/python`) on Vercel |
| **Database** | Managed Supabase PostgreSQL | SQLAlchemy 2 + `NullPool` + RLS |
| **File Storage** | Private Supabase Storage bucket | Server-only `service_role` access |

The frontend proxies `/api/*` requests to `https://pay-parakh-api.vercel.app` so session and CSRF cookies stay first-party (`Secure`, `SameSite=Lax`, `HttpOnly` on the session cookie).

---

## Problem Statement & Pain Points

| Pain Point | Business Impact | How PayParakh Addresses It |
| --- | --- | --- |
| **Silent invoice arithmetic errors** | Overpayments from wrong line totals, subtotals, tax splits, or printed grand totals. | Fixed-point `Decimal` checks verify line totals, subtotal, CGST/SGST vs IGST regime (supporting state names & codes), mixed per-line GST rates, separate CGST/SGST rounding, whole-rupee round-off (`low` ≤ ₹0.50), and grand total. |
| **Purchase order vs. invoice drift** | Unapproved unit price hikes, quantity over-billing, or overwritten repeated line items. | Content-based document classification, explicit PO pairing (PO ref → supplier GSTIN → manual selection), 1-to-1 repeated line-item matching, and fuzzy matching with user approval. |
| **Vendor price creep** | Suppliers quietly increase unit prices invoice over invoice. | **Vendors** view groups invoices by supplier GSTIN, tracks unit-price timelines, and alerts on increases compared to each vendor's previous invoice. |
| **Duplicate invoices & GSTIN typos** | Double payments and compliance rework. | Server-side DB duplicate check (ignores client-supplied lists) + weighted mod-36 GSTIN checksum validation (format check only). |
| **Hidden risk clauses in vendor contracts** | Auto-renewals, long notice periods, unilateral price hikes, late fees, and uncapped indemnities. | 9-category rule engine + optional LLM enhancement with quote-deduplication merging, verbatim quote verification, legal-language sanitization, and pure-Python BM25 checklist RAG. |
| **AI hallucination & prompt injection** | Fabricated numbers or manipulated outputs from untrusted documents. | Template-first parsing, **AI Document Check** (reading accuracy verification), untrusted-data delimiters, and confirmation gates before checks run. |
| **Audit gaps** | No proof of who verified, accepted, dismissed, or exported findings. | Race-free SHA-256 hash-chained metadata audit log (PG advisory lock / SQLite mutex) preserved even if organisation documents are deleted. |

---

## Core Engineering Principles

1. **No fake features or hardcoded results.** Every metric, chart, vendor timeline, and finding is computed from documents stored in the signed-in organisation's database. Demo data is explicitly labelled `SYNTHETIC` / `Demo data`.
2. **`Decimal` for all money.** Binary floating point is prohibited for currency or quantity math. Language models never calculate or approve totals.
3. **Treat document text as untrusted data.** All extracted text is wrapped in delimiters, rendered as plain text (never `dangerouslySetInnerHTML`), and checked by quote/grounding verifiers.
4. **Strict server-side tenant isolation.** Every query, file read, export, and audit event is scoped strictly to `auth.organization.id` from the HTTP-only session cookie.
5. **Secrets stay out of git.** Only `.env.example` templates are committed.

---

## Key Capabilities

- **Public Landing Page (`/`)**: Dark navy hero with lazy-loaded interactive `react-three-fiber` 3D document-scanning scene, MSME-focused copy, direct **Try demo** (`/app?demo=1`) and **Sign in** links, reconciled `₹` preview table, security posture, storage/AI disclosures, and honest limitations.
- **Enterprise Portal (`/app`)** — responsive across desktop and 390px mobile (collapsible sidebar drawer, stacked cards, scrollable tables):
  - **Authentication & Multi-Tenancy**: Email/password sign-up & login (`scrypt` + random salt), **Sign in with Google** (backend ID-token verification using `google_sub` — never auto-links to existing password accounts by email alone), database-backed per-IP rate limiting (Vercel proxy-header aware), invite-code join/rotation, and isolated temporary per-session **Demo Account** (invite codes and destructive deletes disabled in demo mode).
  - **New Check (3-Step Flow)**: Upload PO, upload invoice (PDF or photo with browser compression to fit 4 MB), confirm extracted fields, and get a clear recommendation verdict (`HOLD`, `REVIEW`, `LOOKS OK`) with top 3 reasons, **Draft vendor email**, and **Download report**.
  - **Overview**: Welcome screen with 2 choices (**Check an invoice** / **Review a contract**), hold KPIs in Indian currency format (`₹36,850.00`), Recharts charts, **Needs Attention** & **Recent Documents** tables, loading skeletons, first-run checklist, and synthetic sample downloads.
  - **Invoice Audit**: Side-by-side PO vs. invoice comparison, inline editing (description, qty, unit price, optional per-line GST %) with instant `Decimal`-matched preview, **Enter invoice manually** mode, explicit PO pairing picker, **English / Hinglish** explanation toggle (fixed templates, no AI), passed-checks separation, template vendor email draft, and server-built PDF report export.
  - **Contract Review**: Split-view page text with `<mark>` quote highlighting, deduplicated rule + LLM clause findings, **BM25 Checklist Reference**, persisted **Accept / Dismiss** decisions, **English / Hinglish** explanations, and PDF export.
  - **Vendors**: Grouped by supplier GSTIN with invoice counts, total billed, flagged count, unit-price history timelines, and price-increase alerts.
  - **Documents**: Unified drag-and-drop upload for **PDF, JPG, PNG, WEBP, and DOCX** (rejects old `.doc` files, validates magic bytes, 4 MB cap in production, client-side photo compression), editable document type selector, page viewer, and **AI Document Check** panel.
  - **Reports**: Consolidated non-info findings with category/severity filters, separate **Passed Checks** section, and server-built Unicode PDF report export (renders `₹`, grouped by document, includes saved decisions).
  - **Audit Log**: Server-side-only metadata event stream with SHA-256 hash-chain **`Verify integrity`** check.
  - **Settings**: Organisation profile, member list, admin-only invite code copy/rotation, and admin-only **`Delete all my data`** (blocked in demo mode; preserves audit history and appends a deletion event).

---

## Full Tech Stack

| Layer | Technology | Purpose |
| --- | --- | --- |
| **Frontend** | Next.js 15 (App Router), TypeScript 5, Tailwind CSS 3 | Landing page (`/`) and responsive portal (`/app`) |
| **UI & Charts** | Lucide React, Recharts, Framer Motion, Three.js / R3F | Icons, live charts, scroll animations, lazy 3D hero |
| **Backend** | FastAPI, Pydantic v2, pydantic-settings | Typed REST API with strict `Decimal` schemas |
| **ORM & DB** | SQLAlchemy 2, Supabase PostgreSQL (`NullPool`) | Multi-tenant persistence with RLS, FKs, indexes (SQLite for dev/tests) |
| **Storage** | Private Supabase Storage | UUID-keyed document storage (local disk fallback for dev/tests) |
| **Parsing & PDF** | PyMuPDF (`pymupdf`), `python-docx` / XML | PDF/DOCX extraction, Unicode PDF report generation (Noto Sans) |
| **Auth & Security** | Python `hashlib.scrypt`, `hmac`, `secrets`, `ipaddress`, HTTPX | Password hashing, CSRF, DB rate limiting, Google verification, audit chain |
| **CI & Testing** | GitHub Actions, Pytest (`127` tests), `next build` | Automated backend tests and frontend production build |

---

## End-to-End Workflows

### 1. Invoice vs. PO Screening
```text
Upload PO & Invoice (PDF / JPG / PNG / WEBP / DOCX, <= 4 MB) or Manual Entry
  → Real content (magic-byte) validation + client-side photo compression
  → Server-side extraction (PyMuPDF / DOCX reader / optional Vision LLM)
  → Content-based doc_type classification + PO pairing (PO ref → GSTIN → manual pick)
  → Template-first field parsing (+ optional LLM fallback & AI Document Check)
  → User confirms/edits fields (description, qty, unit price, optional per-line GST %)
  → Decimal checks: line totals, subtotal, GST regime (code/name + unreadable warning),
    mixed per-line rates, separate CGST/SGST rounding, round-off (low <= ₹0.50),
    grand total, PO grand total, 1-to-1 repeated items, GSTIN mod-36, DB duplicate check
  → Verdict (HOLD / REVIEW / LOOKS OK) → EN/Hinglish explanation
  → Draft template email → Server-built Unicode PDF report
```

### 2. Vendor Contract Clause Review
```text
Upload Vendor Agreement
  → Page-by-page text extraction (untrusted-data isolation)
  → 9-category keyword rule engine + optional LLM clause enhancement
  → Whitespace-normalized verbatim quote verifier (unverified LLM quotes discarded)
  → Deduplication merge (same clause type + page + overlapping quote → keep higher severity)
  → Legal-language sanitizer ("illegal"/"unenforceable" → "review required")
  → Pure-Python BM25 retrieval against clause_checklist.json
  → Persist Accept/Dismiss decisions → Server-built PDF report
```

### 3. Tamper-Evident Audit Trail
```text
Server-side action (upload, analysis, correction, accept, dismiss, export, delete)
  → Acquire lock (PostgreSQL pg_advisory_xact_lock per workspace / SQLite mutex)
  → Read last event's entry_hash (or genesis "0" * 64)
  → Compute entry_hash = SHA-256(canonical_json + prev_hash)
  → Commit metadata-only event (never raw document text)
  → Audit history stays intact even when organisation documents are deleted
```

---

## System Architecture

```mermaid
flowchart LR
  subgraph Client["Frontend — Vercel (https://pay-parakh.vercel.app)"]
    LP["/ (Landing Page)\n3D Hero + Reconciled ₹ Preview"]
    AUTH["/app (Auth Screen)\nEmail/Pass · Google GIS · Isolated Demo"]
    UI["/app (Portal)\nNew Check · Overview · Invoice Audit · Contract Review\nVendors · Documents · Reports · Audit Log · Settings"]
  end

  subgraph API["Backend — Vercel (https://pay-parakh-api.vercel.app)"]
    SEC["Security Layer\nscrypt · HttpOnly Cookie · Double-Submit CSRF\nDB Rate Limiter (Vercel IP Headers) · Org Scoping"]
    ING["Ingestion & Pairing\nMagic-byte · 4 MB cap · PDF/Image/DOCX\ndoc_classifier · PO Pairing"]
    AUD["Invoice & Vendor Engine\nDecimal Math · Mixed GST · Rounding\n1-to-1 Match · Vendors Price Alerts"]
    CON["Contract & AI Engine\n9 Rules · LLM Merge · Quote Verifier\nBM25 RAG · AI Document Check"]
    REP["Reports & Audit Chain\nServer-built Unicode PDF · Email Draft\nPG Advisory-Locked SHA-256 Chain"]
  end

  DB[("Supabase PostgreSQL\nRLS · NullPool · Migrations 001–005")]
  ST[("Private Supabase Storage\nRandom UUID Keys")]
  EXT["Optional External Services\nGoogle tokeninfo · LLM / Vision API"]

  LP --> AUTH --> UI
  UI -- "Same-origin /api/* proxy\ncookies + X-CSRF-Token" --> SEC
  SEC --> ING & AUD & CON & REP
  ING --> ST
  ING & AUD & CON & REP --> DB
  SEC -.-> EXT
  ING -.-> EXT
  AUD -.-> EXT
  CON -.-> EXT
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for ER, sequence, and scalability diagrams.

---

## Security & Data Integrity

| Control | Implementation |
| --- | --- |
| **Password Hashing** | `hashlib.scrypt` + random 16-byte salt; constant-time `hmac.compare_digest` |
| **Session & CSRF** | Server-side `user_sessions` + `HttpOnly`, `Secure`, `SameSite=Lax` cookie (`lg_session`) + double-submit `X-CSRF-Token` (`lg_csrf`) |
| **Google Sign-In** | Backend verifies token signature, `aud`, `iss`, `exp`, `email_verified`; matches `google_sub` and returns `409` instead of auto-linking an existing password account by email |
| **Rate Limiting** | DB-backed `auth_rate_limits` sliding window; safe client IP extraction from Vercel `X-Forwarded-For` / `X-Real-IP`; dedicated per-IP bucket for invite-code guesses |
| **CORS** | Explicit `CORS_ORIGINS` (no `*` in prod), credentials enabled, allows `GET, POST, PATCH, DELETE, OPTIONS` |
| **Demo Isolation** | Separate temporary org per demo session, synthetic data only, invite codes and `DELETE /api/settings/org/data` disabled, automatic expiry cleanup |
| **Upload Hardening** | Magic-byte checks for PDF, JPG, PNG, WEBP, DOCX; rejects old `.doc` and spoofed extensions; 4 MB cap in production; 20-page PDF cap; UUID keys |
| **Prompt-Injection Defense** | `<UNTRUSTED_DOCUMENT>` delimiters, plain-text React rendering, verbatim quote verification, ungrounded-field warnings |
| **Audit Chain** | Metadata only, race-free SHA-256 chain (PG advisory lock / SQLite mutex), public write route removed, preserved across data deletion |

See [SECURITY.md](SECURITY.md) for the full threat model and checklist.

---

## Project Structure

```text
PayParakh/
├── .github/workflows/ci.yml      # GitHub Actions: pytest + next build
├── README.md
├── ARCHITECTURE.md
├── DOCUMENTATION.md
├── ENGINEERING.md
├── ROADMAP.md
├── SECURITY.md
├── docs/DEPLOY.md                # Vercel + Supabase deployment guide
├── backend/
│   ├── api/index.py              # Vercel Python serverless entrypoint
│   ├── vercel.json
│   ├── requirements.txt
│   ├── migrations/
│   │   ├── 001_initial_schema.sql
│   │   ├── 002_private_storage_bucket.sql
│   │   ├── 003_document_type_and_po_pairing.sql
│   │   ├── 004_contract_decisions.sql
│   │   └── 005_user_google_sub.sql
│   ├── app/
│   │   ├── main.py               # FastAPI routes, CORS, CSRF, rate limit, advisory-locked log
│   │   ├── config.py             # Pydantic settings (strict prod checks)
│   │   ├── database.py           # SQLAlchemy engine (NullPool on Postgres)
│   │   ├── models.py             # ORM models incl. google_sub, doc_type, paired_po, decisions
│   │   ├── schemas.py            # Document & health schemas
│   │   ├── auth.py               # scrypt, sessions, cookies, CSRF, ephemeral demo orgs
│   │   ├── google_auth.py        # Google token verification + DbRateLimiter
│   │   ├── storage_service.py    # Supabase private storage / local dev backend
│   │   ├── pdf_service.py        # Magic-byte validation, PDF/DOCX/image extraction
│   │   ├── doc_classifier.py     # Content-based doc_type + PO pairing logic
│   │   ├── vision_extract.py     # Optional vision OCR adapter
│   │   ├── gstin.py              # GSTIN mod-36 + state name/code map
│   │   ├── audit_schemas.py      # Decimal PO/Invoice/Comparison/Finding schemas
│   │   ├── audit_parser.py       # Deterministic template parser (incl. optional GST % column)
│   │   ├── llm_extract.py        # Optional LLM extraction fallback + grounding check
│   │   ├── ai_doc_check.py       # Two-pass AI reading accuracy verification
│   │   ├── audit_checks.py       # Decimal checks, mixed GST, rounding, 1-to-1 line matching
│   │   ├── vendors_service.py    # GSTIN-grouped vendors + price-increase alerts
│   │   ├── contract_schemas.py   # Contract review Pydantic models
│   │   ├── contract_review.py    # 9 rules, merge dedupe, quote verifier, sanitizer
│   │   ├── contract_llm.py       # Optional LLM contract enhancement
│   │   ├── clause_checklist.json # MSME clause reference checklist
│   │   ├── clause_rag.py         # Pure-Python BM25 retrieval
│   │   ├── audit_chain.py        # SHA-256 hash chain helpers
│   │   ├── report_service.py     # Server-built Unicode PDF report + email template
│   │   └── synthetic_*.py        # Synthetic PO, invoice, alt layouts, contract generators
│   └── tests/                    # 127 automated pytest cases
└── frontend/
    ├── vercel.json
    ├── next.config.mjs           # /api/* proxy rewrite to backend
    ├── package.json
    └── src/
        ├── app/
        │   ├── icon.svg
        │   ├── globals.css
        │   ├── layout.tsx
        │   ├── page.tsx          # Public landing page (/)
        │   └── app/page.tsx      # Authenticated portal (/app)
        ├── lib/
        │   ├── api.ts            # Typed API client with cookies & X-CSRF-Token
        │   ├── decimalPreview.ts # Instant Decimal-matched preview calculations
        │   ├── explanations.ts   # Fixed English / Hinglish templates (no AI)
        │   ├── format.ts         # Indian currency formatting (₹36,850.00)
        │   └── imageCompress.ts  # Browser-side photo compression to fit 4 MB
        └── components/
            ├── Logo.tsx, Sidebar.tsx, TopBar.tsx, AuthScreen.tsx
            ├── NewCheckView.tsx, OverviewView.tsx, AuditPanel.tsx
            ├── ManualInvoiceEntry.tsx, ContractReviewPanel.tsx
            ├── VendorsView.tsx, DocumentsView.tsx, AiDocumentCheckPanel.tsx
            ├── ReportsView.tsx, AuditLogView.tsx, SettingsView.tsx
            ├── LanguageToggle.tsx, SeverityBadge.tsx, ConfirmDeleteDialog.tsx
            └── landing/ (HeroScene3D.tsx, HeroFallbackIllustration.tsx)
```

---

## Environment Variables

### Backend Vercel Project (`Root Directory: backend`)
| Variable | Required | Description |
| --- | --- | --- |
| `ENVIRONMENT` | Yes | `production` (enforces Supabase-only, 4 MB cap, `Secure` cookies, no `*` CORS) |
| `DATABASE_URL` | Yes | Supabase PostgreSQL Session Pooler URL (port `5432`) |
| `STORAGE_BACKEND` | Yes | `supabase` |
| `SUPABASE_URL` | Yes | Supabase project URL |
| `SUPABASE_SERVICE_ROLE_KEY` | Yes | Server-only secret key (never expose to frontend) |
| `SUPABASE_STORAGE_BUCKET` | Yes | Private storage bucket name |
| `CORS_ORIGINS` | Yes | `https://pay-parakh.vercel.app` (no trailing slash, no `*`) |
| `MAX_UPLOAD_BYTES` | No | Capped automatically to `4194304` (4 MB) in production |
| `MAX_PDF_PAGES` | No | Default `20` |
| `LLM_API_KEY` | No | Optional key for vision OCR, LLM fallback, contract AI, and AI Document Check |
| `LLM_BASE_URL` | No | OpenAI-compatible base URL |
| `LLM_MODEL` | No | Model identifier |
| `GOOGLE_CLIENT_ID` | No | Google OAuth 2.0 Web Client ID for backend ID-token verification |

### Frontend Vercel Project (`Root Directory: frontend`)
| Variable | Required | Description |
| --- | --- | --- |
| `BACKEND_API_URL` | Yes | `https://pay-parakh-api.vercel.app` (used by `next.config.mjs` rewrite proxy) |
| `NEXT_PUBLIC_API_BASE_URL` | No | Leave empty in production so browser calls stay same-origin `/api/*` |
| `NEXT_PUBLIC_GOOGLE_CLIENT_ID` | No | Same Web Client ID as backend `GOOGLE_CLIENT_ID` |

---

## Supabase Migrations

Run in order in the Supabase SQL Editor (all idempotent):

1. `backend/migrations/001_initial_schema.sql` — Core tables, FKs, indexes, RLS, privilege revocation.
2. `backend/migrations/002_private_storage_bucket.sql` — Private storage bucket (`public = FALSE`).
3. `backend/migrations/003_document_type_and_po_pairing.sql` — `documents.doc_type`, `documents.paired_po_document_id`, and indexes.
4. `backend/migrations/004_contract_decisions.sql` — `contract_finding_decisions` table with unique key, index, and RLS.
5. `backend/migrations/005_user_google_sub.sql` — Nullable `users.google_sub` + partial unique index for safe Google sign-in.

---

## API Surface Overview

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/health` | Public | Service status & upload limits |
| `GET` | `/api/samples/{po\|invoice\|contract}` | Public | Download labelled synthetic sample PDFs |
| `POST` | `/api/auth/register` | Public | Create org (`admin`) or join by invite code (`member`, per-IP rate limited) |
| `POST` | `/api/auth/login` | Public | Email/password login (DB rate limited, HttpOnly cookie) |
| `POST` | `/api/auth/google` | Public | Google GIS login (`google_sub`, `409` on existing password email) |
| `POST` | `/api/auth/demo` | Public | Isolated ephemeral demo workspace (rate limited) |
| `POST` | `/api/auth/logout` | Session + CSRF | Deletes server session & clears cookies |
| `GET` | `/api/auth/me` | Session | Current user, role, and organisation |
| `POST` | `/api/auth/invite/rotate` | Admin + CSRF | Rotates invite code (disabled in demo mode) |
| `POST` | `/api/documents/upload` | Session + CSRF | Upload PDF, JPG, PNG, WEBP, or DOCX (≤ 4 MB prod) |
| `GET` | `/api/documents` | Session | List organisation documents |
| `GET` | `/api/documents/{id}` | Session | Document metadata & extracted pages |
| `PATCH` | `/api/documents/{id}` | Session + CSRF | Update `doc_type` or `paired_po_document_id` |
| `DELETE` | `/api/documents/{id}` | Session + CSRF | Delete document, stored file, and pages |
| `GET` | `/api/documents/{id}/extract` | Session | Template-first extraction (+ optional LLM fallback) |
| `POST` | `/api/documents/{id}/ai-check` | Session + CSRF | Two-pass AI reading accuracy verification |
| `GET` | `/api/vendors` | Session | Vendors grouped by GSTIN with unit-price increase alerts |
| `GET` | `/api/audit/matches` | Session | Invoice-to-PO pairing candidates |
| `POST` | `/api/audit/demo-pair` | Session + CSRF | Generate/reuse & audit synthetic PO + Invoice pair |
| `POST` | `/api/audit/run` | Session + CSRF | Run `Decimal` audit (ignores client `existing_invoices`) |
| `POST` | `/api/audit/draft-email` | Session + CSRF | Generate editable template vendor email |
| `POST` | `/api/contracts/demo` | Session + CSRF | Generate/reuse & review synthetic vendor agreement |
| `POST` | `/api/contracts/{id}/review` | Session + CSRF | Contract clause review + dedupe + BM25 RAG |
| `POST` | `/api/contracts/{id}/decision` | Session + CSRF | Persist finding `accepted` / `dismissed` decision |
| `POST` | `/api/reports/export-pdf` | Session + CSRF | Server-built Unicode PDF review report |
| `GET` | `/api/audit-log` | Session | Metadata-only audit log (server-side writes only) |
| `GET` | `/api/audit-log/verify` | Session | Verify SHA-256 hash chain integrity |
| `POST` | `/api/demo/load` | Session + CSRF | Load/reuse synthetic demo bundle |
| `GET` | `/api/settings/org` | Session | Organisation profile, members, admin invite code |
| `DELETE` | `/api/settings/org/data` | Admin + CSRF | Delete org documents (disabled in demo mode; preserves audit chain) |

---

## Testing & CI Verification

GitHub Actions (`.github/workflows/ci.yml`) runs on every push and pull request to `main`:
- **Backend job:** `pytest -v` (`STORAGE_BACKEND=local`, `ENVIRONMENT=development`) — **127 passing tests**.
- **Frontend job:** `npm ci && npm run build` — compile, lint, and strict TypeScript type-check.

```powershell
# Backend
cd backend
.\.venv\Scripts\python.exe -m pytest -q

# Frontend
cd frontend
npm run build
```

---

## Real vs. Synthetic (Demo) Data

- **Real:** Auth, `scrypt` hashing, CSRF, DB rate limiting, `google_sub` protection, org isolation, ephemeral demo orgs, magic-byte validation, PDF/DOCX/image extraction, `Decimal` checks, mixed GST & rounding, PO pairing, vendor price tracking, contract rule/LLM dedupe, BM25 RAG, AI Document Check, advisory-locked hash chain, Unicode PDF export, and template email drafting.
- **Synthetic (`SYNTHETIC` / `Demo data`):** Demo PO, Invoice, Vendor Agreement PDFs, and 3 non-template invoice layouts (`synthetic_invoices_alt.py`).

---

## Known Limitations

- **No government GST portal verification or ITC eligibility determination.**
- **Not legal or tax advice** — all flags mean `review required`.
- **Optional external AI:** Vision OCR, non-template LLM extraction fallback, LLM contract enhancement, and AI Document Check require `LLM_API_KEY`.
- **Upload cap:** 4 MB maximum in Vercel production (below the 4.5 MB serverless body limit).
- **Email drafting only:** Never sends emails automatically.
- **Demo workspaces:** Temporary, isolated per session, and cleaned up automatically.

---

## Documentation Index

- **[ARCHITECTURE.md](ARCHITECTURE.md)** — Component, ER, sequence, and deployment diagrams
- **[SECURITY.md](SECURITY.md)** — Threat model, controls, untrusted-data policy, and hardening checklist
- **[DOCUMENTATION.md](DOCUMENTATION.md)** — API reference, env vars, migrations, and error codes
- **[ROADMAP.md](ROADMAP.md)** — Completed milestones and future roadmap
- **[ENGINEERING.md](ENGINEERING.md)** — Computer science concept → implementing file map
- **[docs/DEPLOY.md](docs/DEPLOY.md)** — Vercel + Supabase deployment guide
