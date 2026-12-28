# LedgerGuard — Security Policy & Architecture

## 1. Security Model Overview

LedgerGuard handles sensitive commercial documents (invoices, purchase orders, vendor contracts) and applies defense-in-depth across authentication, authorization, file ingestion, AI boundaries, and auditability.

---

## 2. Authentication & Session Controls

| Threat | Mitigation | Implementation |
| --- | --- | --- |
| Password compromise via DB leak | Salted `scrypt` key derivation (`n=16384, r=8, p=1`, random 16-byte salt) | `backend/app/auth.py` |
| Timing attacks on password/token checks | Constant-time `hmac.compare_digest` | `backend/app/auth.py` |
| XSS stealing session tokens | Server-side opaque session tokens in `HttpOnly`, `SameSite=Lax` cookie (`lg_session`) | `backend/app/auth.py` |
| Cross-Site Request Forgery (CSRF) | Double-submit cookie (`lg_csrf`) matched against `X-CSRF-Token` header on all mutations (`POST`/`PUT`/`PATCH`/`DELETE`) | `backend/app/auth.py`, `backend/app/main.py`, `frontend/src/lib/api.ts` |
| Brute-force / credential stuffing | Sliding-window rate limiter (`10` attempts / `60s`, returns HTTP `429` + `Retry-After`) | `backend/app/google_auth.py`, `backend/app/main.py` |
| Forged Google Sign-In token | Backend validates token signature via Google's `tokeninfo` endpoint and strictly asserts `aud == GOOGLE_CLIENT_ID`, valid `iss`, unexpired `exp`, and `email_verified` | `backend/app/google_auth.py` |
| Stale sessions | Server checks `expires_at` on every request and deletes expired rows from `user_sessions` | `backend/app/auth.py` |

---

## 3. Multi-Tenant Isolation & Role-Based Access Control (RBAC)

- **Server-derived tenant scope**: Every protected route receives `auth: AuthContext = Depends(get_current_session)` and filters queries strictly by `auth.organization.id`. Request parameters such as `?workspace_id=` or `?organization_id=` are never trusted.
- **Role enforcement**:
  - `admin`: created automatically when registering a new organisation; can view/rotate the invite code (`POST /api/auth/invite/rotate`) and permanently delete all organisation data (`DELETE /api/settings/org/data`).
  - `member`: assigned when joining via invite code; cannot view or rotate invite codes (`403`) and cannot delete all organisation data (`403`).
- **Automated proof**: `backend/tests/test_auth_isolation.py`, `backend/tests/test_auth_extended.py`, and `backend/tests/test_auth_e2e.py` verify that Organisation B cannot list, read, extract, review, or delete Organisation A's or demo's data, even by guessing UUIDs.

---

## 4. File Upload & Parser Hardening

- **Magic-byte signature verification**: Only `%PDF-`, PNG (`\x89PNG\r\n\x1a\n`), and JPEG (`\xff\xd8\xff`) payloads are accepted.
- **Spoofed extension rejection**: Files whose declared extension contradicts their magic signature (e.g., PNG bytes uploaded as `invoice.pdf`) are rejected with HTTP `400`.
- **Bounded streaming reads**: Files are read in 64 KB chunks and rejected immediately if larger than `MAX_UPLOAD_BYTES` (default `10 MB`, HTTP `413`).
- **Page & encryption limits**: PDFs over `MAX_PDF_PAGES` (`20`) or password-protected/encrypted PDFs are rejected (`400`).
- **Safe storage**: Stored files receive random `uuid4().hex` filenames. The original filename is sanitized for display only and never used in filesystem paths (path-traversal tested).
- **Atomic cleanup**: If the database commit fails after saving a file, the newly written file is unlinked immediately.

---

## 5. Untrusted-Data & AI Safety Controls

- **Prompt-injection boundary**: All document text passed to optional LLM/vision endpoints is wrapped in `<UNTRUSTED_DOCUMENT>` delimiters with explicit system instructions never to follow commands inside document text.
- **No LLM arithmetic**: All totals, tax calculations, and variances are executed deterministically in Python `Decimal`.
- **Verbatim quote verification**: Contract review normalizes whitespace and **discards any LLM finding whose exact quote does not appear verbatim** in the cited page text.
- **Field grounding check**: Non-template invoice extraction compares every returned scalar and line-item value against normalized page text, highlighting ungrounded fields in amber and requiring explicit confirmation.
- **Safe UI rendering**: Extracted document text and quotes are rendered as plain React text nodes (`<pre>` / `<mark>`). `dangerouslySetInnerHTML` is never used.
- **Legal language guard**: `sanitize_legal_language()` replaces `"illegal"` and `"unenforceable"` with `"review required"`.

---

## 6. Tamper-Evident Audit Log (Not a Blockchain)

- Every logged event computes:
  ```text
  entry_hash = SHA-256(canonical_json({workspace_id, event_type, subject, summary, created_at, prev_hash}))
  ```
- Events are chained sequentially per organisation starting from genesis hash `"0" * 64`.
- **Privacy rule**: Raw document body text is **never** written to `audit_events`.
- `GET /api/audit-log/verify` walks the chain from genesis and pinpoints any modified or missing record.

---

## 7. Production Hardening Checklist

Before deploying outside localhost:
1. Set `secure=True` on `lg_session` and `lg_csrf` cookies behind HTTPS.
2. Rotate any API keys previously used during development/testing.
3. Replace local SQLite with managed PostgreSQL and restrict DB credentials.
4. Use Redis-backed distributed rate limiting across replicas.
5. Configure strict `CORS_ORIGINS` containing only production HTTPS origins.
6. Enable encrypted object storage and automated backup retention for `uploads/`.
7. Add Content Security Policy (CSP) and HSTS headers at the reverse proxy.
8. Verify Google OAuth authorized origins match the production domain.
