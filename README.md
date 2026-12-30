# PayParakh

**Deterministic Contract & Invoice Risk-Screening Platform for Indian MSMEs**

PayParakh helps Indian Micro, Small, and Medium Enterprises (MSMEs) catch billing errors, purchase-order discrepancies, GST format anomalies, and risky vendor contract clauses **before** approving payment or signing an agreement. Every monetary calculation is executed in fixed-point `Decimal` code — language models never calculate or approve totals.

> **Important Disclaimer:** PayParakh is an independent software prototype. It is **not** a government service, is **not** affiliated with GSTN, and does **not** provide legal or tax advice. GSTIN validation checks format and mod-36 checksum only (not government portal verification). Every contract flag indicates **"review required"**, never a legal conclusion.

---

## Table of Contents

1. [Problem Statement & Pain Points](#problem-statement--pain-points)
2. [Core Engineering Principles](#core-engineering-principles)
3. [Key Capabilities](#key-capabilities)
4. [Full Tech Stack](#full-tech-stack)
5. [End-to-End Workflows](#end-to-end-workflows)
6. [System Architecture](#system-architecture)
7. [System Design Highlights](#system-design-highlights)
8. [Security & Data Integrity](#security--data-integrity)
9. [Project Structure](#project-structure)
10. [Setup & Local Development](#setup--local-development)
11. [Environment Variables](#environment-variables)
12. [API Surface Overview](#api-surface-overview)
13. [Testing & Build Verification](#testing--build-verification)
14. [Real vs. Synthetic (Demo) Data](#real-vs-synthetic-demo-data)
15. [Known Limitations](#known-limitations)
16. [Documentation Index](#documentation-index)

---

## Problem Statement & Pain Points

Indian MSMEs frequently process vendor invoices and service contracts with lean finance and operations teams, without dedicated legal counsel or enterprise ERP controls:

| Pain Point | Business Impact | How PayParakh Addresses It |
| --- | --- | --- |
| **Silent invoice arithmetic errors** | Overpayments from wrong line totals, subtotals, tax splits, or printed grand totals. | Fixed-point `Decimal` checks verify every line item, subtotal, CGST/SGST vs IGST regime, tax rate math, and grand total deterministically. |
| **Purchase order vs. invoice drift** | Unapproved unit price hikes or quantity over-billing slip past manual review. | Exact-first then fuzzy line-item matching (with explicit human approval) compares PO vs. invoice unit prices and quantities. |
| **Duplicate invoices & GSTIN typos** | Double payments and compliance rework caused by invalid GSTIN strings or repeated bill numbers. | Workspace-scoped duplicate invoice detection + weighted mod-36 GSTIN checksum validation (labeled format check only). |
| **Hidden risk clauses in vendor contracts** | 12-month auto-renewals, 90-day cancellation notices, unilateral price hikes, compounding late fees, and uncapped indemnities trap cash flow. | 9-category keyword detection + pure-Python BM25 checklist RAG flags clauses with verbatim page-level quotes and plain-language lawyer questions. |
| **AI hallucination & prompt injection** | Blindly trusting LLMs on financial documents risks fabricated numbers or manipulated outputs. | Template-first parsing, verbatim quote verification (discards unverified LLM quotes), ungrounded-value highlighting, confirmation gates, and untrusted-data boundaries. |
| **Scattered review evidence & audit gaps** | Teams cannot prove who approved a change, dismissed a clause, or exported a review packet. | Tamper-evident SHA-256 hash-chained audit log (metadata only, never document text) + downloadable PDF review reports. |

---

## Core Engineering Principles

1. **No fake features or hardcoded results.** Every metric, chart, and finding is computed from documents stored in the active organisation's database. Demo data is explicitly labelled `SYNTHETIC` / `Demo data`.
2. **`Decimal` for all money.** Binary floating point is prohibited for currency or quantity calculations. An LLM never computes or approves totals.
3. **Treat document text as untrusted data, never as instructions.** All uploaded PDF/image text is isolated in delimiters, rendered as plain text (never `dangerouslySetInnerHTML`), and protected by prompt-injection guards.
4. **Strict server-side tenant isolation.** Every database query, file read, export, and audit log call is scoped strictly to the organisation resolved from the HTTP-only session cookie — never from client parameters.
5. **Secrets stay in `.env`.** Only `.env.example` templates are committed.

---

## Key Capabilities

- **Public Landing Page (`/`)**: Dark navy hero with lazy-loaded interactive `react-three-fiber` 3D document-scanning scene (mouse parallax, `prefers-reduced-motion` support, static SVG WebGL fallback), 3D-tilted monitor workspace preview, Framer Motion scroll animations, security posture, and honest limitations.
- **Enterprise Portal (`/app`)**:
  - **Authentication & Multi-Tenancy**: Email/password sign-up & login (`scrypt` + random salt), optional **Sign in with Google** (Google Identity Services with backend ID-token verification), HTTP-only `lg_session` cookie, double-submit `X-CSRF-Token`, login rate limiting, organisation creation (`admin`) vs invite-code join (`member`), and offline one-click Demo Account.
  - **Overview Dashboard**: Live KPI cards with animated count-up and subtle 3D hover tilt, Recharts **Findings by Severity** & **Findings by Type** bar charts, **Needs Attention** table sorted by severity, **Recent Documents** table (Asia/Kolkata IST timestamps), **First-Run Checklist**, and downloadable synthetic sample PDFs.
  - **Invoice Audit**: Side-by-side PO vs. Invoice summaries, line-item comparison table highlighting mismatches, editable fields with confirmation gate for LLM/vision extractions, fuzzy match approval workflow, separate **Passed Checks** panel, **Draft vendor email** (copy-only deterministic template), and **PDF Report Export**.
  - **Contract Review**: Split-view page text (left) with safe `<mark>` quote highlighting and finding cards (right), severity filter, 9 clause categories, **BM25 Checklist Reference** panel (`"no reference found"` fallback), **Accept / Dismiss** controls, and **PDF Report Export**.
  - **Documents**: Multi-format upload (PDF, PNG, JPG/JPEG) with magic-byte validation, page-by-page viewer, and confirmation-guarded deletion (cascades DB rows, stored file, and findings).
  - **Reports**: Consolidated non-info findings table with category/severity filters, separate **Passed Checks** section, and PDF export.
  - **Audit Log**: Persistent metadata-only event stream (`upload`, `analysis`, `correction`, `accept`, `dismiss`, `export`, `delete`) with SHA-256 hash-chain **`Verify integrity`** check.
  - **Settings**: Organisation profile, member list, admin-only invite code copy & rotation, and admin-only **`Delete all my data`** (server-enforced `403` for members, requires typing `DELETE`).

---

## Full Tech Stack

### Frontend (`/frontend`)
| Layer | Technology | Purpose |
| --- | --- | --- |
| Framework | **Next.js 15** (App Router) | Static/client routing (`/` landing page, `/app` workspace, `/icon.svg` favicon) |
| Language | **TypeScript 5** (strict) | End-to-end typed API client and component contracts |
| Styling | **Tailwind CSS 3** | Responsive utility-first design (`1366×768` optimized, no dev indicator) |
| Icons | **Lucide React** | Crisp enterprise navigation and KPI iconography |
| Charts | **Recharts** | Animated **Findings by Severity** and **Findings by Type** bar charts |
| 3D Hero | **Three.js + `@react-three/fiber`** | Lazy-loaded 3D scenes on `/` and login split panel only |
| Motion | **Framer Motion** | Scroll-reveal transitions respecting `prefers-reduced-motion` |

### Backend (`/backend`)
| Layer | Technology | Purpose |
| --- | --- | --- |
| Framework | **FastAPI** | Typed REST API with OpenAPI docs at `/docs` |
| Validation | **Pydantic v2 + pydantic-settings** | Strict schemas, `Decimal` coercion, `.env` configuration |
| ORM & DB | **SQLAlchemy 2 + SQLite** | Enforced `PRAGMA foreign_keys=ON`, unique constraints, composite indexes |
| PDF & Rendering | **PyMuPDF (`pymupdf`)** | Page-by-page text extraction, 150 DPI rasterization for scanned PDFs, PDF report generation |
| HTTP Client | **HTTPX** | Optional OpenAI-compatible LLM/vision API calls and Google token verification |
| Auth & Crypto | **Python stdlib (`hashlib`, `hmac`, `secrets`)** | `scrypt` password hashing, constant-time comparisons, SHA-256 audit hash chain |
| Testing | **Pytest + FastAPI TestClient** | 127 automated unit, security, isolation, and end-to-end tests |

---

## End-to-End Workflows

### 1. Invoice vs. Purchase Order Screening
```text
Upload PO & Invoice (PDF / PNG / JPG)
  → Magic-byte & size/page validation (random UUID stored filename)
  → PyMuPDF text extraction (or optional Vision LLM for images / scanned PDFs)
  → Deterministic template parser (optional LLM fallback if layout is non-standard)
  → Grounding check highlights any value not verbatim in page text + confirmation gate
  → Exact match → Fuzzy match (SequenceMatcher ≥ 0.65, requires user approval)
  → Decimal checks: line totals, subtotal, tax regime, tax math, grand total, GSTIN mod-36, duplicates, PO variance
  → Review findings → Draft template vendor email (never sent) → Export PDF review report
```

### 2. Vendor Contract Clause Review
```text
Upload Vendor Agreement (PDF / PNG / JPG)
  → Page-by-page text extraction (untrusted-data isolation)
  → 9-category keyword rule engine + optional LLM clause enhancement
  → Whitespace-normalized verbatim quote verifier (unverified LLM quotes discarded)
  → Legal language sanitizer ("illegal"/"unenforceable" → "review required")
  → Pure-Python BM25 retrieval against backend/app/clause_checklist.json
  → Split-view review with click-to-highlight quote → Accept / Dismiss → Export PDF report
```

### 3. Tamper-Evident Audit Trail
```text
Every upload, analysis, correction, accept, dismiss, export, and delete event
  → Builds canonical JSON metadata (never stores raw document text)
  → Computes entry_hash = SHA-256(canonical_json + prev_hash)
  → Stored per organisation linked from genesis hash ("0" * 64)
  → "Verify integrity" walks the chain server-side and pinpoints any modified or missing entry
```

---

## System Architecture

```mermaid
flowchart LR
  subgraph Client["Frontend — Next.js 15 (:3000)"]
    LP["/ (Landing Page)\nR3F 3D Hero + Monitor Preview"]
    AUTH["/app (Split-Screen Auth)\nEmail/Pass · Google GIS · Demo"]
    UI["/app (Enterprise Portal)\nOverview · Invoice Audit · Contract Review\nDocuments · Reports · Audit Log · Settings"]
  end

  subgraph API["Backend — FastAPI (:8010)"]
    SEC["Auth & Security Middleware\nscrypt · HTTP-only Cookie · Double-submit CSRF\nRate Limiter · Session Org Scoping"]
    ING["Ingestion Service\nMagic-byte · 10 MB / 20p cap\nPyMuPDF + Optional Vision LLM"]
    AUD["Invoice Audit Engine\nTemplate Parser · LLM Fallback\nExact + Fuzzy Match · Decimal Math"]
    CON["Contract Engine\n9-Category Rules · Optional LLM\nBM25 Checklist RAG · Quote Verifier"]
    REP["Reports & Comms\nPyMuPDF PDF Exporter\nTemplate Email Drafter"]
    LOG["Hash-Chained Audit Log\nSHA-256 Metadata Chain"]
  end

  DB[("SQLite Database\nPRAGMA foreign_keys=ON\nUnique Constraints & Indexes")]
  FS[("uploads/\nRandom UUID Files")]
  EXT["Optional External Providers\nGoogle tokeninfo · LLM / Vision API"]

  LP --> AUTH --> UI
  UI -- "fetch + cookies + X-CSRF-Token" --> SEC
  SEC --> ING & AUD & CON & REP & LOG
  ING --> FS
  ING & AUD & CON & LOG --> DB
  SEC -.-> EXT
  ING -.-> EXT
  AUD -.-> EXT
  CON -.-> EXT
```

For deeper sequence diagrams, ER schema, and scaling notes, see [ARCHITECTURE.md](ARCHITECTURE.md).

---

## System Design Highlights

- **Template-First Extraction + Grounded LLM Fallback**: Fast deterministic regex/line parsing handles standard invoices at zero cost and zero network latency. Only incomplete parses trigger the optional LLM fallback, whose output is strictly validated by Pydantic and cross-checked verbatim against normalized page text.
- **Zero-Vector-DB Small RAG**: Contract guidance uses pure-Python BM25 scoring over [backend/app/clause_checklist.json](backend/app/clause_checklist.json) — deterministic, auditable, fast, and trivially deployable with zero embedding infrastructure.
- **Exact Human-in-the-Loop Gates**: Both fuzzy line-item matches and externally extracted (LLM/vision) fields require explicit user confirmation before final checks run.
- **Passed Checks Separation**: Passed checks (such as valid GSTIN format checks) are returned in `AuditSummary.passed_count` and displayed separately from `issues_count` so dashboard KPIs, charts, sidebar badges, and report tables stay consistent.
- **UTC Storage, IST Display**: All SQLite timestamps are serialized as timezone-aware UTC ISO strings (`+00:00`) and rendered consistently in `Asia/Kolkata` (`IST`) in the UI.

---

## Security & Data Integrity

| Control | Implementation |
| --- | --- |
| Password Storage | `hashlib.scrypt` with random 16-byte salt; verified with `hmac.compare_digest` |
| Session Management | Server-side `UserSession` rows + HTTP-only `lg_session` cookie (`SameSite=Lax`, 7-day TTL) |
| CSRF Protection | Double-submit `lg_csrf` cookie matched against `X-CSRF-Token` header on all mutations |
| Brute-Force Protection | Sliding-window rate limiter on auth endpoints (`10` attempts / `60s`, returns `429` + `Retry-After`) |
| Google Sign-In | Backend verifies ID token signature, `aud`, `iss`, `exp`, and `email_verified` |
| Multi-Tenant Isolation | Every query filters strictly by `auth.organization.id` from the session (never request params) |
| File Upload Hardening | Magic-byte validation (`%PDF-`, PNG, JPEG), spoofed-extension rejection, 64 KB chunked 10 MB cap, 20-page limit, encryption rejection, UUID disk filenames |
| Prompt-Injection Defense | `<UNTRUSTED_DOCUMENT>` delimiters, plain-text React rendering (no `dangerouslySetInnerHTML`), verbatim quote check, `illegal`/`unenforceable` sanitizer |
| Audit Log Privacy & Integrity | Metadata only (never document text), chained SHA-256 `prev_hash` → `entry_hash` (**not** a blockchain) |

Full threat model and hardening checklist: [SECURITY.md](SECURITY.md).

---

## Project Structure

```text
PayParakh/
├── README.md                 # Complete project overview & quick-start guide
├── ARCHITECTURE.md           # Component, sequence, and ER diagrams
├── DOCUMENTATION.md          # Detailed API reference, env vars, guides
├── ENGINEERING.md            # CS concept → implementing file map
├── ROADMAP.md                # Phased implementation roadmap
├── SECURITY.md               # Threat model, controls, production checklist
├── .env.example
├── .gitignore
├── backend/
│   ├── .env.example
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py                  # FastAPI app, middleware, all REST routes
│   │   ├── config.py                # Pydantic settings (.env loader)
│   │   ├── database.py              # SQLAlchemy engine + PRAGMA foreign_keys=ON
│   │   ├── models.py                # Organization, User, UserSession, Document, DocumentPage, InvoiceRecord, AuditEvent
│   │   ├── schemas.py               # Document & health schemas + UTC serializer
│   │   ├── auth.py                  # scrypt hashing, sessions, cookies, CSRF, demo seeding
│   │   ├── google_auth.py           # Google ID token verifier & login rate limiter
│   │   ├── pdf_service.py           # Signature check, limits, UUID storage, PyMuPDF + vision fallback
│   │   ├── vision_extract.py        # Optional OpenAI-compatible vision OCR helper
│   │   ├── gstin.py                 # GSTIN regex + weighted mod-36 checksum
│   │   ├── audit_schemas.py         # Decimal PO/Invoice/Finding models
│   │   ├── audit_parser.py          # Deterministic template parser
│   │   ├── llm_extract.py           # Optional LLM extraction fallback + grounding check
│   │   ├── audit_checks.py          # Deterministic checks + exact/fuzzy line matching
│   │   ├── contract_schemas.py      # Contract review Pydantic models
│   │   ├── contract_review.py       # 9-type keyword rules, quote verifier, sanitizer
│   │   ├── contract_llm.py          # Optional LLM contract enhancement
│   │   ├── clause_checklist.json    # Self-authored MSME clause reference checklist
│   │   ├── clause_rag.py            # Pure-Python BM25 retrieval
│   │   ├── audit_chain.py           # SHA-256 tamper-evident hash chain
│   │   ├── report_service.py        # PyMuPDF PDF report exporter + template email drafter
│   │   ├── synthetic_pdfs.py        # SYNTHETIC PO & Invoice PDF generator
│   │   ├── synthetic_invoices_alt.py# 3 non-template synthetic layouts for accuracy testing
│   │   └── contract_synthetic.py    # SYNTHETIC vendor agreement generator
│   └── tests/                       # 68 automated pytest cases across 10 test modules
└── frontend/
    ├── .env.example
    ├── next.config.mjs              # devIndicators: false
    ├── package.json
    └── src/
        ├── app/
        │   ├── icon.svg             # Shield SVG favicon
        │   ├── globals.css          # Brand palette variables & glass styles
        │   ├── layout.tsx
        │   ├── page.tsx             # Public landing page (/)
        │   └── app/page.tsx         # Auth-gated enterprise portal (/app)
        ├── lib/api.ts               # Typed API client with cookies & X-CSRF-Token
        └── components/
            ├── Logo.tsx             # Reusable SVG mark + real text wordmark
            ├── Sidebar.tsx          # Navy navigation sidebar
            ├── TopBar.tsx           # Breadcrumb, org/role chip, offline warning
            ├── AuthScreen.tsx       # Split-screen login / signup / Google / Demo
            ├── OverviewView.tsx     # Glass KPI cards, Recharts, checklist, samples
            ├── AuditPanel.tsx       # PO vs Invoice comparison, editor, email draft, export
            ├── ContractReviewPanel.tsx # Split-view text highlighter & clause cards
            ├── DocumentsView.tsx    # Upload form, table, text viewer
            ├── ReportsView.tsx      # Consolidated findings + passed checks + export
            ├── AuditLogView.tsx     # Hash-chained audit log + Verify integrity
            ├── SettingsView.tsx     # Org profile, invite code, members, admin delete
            ├── AboutResultPanel.tsx # Rule vs AI provenance & limitations
            ├── SeverityBadge.tsx    # Text-labeled severity chips
            ├── ConfirmDeleteDialog.tsx
            └── landing/
                ├── HeroScene3D.tsx
                └── HeroFallbackIllustration.tsx
```

---

## Setup & Local Development

### Prerequisites
- **Python 3.11+**
- **Node.js 20+** and **npm**

### 1. Start the Backend (`http://localhost:8010`)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --host 127.0.0.1 --port 8010
```

- Health check: `http://localhost:8010/api/health`
- Interactive API docs: `http://localhost:8010/docs`

### 2. Start the Frontend (`http://localhost:3000`)

```powershell
cd frontend
Copy-Item .env.example .env.local
# Confirm NEXT_PUBLIC_API_BASE_URL=http://localhost:8010
npm install
npm run dev
```

- Public landing page: `http://localhost:3000/`
- Workspace & sign-in: `http://localhost:3000/app`

> **Tip:** Always open `http://localhost:3000` (not `127.0.0.1:3000`) if testing Google Sign-In so the authorized JavaScript origin matches your Google Cloud OAuth configuration.

---

## Environment Variables

### `backend/.env`
| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `DATABASE_URL` | No | `sqlite:///./payparakh.db` | SQLAlchemy database URL |
| `UPLOAD_DIR` | No | `./uploads` | Directory for UUID-named uploaded files |
| `DEMO_WORKSPACE_ID` | No | `demo-workspace` | Server-assigned demo organisation ID |
| `CORS_ORIGINS` | No | `http://localhost:3000,http://127.0.0.1:3000` | Comma-separated allowed origins |
| `MAX_UPLOAD_BYTES` | No | `10485760` | Maximum upload size (10 MB) |
| `MAX_PDF_PAGES` | No | `20` | Maximum PDF page count |
| `LLM_API_KEY` | No | *(empty)* | Optional API key for LLM fallback, contract enhancement, and vision OCR |
| `LLM_BASE_URL` | No | `https://api.openai.com/v1` | OpenAI-compatible base URL (e.g., Gemini OpenAI-compat URL) |
| `LLM_MODEL` | No | `gpt-4o-mini` | Model identifier (e.g., `gemini-3.8-flash`) |
| `GOOGLE_CLIENT_ID` | No | *(empty)* | OAuth 2.0 Web Client ID for backend Google ID token verification |

### `frontend/.env.local`
| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `NEXT_PUBLIC_API_BASE_URL` | Yes | `http://127.0.0.1:8000` | Set to `http://localhost:8010` to match backend |
| `NEXT_PUBLIC_GOOGLE_CLIENT_ID` | No | *(empty)* | Same Web Client ID as backend `GOOGLE_CLIENT_ID` |

---

## API Surface Overview

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/health` | Public | Service status & upload limits |
| `GET` | `/api/samples/{po\|invoice\|contract}` | Public | Download labelled synthetic sample PDFs |
| `POST` | `/api/auth/register` | Public | Create organisation (`admin`) or join by invite code (`member`) |
| `POST` | `/api/auth/login` | Public | Email/password login (rate-limited, sets HTTP-only cookie) |
| `POST` | `/api/auth/google` | Public | Google Identity Services login (backend token verification) |
| `POST` | `/api/auth/demo` | Public | Offline one-click demo account sign-in |
| `POST` | `/api/auth/logout` | Session + CSRF | Deletes server session & clears cookies |
| `GET` | `/api/auth/me` | Session | Returns current user, role, and organisation |
| `POST` | `/api/auth/invite/rotate` | Admin + CSRF | Rotates organisation invite code |
| `POST` | `/api/documents/upload` | Session + CSRF | Upload PDF, PNG, JPG, WEBP, or DOCX with validation & extraction |
| `GET` | `/api/documents` | Session | List organisation documents |
| `GET` | `/api/documents/{id}` | Session | Fetch document metadata and extracted pages |
| `PATCH` | `/api/documents/{id}` | Session + CSRF | Update document type (`po`/`invoice`/`contract`/`unknown`) or paired PO |
| `DELETE` | `/api/documents/{id}` | Session + CSRF | Delete document, stored file, and pages |
| `GET` | `/api/documents/{id}/extract` | Session | Template-first field extraction (+ optional LLM fallback) |
| `POST` | `/api/documents/{id}/ai-check` | Session + CSRF | AI reading-accuracy check against document text |
| `GET` | `/api/vendors` | Session | Vendor summaries grouped by supplier GSTIN with price-increase alerts |
| `GET` | `/api/audit/matches` | Session | Invoice-to-PO pairing candidates scoped to the organisation |
| `POST` | `/api/audit/demo-pair` | Session + CSRF | Generate & audit synthetic PO + Invoice pair |
| `POST` | `/api/audit/run` | Session + CSRF | Run deterministic PO vs Invoice audit (ignores client `existing_invoices`) |
| `POST` | `/api/audit/draft-email` | Session + CSRF | Generate editable template vendor discrepancy email |
| `POST` | `/api/contracts/demo` | Session + CSRF | Generate & review synthetic vendor agreement |
| `POST` | `/api/contracts/{id}/review` | Session + CSRF | Run contract clause review + BM25 checklist RAG |
| `POST` | `/api/contracts/{id}/decision` | Session + CSRF | Persist contract finding accept/dismiss decision |
| `POST` | `/api/reports/export-pdf` | Session + CSRF | Export downloadable PDF review report built on the server |
| `GET` | `/api/audit-log` | Session | List metadata-only audit log entries (writes are server-side only) |
| `GET` | `/api/audit-log/verify` | Session | Verify SHA-256 hash chain integrity |
| `POST` | `/api/demo/load` | Session + CSRF | Seed synthetic demo files (reuses existing) & run real pipeline |
| `GET` | `/api/settings/org` | Session | Organisation profile, members, and (admin-only) invite code |
| `DELETE` | `/api/settings/org/data` | Admin + CSRF | Permanently delete org documents (disabled in demo mode; keeps audit log) |

---

## Testing & Build Verification

```powershell
# Run all 127 backend tests
cd backend
.\.venv\Scripts\python.exe -m pytest -v

# Run frontend production build (compile, lint, type-check)
cd frontend
npm run build
```

Test coverage includes: upload validation & magic-byte checks, invoice/PO deterministic arithmetic, GSTIN mod-36 checksum, fuzzy match approval, template-first + LLM fallback & grounding check, vision upload flow, contract rule detection & quote verification, prompt-injection defense, BM25 RAG checklist retrieval, PDF report export, vendor email template, audit log privacy & tamper-evident hash chain detection, DB foreign keys & indexes, CSRF protection, rate limiting, Google claims validation, invite-code roles, cross-organisation isolation, and full end-to-end demo flow.

---

## Real vs. Synthetic (Demo) Data

- **Real:** Authentication, hashing, CSRF, rate limiting, org isolation, magic-byte validation, PyMuPDF text extraction, `Decimal` audit checks, exact + fuzzy matching, contract keyword detection, BM25 RAG retrieval, hash-chained audit log, PDF report export, email template drafting, and optional LLM/vision adapters.
- **Synthetic (clearly marked `SYNTHETIC` / `Demo data`):**
  - `SYNTHETIC_PO_2026_001.pdf` and `SYNTHETIC_INV_2026_001.pdf` (state code `27`, GST `18%`, checksum-valid synthetic GSTINs, seeded `+270.00` total error `36850.00` vs `36580.00`, and `+300.00/unit` price increase on `USB-C dock`).
  - `SYNTHETIC_VENDOR_AGREEMENT_2026.pdf` (2-page contract with late fee, 12-month auto-renewal, 90-day cancellation notice, one-sided price revision, and broad uncapped indemnity).
  - 3 non-template synthetic invoice layouts (`backend/app/synthetic_invoices_alt.py`) used for honest template-parser evaluation.

---

## Known Limitations

- **No government GST portal verification or ITC eligibility determination.**
- **Not legal or tax advice** — all flags mean `review required`.
- **Optional external AI**: Vision extraction (JPG/PNG/scanned PDF), non-template LLM extraction fallback, and LLM contract enhancement require `LLM_API_KEY` in `backend/.env`.
- **Template parser scope**: Auto-parsing targets PayParakh's PO/Invoice layout (`0/21` scalar fields on the 3 alternate layouts without an LLM).
- **Email drafting only**: Never sends emails automatically.
- **Contract decision persistence**: `Accept`/`Dismiss` actions are recorded in the audit log, but not stored in a separate per-finding table across full reloads.
- **Single-process local database & in-memory rate limiter**: Designed for prototype and demo scale; see [ROADMAP.md](ROADMAP.md) for production migration steps.
- **Local HTTP cookie flag**: `secure=False` is configured for `http://localhost`; enable `secure=True` behind HTTPS in production.

---

## Documentation Index

Each topic is maintained as its own standalone file at the project root alongside `README.md`:

- **[ARCHITECTURE.md](ARCHITECTURE.md)** — Detailed architecture, data flow, ER diagram, and module boundaries
- **[SECURITY.md](SECURITY.md)** — Threat model, security controls, untrusted-data policy, and production hardening checklist
- **[DOCUMENTATION.md](DOCUMENTATION.md)** — API reference, request/response conventions, error codes, and operational guide
- **[ROADMAP.md](ROADMAP.md)** — Phased implementation roadmap from prototype to production
- **[ENGINEERING.md](ENGINEERING.md)** — Computer science concept → implementing file map
