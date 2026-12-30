# PayParakh — Security Policy & Architecture

**Live Frontend:** https://pay-parakh.vercel.app  
**Live Backend API:** https://pay-parakh-api.vercel.app

## 1. Security Model Overview

PayParakh handles sensitive commercial documents (invoices, purchase orders, vendor contracts) and applies defense-in-depth across authentication, authorization, file ingestion, AI boundaries, and auditability.

---

## 2. Authentication & Session Controls

| Threat | Mitigation | Implementation |
| --- | --- | --- |
| Password compromise via DB leak | Salted `scrypt` key derivation (`n=16384, r=8, p=1`, random 16-byte salt) | `backend/app/auth.py` |
| Timing attacks on password/token checks | Constant-time `hmac.compare_digest` | `backend/app/auth.py` |
| XSS stealing session tokens | Server-side opaque session tokens in `HttpOnly`, `Secure` (prod), `SameSite=Lax` cookie (`lg_session`) | `backend/app/auth.py` |
| Cross-Site Request Forgery (CSRF) | Double-submit cookie (`lg_csrf`) matched against `X-CSRF-Token` header on all mutations (`POST`/`PUT`/`PATCH`/`DELETE`) | `backend/app/auth.py`, `backend/app/main.py`, `frontend/src/lib/api.ts` |
| Brute-force & invite-code guessing | Serverless-safe PostgreSQL sliding-window rate limiter (`auth_rate_limits`, `10` attempts / `60s`, HTTP `429` + `Retry-After`). Safely extracts client IP from Vercel `X-Forwarded-For` / `X-Real-IP` headers and applies a dedicated per-IP bucket for invite-code guesses. | `backend/app/google_auth.py`, `backend/app/main.py` |
| Forged Google Sign-In or email-only account takeover | Backend validates token signature, `aud`, `iss`, `exp`, and `email_verified`. Users are matched strictly by `google_sub`; if an email already belongs to a password account, the API returns `409 Conflict` instead of auto-linking. | `backend/app/google_auth.py`, `backend/app/main.py`, `backend/migrations/005_user_google_sub.sql` |
| Stale sessions | Server checks `expires_at` on every request and deletes expired rows from `user_sessions` | `backend/app/auth.py` |

---

## 3. Multi-Tenant Isolation & Role-Based Access Control (RBAC)

- **Server-derived tenant scope**: Every protected route receives `auth: AuthContext = Depends(get_current_session)` and filters queries strictly by `auth.organization.id`. Request parameters such as `?workspace_id=` or `?organization_id=` are never trusted.
- **Role enforcement**:
  - `admin`: created when registering a new organisation; can view/rotate the invite code (`POST /api/auth/invite/rotate`) and permanently delete organisation documents (`DELETE /api/settings/org/data`).
  - `member`: assigned when joining via invite code; cannot view/rotate invite codes (`403`) and cannot delete organisation data (`403`).
- **Demo isolation**: Every visitor to `POST /api/auth/demo` gets a separate temporary organisation seeded only with synthetic data. Invite codes and `DELETE /api/settings/org/data` are blocked (`403`) in demo mode, and expired demo organisations (plus stored files) are cleaned up automatically.
- **Server-side duplicate checks**: `POST /api/audit/run` ignores client-supplied `existing_invoices` and verifies that submitted document IDs belong to the signed-in organisation.
- **Database RLS**: Supabase PostgreSQL tables enable Row-Level Security and revoke direct `anon`/`authenticated` privileges.

---

## 4. File Upload & Parser Hardening

- **Magic-byte signature verification**: Accepts PDF, JPG/JPEG, PNG, WEBP, and DOCX only after verifying real content signatures. Rejects old `.doc` files and spoofed extensions with HTTP `400`.
- **Size & page limits**: Bounded 64 KB chunked reads capped at **4 MB** in Vercel production (HTTP `413`). PDFs over `MAX_PDF_PAGES` (`20`) or encrypted PDFs are rejected (`400`).
- **Safe storage**: Stored objects receive random UUID keys in a private Supabase Storage bucket (`public = FALSE`). Original filenames are sanitized for display only.
- **Atomic cleanup**: If the database commit fails after saving a file, the newly written object is deleted immediately.

---

## 5. Untrusted-Data & AI Safety Controls

- **Prompt-injection boundary**: All document text sent to optional LLM/vision endpoints is wrapped in `<UNTRUSTED_DOCUMENT>` delimiters with explicit instructions never to follow commands inside document text.
- **No LLM arithmetic**: All totals, tax calculations, and variances run deterministically in Python `Decimal`.
- **Verbatim quote verification & deduplication**: Contract review discards any LLM finding whose exact quote does not appear verbatim in the cited page text, and merges duplicate rule + LLM findings on the same clause type, page, and overlapping quote.
- **Field grounding check & AI Document Check**: Extracted values are compared against normalized page text and flagged for confirmation when ungrounded.
- **Safe UI rendering**: Document text and quotes are rendered as plain React text nodes (no `dangerouslySetInnerHTML`).
- **Legal language guard**: `sanitize_legal_language()` replaces `"illegal"` / `"unenforceable"` with `"review required"`.

---

## 6. Tamper-Evident Audit Log (Not a Blockchain)

- Every event is logged strictly server-side (public `POST /api/audit-log` was removed).
- Concurrent writes are serialized using PostgreSQL `pg_advisory_xact_lock` per workspace (SQLite mutex locally).
- Each row computes:
  ```text
  entry_hash = SHA-256(canonical_json({workspace_id, event_type, subject, summary, created_at, prev_hash}))
  ```
- **Privacy rule**: Raw document body text is **never** written to `audit_events`.
- **Retention**: `DELETE /api/settings/org/data` deletes documents and stored files but **preserves the audit chain** and appends a deletion event.
- `GET /api/audit-log/verify` walks the chain from genesis (`"0" * 64`) and pinpoints any modified or missing record.

---

## 7. Production Security Checklist

- [x] `ENVIRONMENT=production` enforces Supabase-only, `NullPool`, 4 MB cap, and rejects wildcard `*` CORS.
- [x] `Secure`, `SameSite=Lax`, and `HttpOnly` (`lg_session`) cookies configured behind HTTPS.
- [x] Strict `CORS_ORIGINS` set to `https://pay-parakh.vercel.app` with `PATCH` allowed.
- [x] Database-backed sessions and rate limits (no in-memory state across serverless cold starts).
- [x] Private Supabase Storage bucket (`public = FALSE`) accessed only via server-side `service_role`.
- [ ] Run Supabase migrations `003`, `004`, and `005` in the SQL Editor if not yet applied.
- [ ] Rotate any API keys previously used during testing, and confirm Google OAuth authorized origins include `https://pay-parakh.vercel.app`.
