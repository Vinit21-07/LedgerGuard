# Deploying PayParakh on Vercel + Supabase

**Live Frontend:** https://pay-parakh.vercel.app  
**Live Backend API:** https://pay-parakh-api.vercel.app

This repository deploys as **two separate Vercel projects** backed by **Supabase PostgreSQL** and **private Supabase Storage**:

1. **Backend project** (`Root Directory: backend`) — FastAPI running as a Python serverless function (`backend/api/index.py` + `backend/vercel.json`) at `https://pay-parakh-api.vercel.app`.
2. **Frontend project** (`Root Directory: frontend`) — Next.js App Router app (`frontend/vercel.json`) at `https://pay-parakh.vercel.app` that proxies `/api/*` to the backend via `rewrites()` in `frontend/next.config.mjs` so cookies remain first-party.

In production (`ENVIRONMENT=production` or `VERCEL=1`), the backend enforces **strict Supabase-only mode**:
- SQLite is rejected at startup.
- Local disk uploads are rejected at startup.
- Wildcard `*` in `CORS_ORIGINS` is rejected at startup.
- Upload size is capped at **4 MB** (below Vercel's 4.5 MB serverless request body limit).
- Database connections use SQLAlchemy `NullPool` (serverless-safe).
- Authentication sessions (`user_sessions`) and auth/invite rate limits (`auth_rate_limits`) are stored in PostgreSQL — no in-memory state.
- Session and CSRF cookies are issued with `Secure`, `SameSite=Lax`, and `HttpOnly` (session cookie).

---

## Step 1: Prepare Supabase (Database + Private Storage)

1. Open your Supabase project (recommended region: Mumbai `ap-south-1`).
2. Copy the **Session Pooler** connection string (port `5432`) from **Project Settings → Database → Connection string → Session pooler**.
3. Run all SQL migrations **in order** using the Supabase SQL Editor (all are idempotent):
   - `backend/migrations/001_initial_schema.sql` — core tables (`organizations`, `users`, `user_sessions`, `documents`, `document_pages`, `invoice_records`, `audit_events`, `auth_rate_limits`), indexes, foreign keys, `ENABLE ROW LEVEL SECURITY`, and privilege revocation.
   - `backend/migrations/002_private_storage_bucket.sql` — creates the private storage bucket (`public = FALSE`).
   - `backend/migrations/003_document_type_and_po_pairing.sql` — adds `documents.doc_type`, `documents.paired_po_document_id`, and indexes.
   - `backend/migrations/004_contract_decisions.sql` — creates `contract_finding_decisions` table with unique constraint, index, and RLS.
   - `backend/migrations/005_user_google_sub.sql` — adds nullable `users.google_sub` + partial unique index for safe Google sign-in.
4. Verify in **Storage** that your bucket is marked **Private** (never public).
5. Note your project URL and **service_role** key from **Project Settings → API** (server-only; never add it to the frontend project).

---

## Step 2: Deploy the Backend Vercel Project (`https://pay-parakh-api.vercel.app`)

1. In Vercel, import this repository with **Root Directory** set to `backend`.
2. Vercel detects `backend/vercel.json` and builds `api/index.py` using `@vercel/python`.
3. Configure these **Environment Variables** (values set in Vercel only — never committed):
   - `ENVIRONMENT` = `production`
   - `DATABASE_URL` = Supabase Session Pooler PostgreSQL URL
   - `STORAGE_BACKEND` = `supabase`
   - `SUPABASE_URL`
   - `SUPABASE_SERVICE_ROLE_KEY` (server-only secret)
   - `SUPABASE_STORAGE_BUCKET`
   - `CORS_ORIGINS` = `https://pay-parakh.vercel.app` (exact origin, no trailing slash, no `*`)
   - `MAX_UPLOAD_BYTES` (capped to 4 MB automatically in production)
   - `MAX_PDF_PAGES` (default `20`)
   - `LLM_API_KEY` (optional)
   - `LLM_BASE_URL` (optional)
   - `LLM_MODEL` (optional)
   - `GOOGLE_CLIENT_ID` (optional)
4. Verify `GET https://pay-parakh-api.vercel.app/api/health` returns `status: "ok"` and `max_upload_bytes: 4194304`.

---

## Step 3: Deploy the Frontend Vercel Project (`https://pay-parakh.vercel.app`)

1. In Vercel, import this same repository with **Root Directory** set to `frontend`.
2. Framework Preset is **Next.js** (`frontend/vercel.json`).
3. Configure these **Environment Variables**:
   - `BACKEND_API_URL` = `https://pay-parakh-api.vercel.app`
   - `NEXT_PUBLIC_API_BASE_URL` = *(leave empty so browser calls stay same-origin `/api/*`)*
   - `NEXT_PUBLIC_GOOGLE_CLIENT_ID` (optional; same OAuth Client ID as backend `GOOGLE_CLIENT_ID`)
4. Deploy to `https://pay-parakh.vercel.app`.

---

## Step 4: Wire OAuth Settings (If Using Google Sign-In)

1. Open Google Cloud Console → **APIs & Services → Credentials → OAuth 2.0 Client ID**.
2. Add `https://pay-parakh.vercel.app` to **Authorized JavaScript origins**.
3. Ensure test users are listed under **Audience** if the OAuth consent screen is in Testing mode.

---

## Step 5: Smoke-Test Production

1. Open `https://pay-parakh.vercel.app` and verify the landing page loads.
2. Sign in (email/password, Google, or **Try demo**).
3. In DevTools → **Application → Cookies**, verify `lg_session` has `HttpOnly`, `Secure`, and `SameSite=Lax`, and `lg_csrf` has `Secure` and `SameSite=Lax`.
4. Upload a PDF/image/DOCX under 4 MB and verify extraction persists across refreshes.
5. Check `Vendors` (`/api/vendors`) loads without `404`.
6. Confirm a file larger than 4 MB is rejected cleanly.
7. Run **Verify integrity** on the Audit Log page.
