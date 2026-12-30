# PayParakh — Implementation Roadmap

**Live Frontend:** https://pay-parakh.vercel.app  
**Live Backend API:** https://pay-parakh-api.vercel.app

## Phase 1: Core Prototype Foundation *(Completed)*
- [x] Next.js 15 + TypeScript + Tailwind frontend and FastAPI + SQLAlchemy backend.
- [x] Magic-byte file validation (PDF, PNG, JPG, WEBP, DOCX; rejects old `.doc`), 20-page PDF limit, encryption rejection, UUID stored keys.
- [x] PyMuPDF & DOCX extraction and safe plain-text viewer.
- [x] Deterministic Invoice vs. PO audit engine using fixed-point `Decimal` arithmetic.
- [x] GSTIN format + weighted mod-36 check-digit validator (format check only) and state name/code Place of Supply mapping.
- [x] 9-category contract clause keyword engine, verbatim quote verifier, legal-language sanitizer, and split-view highlighter.

## Phase 2: AI Fallbacks, Trust & MSME Workflows *(Completed)*
- [x] Template-first parsing with optional LLM extraction fallback and text-grounding confirmation gate.
- [x] Optional vision LLM OCR for images and scanned PDFs (`"Read from image, please verify"`).
- [x] Two-pass **AI Document Check** verifying reading accuracy against document text.
- [x] **New Check** 3-step flow (`HOLD` / `REVIEW` / `LOOKS OK` verdict, top 3 reasons, email draft, PDF report).
- [x] **Enter invoice manually** mode with instant `Decimal`-matched preview and optional per-line GST %.
- [x] **Vendors** view grouped by supplier GSTIN with unit-price timelines and price-increase alerts.
- [x] English / Hinglish fixed-template explanation toggle (no AI).
- [x] Pure-Python BM25 checklist RAG over `clause_checklist.json`.
- [x] 1-to-1 repeated line-item matching + fuzzy matching with explicit user approval.
- [x] Separate CGST/SGST rounding tolerance and `low` severity whole-rupee round-off (≤ ₹0.50).
- [x] Unreadable Place of Supply warning (`medium`) instead of silent skip.
- [x] Deduplicated rule + LLM contract clause merging.
- [x] Server-built Unicode PDF review report export (renders `₹`, separates passed checks, includes saved decisions).
- [x] Responsive 390px mobile drawer layout, Indian currency formatting (`₹36,850.00`), client-side photo compression (≤ 4 MB).

## Phase 3: Multi-Tenant Auth, Security & Cloud Deployment *(Completed)*
- [x] Email/password sign-up & login with salted `scrypt` hashing.
- [x] Google Identity Services sign-in with backend token verification and `google_sub` (prevents email-only account linking).
- [x] HTTP-only `Secure` session cookies, double-submit CSRF (incl. CORS `PATCH`), DB-backed rate limiting with Vercel proxy-header support and per-IP invite-code throttling.
- [x] Isolated ephemeral demo workspace per visitor (invite codes and destructive deletes disabled).
- [x] Race-free SHA-256 hash-chained audit log (PG advisory lock / SQLite mutex), server-side-only writes, preserved on org data deletion.
- [x] Server-side DB duplicate detection (ignores client `existing_invoices`).
- [x] Persisted contract finding decisions (`contract_finding_decisions`).
- [x] Deployed on Vercel (`https://pay-parakh.vercel.app` + `https://pay-parakh-api.vercel.app`) with Supabase PostgreSQL (`NullPool`, RLS, migrations `001`–`005`) and private Supabase Storage.
- [x] GitHub Actions CI (`.github/workflows/ci.yml`) running **127** backend tests and frontend `npm run build`.

## Phase 4: Next Improvements *(Planned)*
- [ ] Async background queue for vision/LLM extraction with retry, exponential backoff, and status polling.
- [ ] Expand layout benchmark suite beyond the 3 alternate synthetic invoices and add live LLM regression tests.
- [ ] Automated Playwright E2E browser checks across mobile (390px) and desktop viewports in CI.
- [ ] Explicit in-app flow for linking a Google account to an existing password account after password verification.

## Phase 5: Ecosystem Expansion *(Future)*
- [ ] Accounting exports (Tally XML / CSV / Zoho Books format).
- [ ] Optional authorized GSTN GSP integration for live GSTIN/filing status (separate from local format checks).
- [ ] Opt-in email alerts for upcoming contract auto-renewal deadlines.
- [ ] Multi-currency support with explicit exchange-rate locking using `Decimal`.
