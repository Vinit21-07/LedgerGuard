# PayParakh — System Architecture

**Frontend:** https://pay-parakh.vercel.app  
**Backend API:** https://pay-parakh-api.vercel.app

## 1. High-Level Component Architecture

PayParakh runs as two Vercel projects backed by Supabase PostgreSQL and private Supabase Storage:

- **Presentation Layer (`frontend/`, Next.js 15 App Router — `https://pay-parakh.vercel.app`)**:
  - `/` serves the public landing page with a lazy-loaded `react-three-fiber` hero scene and Framer Motion scroll effects.
  - `/app` serves the authenticated multi-tenant portal, calling same-origin `/api/*` paths proxied via `next.config.mjs` to `https://pay-parakh-api.vercel.app` so HTTP-only cookies and `X-CSRF-Token` headers stay first-party.
- **API & Security Boundary (`backend/app/main.py`, `auth.py`, `google_auth.py` — `https://pay-parakh-api.vercel.app`)**:
  - FastAPI serverless app enforcing session auth (`Depends(get_current_session)`), double-submit CSRF middleware, strict `CORS_ORIGINS` (allowing `GET, POST, PATCH, DELETE, OPTIONS`), and database-backed per-IP rate limiting (Vercel `X-Forwarded-For` / `X-Real-IP` aware).
  - Resolves `organization_id` strictly from the server-side session record.
- **Domain Services (deterministic Python)**:
  - **Document Ingestion** (`pdf_service.py`, `storage_service.py`): magic-byte validation for PDF, JPG, PNG, WEBP, and DOCX (rejects old `.doc`), 4 MB production cap, 20-page PDF limit, encryption rejection, UUID object keys in private Supabase Storage.
  - **Classification & PO Pairing** (`doc_classifier.py`): content-based document type detection (`po`, `invoice`, `contract`, `unknown`) and pairing by PO reference → supplier GSTIN → manual user selection.
  - **Invoice vs PO Engine** (`audit_parser.py`, `audit_checks.py`, `gstin.py`): exact `Decimal` arithmetic, GSTIN mod-36 check digit, Indian state/UT name-to-code mapping (with unreadable PoS warning), mixed per-line GST rates, separate CGST/SGST rounding, whole-rupee round-off (`low` ≤ ₹0.50), 1-to-1 repeated line-item matching, and fuzzy matching requiring user approval.
  - **Vendors Service** (`vendors_service.py`): GSTIN-grouped invoices with `Decimal` totals, flagged counts, unit-price timelines, and price-increase alerts.
  - **Contract Review Engine** (`contract_review.py`, `clause_rag.py`, `clause_checklist.json`): 9-type keyword rules, deduplication merging with optional LLM output, whitespace-normalized verbatim quote verifier, legal-language sanitizer, persisted accept/dismiss decisions, and pure-Python BM25 checklist retrieval.
  - **Tamper-Evident Audit Log** (`audit_chain.py`): sequential SHA-256 hash chain over canonical JSON metadata (never document text), serialized with PostgreSQL `pg_advisory_xact_lock` per workspace (SQLite mutex locally).
  - **Reporting & Comms** (`report_service.py`): server-built Unicode PDF report (Noto Sans, renders `₹`, groups by document, separates passed checks, includes saved decisions) and deterministic vendor email template builder.
- **Optional External AI Adapters**:
  - `llm_extract.py`: non-template invoice/PO extraction fallback with strict Pydantic validation and text-grounding verification.
  - `ai_doc_check.py`: two-pass reading accuracy verification (`matched` / `needs_review` / `not_found`).
  - `contract_llm.py`: optional clause enhancement merged by clause type, page, and quote overlap (unverified quotes discarded).
  - `vision_extract.py`: optional vision OCR for images and scanned (text-less) PDFs.
- **Persistence Layer**:
  - Supabase PostgreSQL with SQLAlchemy `NullPool`, Row-Level Security, foreign keys, unique constraints, and composite indexes (migrations `001`–`005`).
  - Private Supabase Storage bucket (`public = FALSE`) storing only random UUID-keyed files.

---

## 2. Deployment Architecture

```mermaid
flowchart TB
  Browser["User Browser"]
  FE["Vercel Frontend\nhttps://pay-parakh.vercel.app\nNext.js 15 + /api/* Rewrite Proxy"]
  BE["Vercel Backend\nhttps://pay-parakh-api.vercel.app\nFastAPI (@vercel/python)"]
  PG[("Supabase PostgreSQL\nSession Pooler · NullPool · RLS")]
  ST[("Supabase Storage\nPrivate Bucket · UUID Keys")]
  EXT["Optional APIs\nGoogle tokeninfo · LLM / Vision"]

  Browser -->|HTTPS| FE
  FE -->|/api/* first-party proxy| BE
  BE -->|SQLAlchemy| PG
  BE -->|service_role| ST
  BE -.->|Optional HTTPS| EXT
```

---

## 3. Entity-Relationship Diagram

