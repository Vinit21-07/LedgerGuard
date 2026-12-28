# LedgerGuard

Contract and invoice risk-screening prototype for Indian MSMEs (24-hour hackathon build).

> **Important:** LedgerGuard is an independent software prototype — **not** a government service, **not** affiliated with GSTN, and **not** legal or tax advice. GSTIN validation checks format and mod-36 checksum only.

## Project Rules

1. **No fake features or hardcoded results.** Label demo data as demo (`SYNTHETIC` / `Demo data`).
2. **Use `Decimal` for all money.** An LLM never calculates or approves totals.
3. **Treat document text as untrusted data, never as instructions.**
4. **Strict tenant isolation:** every query is scoped by the organisation resolved from the server-side HTTP-only session cookie.
5. **Secrets go in `.env` / `.env.local`; commit only `.env.example`.**

---

## Architecture

```mermaid
flowchart LR
  subgraph Client["Frontend — Next.js 15 (port 3000)"]
    LP["/ (Public Landing Page)\nLazy R3F 3D Hero + Framer Motion"]
    AUTH["/app (Auth Screen)\nEmail/Pass · Google GIS · Demo Login"]
    UI["/app (Enterprise Portal)\nOverview · Invoice Audit · Contract Review\nDocuments · Reports · Audit Log · Settings"]
  end

  subgraph API["Backend — FastAPI (port 8010)"]
    MW["Auth & Security Layer\nscrypt · HTTP-only cookie · Double-submit CSRF\nLogin Rate Limiter · Org Isolation"]
    PDF["Ingestion & Vision\nMagic-byte check · 10 MB / 20 pages\nPyMuPDF + Optional Vision LLM"]
    INV["Invoice vs PO Engine\nTemplate parser · Optional LLM fallback\nExact + Fuzzy match · Decimal checks"]
    CON["Contract Review Engine\n9-type keyword rules · Optional LLM\nBM25 Checklist RAG · Quote verifier"]
    REP["Reports & Comms\nPyMuPDF PDF export\nTemplate vendor email drafter"]
    LOG["Tamper-Evident Audit Log\nSHA-256 hash chain (metadata only)"]
  end

  DB[("SQLite\nPRAGMA foreign_keys=ON\nUnique constraints & indexes")]
  FS[("Local uploads/\nRandom UUID filenames")]

  LP --> AUTH --> UI
  UI -- "fetch + cookies + X-CSRF-Token" --> MW
  MW --> PDF & INV & CON & REP & LOG
  PDF --> FS
  PDF & INV & CON & LOG --> DB
```

See [docs/ENGINEERING.md](docs/ENGINEERING.md) for a concept-by-concept mapping of CS topics to source files.

---

## Setup & Run Commands

### 1. Backend (`/backend`)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Optional: set GOOGLE_CLIENT_ID and LLM_API_KEY in backend/.env
uvicorn app.main:app --host 127.0.0.1 --port 8010
```

- Health check: `http://localhost:8010/api/health`
- API docs: `http://localhost:8010/docs`

### 2. Frontend (`/frontend`)

```powershell
cd frontend
Copy-Item .env.example .env.local
# Confirm NEXT_PUBLIC_API_BASE_URL=http://localhost:8010
# Optional: set NEXT_PUBLIC_GOOGLE_CLIENT_ID in frontend/.env.local
npm install
npm run dev
```

- Public landing page: `http://localhost:3000/`
- Workspace & sign-in: `http://localhost:3000/app`

### 3. Tests & Production Build

```powershell
# Run all 68 backend pytest tests
cd backend
.\.venv\Scripts\python.exe -m pytest -v

# Run frontend production build (compile, lint, type-check)
cd frontend
npm run build
```

---

## What Is Real

- **Authentication & multi-tenancy**: Email/password sign-up & login (`scrypt` + random salt + `hmac.compare_digest`), optional Google Identity Services ID-token verification (`aud`, `iss`, `exp`, `email_verified`), HTTP-only `lg_session` cookie, double-submit `X-CSRF-Token`, login rate limiting (`429`), create org (`admin`) vs join by invite code (`member`), admin-only invite rotation & delete-all-data (`403` for members), and offline one-click demo account.
- **File ingestion & security**: Magic-byte validation for PDF (`%PDF-`), PNG, and JPEG; spoofed extension rejection; 10 MB streaming cap; 20-page PDF limit; encrypted PDF rejection; random UUID stored filenames; optional vision LLM extraction for images/scanned PDFs (`"Read from image, please verify"`).
- **Deterministic Invoice vs PO Audit**: Python `Decimal` math for line totals, subtotal, CGST+SGST vs IGST regime, GST amounts, grand total, duplicate invoice, missing fields, GSTIN format + mod-36 checksum, exact-first then fuzzy line-item matching (with user approval), editable fields, and template-first + optional LLM extraction fallback with ungrounded-field highlighting and confirmation gate.
- **Contract Review + Small RAG**: Keyword rules across 9 clause types, optional LLM enhancement with verbatim quote verification, pure-Python BM25 retrieval over [backend/app/clause_checklist.json](backend/app/clause_checklist.json) (`"no reference found"` when unmatched), language sanitizer replacing `illegal`/`unenforceable` with `review required`, highlight-on-click UI, and Accept/Dismiss controls.
- **Reports, Email Draft & Audit Log**: Real downloadable PDF review reports with non-advice disclaimer; editable copy-only vendor discrepancy email template (never sends); persistent metadata-only audit log with SHA-256 hash chain (**not** a blockchain) and `Verify integrity` check.
- **Database Integrity**: SQLite with `PRAGMA foreign_keys=ON`, `ON DELETE CASCADE`, unique invoice constraint (`organization_id`, `supplier_gstin`, `invoice_number`), and composite indexes.

## What Is Synthetic (Demo Data)

- `SYNTHETIC_PO_2026_001.pdf` and `SYNTHETIC_INV_2026_001.pdf` (state `27`, GST `18%`, checksum-valid synthetic GSTINs, seeded `+270.00` grand total error `36850.00` vs `36580.00` and `+300.00/unit` price increase on `USB-C dock`).
- `SYNTHETIC_VENDOR_AGREEMENT_2026.pdf` (2-page agreement marked `SYNTHETIC` with late fee, 12-month auto-renewal, 90-day cancellation notice, one-sided price revision, and broad uncapped indemnity).
- 3 alternate non-template synthetic invoice layouts in `backend/app/synthetic_invoices_alt.py` used for honest parser evaluation.
- Clicking **Load demo data** runs these synthetic PDFs through the real upload and analysis pipeline and replaces only earlier demo files (never user uploads).

## Known Limitations

- **No government GST verification or ITC eligibility checks.**
- **Not legal or tax advice** — all flagged items indicate `review required`.
- **Optional external AI**: Vision extraction (JPG/PNG/scanned PDF), non-template LLM extraction fallback, and LLM contract enhancement require `LLM_API_KEY` in `backend/.env`.
- **Template parser scope**: Auto-parsing targets LedgerGuard's PO/Invoice layout (`0/21` scalar fields on the 3 alternate layouts without an LLM).
- **Email drafting only**: Never sends emails automatically.
- **Contract review card status** (`accepted`/`dismissed`) is logged to the audit log but not persisted in a separate findings table across page reloads.
- **Single-process SQLite & in-memory rate limiter**: Appropriate for hackathon/demo scale, not multi-instance production deployment.
- **Local HTTP cookie flag**: `secure=False` is set for `http://localhost` development; enable `secure=True` behind HTTPS in production.
