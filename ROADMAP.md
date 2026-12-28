# LedgerGuard — Implementation Roadmap

## Phase 1: Core Prototype Foundation *(Completed)*
- [x] Next.js 15 + TypeScript + Tailwind frontend and FastAPI + SQLAlchemy + SQLite backend.
- [x] Magic-byte file validation (PDF, PNG, JPEG), 10 MB / 20-page limits, encryption rejection, UUID stored filenames.
- [x] PyMuPDF page-by-page extraction and safe plain-text viewer.
- [x] Deterministic Invoice vs. PO audit engine using fixed-point `Decimal` arithmetic.
- [x] GSTIN format + weighted mod-36 check-digit validator (labeled format check only).
- [x] 9-category contract clause keyword engine, verbatim quote verifier, legal-language sanitizer, and click-to-highlight split view.

## Phase 2: AI Fallbacks, Trust & Enterprise UX *(Completed)*
- [x] Template-first parsing with optional OpenAI-compatible LLM extraction fallback and text-grounding confirmation gate.
- [x] Optional vision LLM text extraction for JPG, PNG, and scanned PDFs (`"Read from image, please verify"`).
- [x] Pure-Python BM25 checklist RAG over self-authored `clause_checklist.json`.
- [x] Exact-first then fuzzy line-item matching with explicit user approval.
- [x] Tamper-evident SHA-256 hash-chained audit log (`Verify integrity` UI & endpoint).
- [x] PDF review report export with vector LedgerGuard header and non-advice disclaimer.
- [x] Copy-only deterministic vendor discrepancy email drafter.
- [x] Downloadable synthetic sample files, first-run checklist, and "About this result" panel.
- [x] Dark navy landing page (`/`) with lazy-loaded 3D scene and split-screen login (`/app`).
- [x] Reusable `<Logo />` SVG + text mark and `icon.svg` favicon.

## Phase 3: Multi-Tenant Auth & Security *(Completed)*
- [x] Email/password sign-up & login with salted `scrypt` password hashing.
- [x] Optional Google Identity Services sign-in with backend ID-token verification.
- [x] HTTP-only session cookies, double-submit CSRF protection, login rate limiting.
- [x] Organisation creation (`admin`), invite-code join (`member`), invite rotation, admin-only delete-all-data.
- [x] Cross-organisation isolation tests (68 passing backend tests).

## Phase 4: Production Readiness *(Planned)*
- [ ] Migrate SQLite → **PostgreSQL** with Alembic migrations and Row-Level Security.
- [ ] Persist contract review `accepted` / `dismissed` decisions in a dedicated `contract_findings` table.
- [ ] Move uploaded files to encrypted S3/GCS object storage with signed short-lived access.
- [ ] Replace in-memory rate limiter with **Redis** for multi-instance deployments.
- [ ] Async background queue for vision/LLM extraction with retry, exponential backoff, and status polling.
- [ ] Expand layout benchmark suite beyond the 3 alternate synthetic invoices and add live LLM accuracy regression tests.
- [ ] Production HTTPS hardening (`secure=True` cookies, HSTS, CSP headers).

## Phase 5: Ecosystem & Workflow Expansion *(Future)*
- [ ] Integration with accounting exports (Tally XML / CSV / Zoho Books format).
- [ ] Optional authorized GSTN GSP integration for live GSTIN/filing status (separate from local format checks).
- [ ] Email notification alerts (opt-in) for upcoming contract auto-renewal deadlines.
- [ ] Multi-currency support with explicit exchange-rate locking using `Decimal`.
- [ ] Automated CI pipeline running pytest, Playwright E2E browser checks, and `next build` on every pull request.