```mermaid
erDiagram
  ORGANIZATIONS ||--o{ USERS : "contains"
  ORGANIZATIONS ||--o{ USER_SESSIONS : "scopes"
  ORGANIZATIONS ||--o{ DOCUMENTS : "owns"
  ORGANIZATIONS ||--o{ INVOICE_RECORDS : "tracks"
  ORGANIZATIONS ||--o{ CONTRACT_FINDING_DECISIONS : "persists"
  ORGANIZATIONS ||--o{ AUDIT_EVENTS : "records"
  USERS ||--o{ USER_SESSIONS : "holds"
  DOCUMENTS ||--o{ DOCUMENT_PAGES : "extracts"
  DOCUMENTS ||--o| INVOICE_RECORDS : "indexes"
  DOCUMENTS ||--o{ CONTRACT_FINDING_DECISIONS : "stores decisions"
  DOCUMENTS |o--o{ DOCUMENTS : "paired_po_document_id"

  ORGANIZATIONS {
    string id PK
    string name
    string invite_code UK
    bool is_demo
    datetime created_at
  }

  USERS {
    string id PK
    string organization_id FK
    string email UK
    string google_sub UK "nullable"
    string full_name
    string password_hash
    string role "admin | member"
    bool is_demo
    datetime created_at
  }

  USER_SESSIONS {
    string token PK
    string user_id FK
    string organization_id FK
    datetime expires_at
    datetime created_at
  }

  DOCUMENTS {
    string id PK
    string workspace_id "org scope, indexed"
    bool is_demo_workspace
    string original_filename "display only"
    string stored_filename UK "random UUID"
    int file_size_bytes
    int page_count
    string sha256_hash
    string status "extracted | vision_extracted"
    string doc_type "po | invoice | contract | unknown"
    string paired_po_document_id FK "nullable"
    datetime created_at
  }

  DOCUMENT_PAGES {
    int id PK
    string document_id FK
    int page_number
    text text_content "untrusted data"
    int char_count
  }

  INVOICE_RECORDS {
    int id PK
    string organization_id FK
    string document_id FK, UK
    string supplier_gstin
    string invoice_number
    datetime created_at
  }

  CONTRACT_FINDING_DECISIONS {
    int id PK
    string organization_id FK
    string document_id FK
    string clause_type
    string finding_title
    int page "nullable"
    string decision "accepted | dismissed"
    datetime updated_at
  }

  AUDIT_EVENTS {
    int id PK
    string workspace_id "org scope, indexed"
    string event_type
    string subject "metadata only"
    string summary "metadata only"
    string prev_hash "64 hex chars"
    string entry_hash "SHA-256"
    datetime created_at
  }

  AUTH_RATE_LIMITS {
    int id PK
    string bucket_key "indexed"
    datetime created_at
  }
```

---

## 4. Invoice Audit & New Check Sequence Diagram

```mermaid
sequenceDiagram
  actor User
  participant UI as Next.js (/app)
  participant API as FastAPI Backend
  participant DB as Supabase Postgres
  participant ST as Private Storage
  participant LLM as Optional LLM API

  User->>UI: Upload PO / Invoice (PDF, JPG, PNG, WEBP, DOCX)
  UI->>UI: Compress large photos in browser to fit 4 MB
  UI->>API: POST /api/documents/upload (cookie + X-CSRF-Token)
  API->>API: Magic-byte check, size (<= 4 MB prod), pages (<= 20)
  API->>API: Extract text (PyMuPDF / DOCX / optional Vision LLM)
  API->>API: Classify doc_type from content
  API->>ST: Store UUID-keyed file
  API->>DB: Insert Document + DocumentPages + AuditEvent (locked chain)
  API-->>UI: 201 Created

  User->>UI: Open New Check / Invoice Audit
  UI->>API: GET /api/audit/matches
  API-->>UI: PO pairing candidates (ref → GSTIN → manual pick)
  UI->>API: GET /api/documents/{id}/extract
  API->>API: Run template parser first (optional LLM fallback if set)
  API-->>UI: ExtractedDocumentData (confirmation gate)

  User->>UI: Confirm/edit fields (incl. optional per-line GST %)
  UI->>API: POST /api/audit/run (ignores client existing_invoices)
  API->>DB: Load org existing_invoices & verify doc ownership
  API->>API: Decimal checks, PoS name/code, GST rounding, 1-to-1 line match
  API->>DB: Upsert InvoiceRecord + append locked AuditEvent
  API-->>UI: Verdict findings, comparison table & Passed Checks
```

---

## 5. Contract Review Sequence Diagram

```mermaid
sequenceDiagram
  actor User
  participant UI as Next.js (/app)
  participant API as FastAPI Backend
  participant RAG as BM25 Checklist
  participant DB as Supabase Postgres
  participant LLM as Optional LLM API

  User->>UI: Review Vendor Agreement
  UI->>API: POST /api/contracts/{id}/review
  API->>API: Run 9-category deterministic keyword rules
  opt LLM_API_KEY configured
    API->>LLM: Request structured clauses (<UNTRUSTED_DOCUMENT>)
    LLM-->>API: Candidate findings
    API->>API: Discard unverified quotes & merge overlapping rule+LLM clauses
  end
  API->>API: Sanitize legal wording ("review required")
  API->>RAG: Retrieve best checklist entry (or "no reference found")
  API->>DB: Load persisted accept/dismiss decisions
  API-->>UI: ContractReviewResponse
  User->>UI: Accept/Dismiss → POST /api/contracts/{id}/decision
  User->>UI: Export → POST /api/reports/export-pdf (server-built Unicode PDF)
```

---

## 6. Operational Notes & Future Scaling

The current deployment runs on Vercel serverless functions + Supabase PostgreSQL (`NullPool`) + private Supabase Storage with database-backed sessions and rate limits. Future evolution:
1. Move vision/LLM extraction to an async job queue with retry/backoff for provider `503` spikes.
2. Add accounting export connectors (Tally XML / Zoho Books CSV).
3. Add optional authorized GSTN GSP live verification alongside local mod-36 checks.
