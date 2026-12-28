# LedgerGuard — System Architecture

## 1. High-Level Component Architecture

LedgerGuard separates presentation, deterministic business logic, optional external AI adapters, and persistent storage into cleanly bounded layers:

- **Presentation Layer (`frontend/`, Next.js 15 App Router)**:
  - `/` serves a static public landing page with a lazy-loaded `react-three-fiber` hero scene and Framer Motion scroll effects.
  - `/app` serves the authenticated multi-tenant portal, sending HTTP-only cookies and double-submit `X-CSRF-Token` headers via `frontend/src/lib/api.ts`.
- **API & Security Boundary (`backend/app/main.py`, `auth.py`, `google_auth.py`)**:
  - FastAPI application enforcing authentication (`Depends(get_current_session)`), double-submit CSRF middleware on state-changing routes, CORS with explicit origins and credentials, and sliding-window login rate limiting.
  - Resolves `organization_id` strictly from the server-side session record.
- **Domain Services (deterministic Python)**:
  - **Document Ingestion** (`pdf_service.py`): magic-byte signature validation, bounded chunked read (10 MB), page limit (20), encryption rejection, UUID disk persistence, and PyMuPDF text extraction.
  - **Invoice vs PO Engine** (`audit_parser.py`, `audit_checks.py`, `gstin.py`): exact `Decimal` arithmetic, GSTIN mod-36 check digit, exact-first then fuzzy line-item matching requiring user approval.
  - **Contract Review Engine** (`contract_review.py`, `clause_rag.py`, `clause_checklist.json`): 9-type keyword rules, whitespace-normalized verbatim quote verifier, legal-language sanitizer, and pure-Python BM25 checklist retrieval.
  - **Tamper-Evident Audit Log** (`audit_chain.py`): sequential SHA-256 hash chain over canonical JSON metadata (never document text).
  - **Reporting & Comms** (`report_service.py`): PyMuPDF vector-header PDF report exporter and deterministic vendor email template builder.
- **Optional External AI Adapters**:
  - `llm_extract.py`: non-template invoice/PO extraction fallback with strict Pydantic validation and text-grounding verification.
  - `contract_llm.py`: optional clause enhancement where unverified quotes are discarded.
  - `vision_extract.py`: optional vision transcription for PNG, JPEG, and scanned (text-less) PDFs.
- **Persistence Layer**:
  - SQLite with `PRAGMA foreign_keys=ON` enforced on every connection, `ON DELETE CASCADE`, unique constraints, and composite indexes.
  - Local filesystem `uploads/` directory storing only random UUID-named binary files.

---

## 2. Entity-Relationship Diagram

```mermaid
erDiagram
  ORGANIZATIONS ||--o{ USERS : "contains"
  ORGANIZATIONS ||--o{ USER_SESSIONS : "scopes"
  ORGANIZATIONS ||--o{ DOCUMENTS : "owns"
  ORGANIZATIONS ||--o{ INVOICE_RECORDS : "tracks"
  ORGANIZATIONS ||--o{ AUDIT_EVENTS : "records"
  USERS ||--o{ USER_SESSIONS : "holds"
  DOCUMENTS ||--o{ DOCUMENT_PAGES : "extracts"
  DOCUMENTS ||--o| INVOICE_RECORDS : "indexes"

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
```

---

## 3. Invoice Audit Sequence Diagram

```mermaid
sequenceDiagram
  actor User
  participant UI as Next.js (/app)
  participant API as FastAPI
  participant DB as SQLite
  participant LLM as Optional LLM API

  User->>UI: Upload PO / Invoice (PDF, PNG, JPG)
  UI->>API: POST /api/documents/upload (cookie + X-CSRF-Token)
  API->>API: Validate signature, size (<=10MB), pages (<=20)
  API->>API: PyMuPDF text extraction (vision LLM if scanned/image)
  API->>DB: Insert Document + DocumentPages + AuditEvent (hash-chained)
  API-->>UI: 201 Created (UUID stored filename)

  User->>UI: Open Invoice Audit
  UI->>API: GET /api/documents/{id}/extract
  API->>API: Run deterministic template parser first
  opt Template incomplete & LLM_API_KEY set
    API->>LLM: Send text wrapped in <UNTRUSTED_DOCUMENT>
    LLM-->>API: JSON candidate fields
    API->>API: Validate Pydantic schema & flag ungrounded fields
  end
  API-->>UI: ExtractedDocumentData (requires_confirmation if LLM/vision)

  User->>UI: Confirm/edit fields & approve any fuzzy matches
  UI->>API: POST /api/audit/run
  API->>API: Exact Decimal checks + PO variance comparison
  API->>DB: Append hash-chained AuditEvent (analysis)
  API-->>UI: Findings (with page + source text) & Passed Checks
```

---

## 4. Contract Review Sequence Diagram

```mermaid
sequenceDiagram
  actor User
  participant UI as Next.js (/app)
  participant API as FastAPI
  participant RAG as BM25 Checklist
  participant LLM as Optional LLM API

  User->>UI: Review Vendor Agreement
  UI->>API: POST /api/contracts/{id}/review
  API->>API: Run 9-category deterministic keyword rules
  opt LLM_API_KEY configured
    API->>LLM: Request structured clauses (<UNTRUSTED_DOCUMENT>)
    LLM-->>API: Candidate findings
    API->>API: Discard any quote not verbatim in normalized page text
  end
  API->>API: Sanitize "illegal"/"unenforceable" -> "review required"
  API->>RAG: Retrieve best checklist entry (or "no reference found")
  API-->>UI: ContractReviewResponse (pages + verified findings + refs)
  User->>UI: Click card (highlights quote), Accept/Dismiss, Export PDF
```

---

## 5. Scalability & Production Evolution

The current single-process SQLite + local disk design keeps setup zero-dependency and auditable for prototype and early pilot usage. For multi-instance production deployment:
1. Swap SQLite for **PostgreSQL** (with Row-Level Security mirroring `organization_id` scoping) and **Alembic** migrations.
2. Move `uploads/` to encrypted **object storage** (S3 / GCS) with short-lived server-side access.
3. Move the in-memory `LoginRateLimiter` to **Redis**.
4. Place vision/LLM extraction onto an **async job queue** (Celery / RQ / Cloud Tasks) with retry/backoff for provider `503` spikes.
