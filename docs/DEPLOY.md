# Deploying LedgerGuard on Vercel + Supabase

This repository deploys as **two separate Vercel projects** backed by **Supabase PostgreSQL** and **private Supabase Storage**:

1. **Backend project** (`Root Directory: backend`) — FastAPI running as a Python serverless function (`backend/api/index.py` + `backend/vercel.json`).
2. **Frontend project** (`Root Directory: frontend`) — Next.js App Router app (`frontend/vercel.json`) that proxies `/api/*` to the backend via `rewrites()` in `frontend/next.config.mjs` so cookies remain first-party.

In production (`ENVIRONMENT=production` or `VERCEL=1`), the backend enforces **strict Supabase-only mode**:
- SQLite is rejected at startup.
- Local disk uploads are rejected at startup.
- Wildcard `*` in `CORS_ORIGINS` is rejected at startup.
- Upload size is capped at **4 MB** (below Vercel's 4.5 MB serverless request body limit).
- Database connections use SQLAlchemy `NullPool` (serverless-safe).
- Authentication sessions (`user_sessions`) and auth rate limits (`auth_rate_limits`) are stored in PostgreSQL — no in-memory state.
- Session and CSRF cookies are issued with `Secure`, `SameSite=Lax`, and `HttpOnly` (session cookie).

---

## Step 1: Prepare Supabase (Database + Private Storage)

1. Create a Supabase project (choose a region close to your users, e.g., Mumbai `ap-south-1`).
2. Copy the **Session Pooler** connection string (port `5432`) from **Project Settings → Database → Connection string → Session pooler**.
3. Run both SQL migrations in order using the Supabase SQL Editor (or `python backend/scripts/run_migrations.py`):
   - `backend/migrations/001_initial_schema.sql` — creates all tables (`organizations`, `users`, `user_sessions`, `documents`, `document_pages`, `invoice_records`, `audit_events`, `auth_rate_limits`), indexes, foreign keys, `ENABLE ROW LEVEL SECURITY`, and revokes direct `anon`/`authenticated` privileges.
   - `backend/migrations/002_private_storage_bucket.sql` — creates the private storage bucket (`public = FALSE`).
4. Verify in **Storage** that your bucket is marked **Private** (never public).
5. Note your project URL and **service_role** key from **Project Settings → API** (server-only; never add it to the frontend project).

---

## Step 2: Deploy the Backend Vercel Project

1. In Vercel, click **Add New → Project** and import this repository.
2. Set **Root Directory** to `backend`.
3. Vercel detects `backend/vercel.json` and builds `api/index.py` using `@vercel/python`.
4. Add the following **Environment Variable names** (enter your real values in Vercel only — never commit them):
   - `ENVIRONMENT` (set to `production`)
   - `DATABASE_URL` (Supabase Session Pooler PostgreSQL URL)
   - `STORAGE_BACKEND` (set to `supabase`)
   - `SUPABASE_URL`
   - `SUPABASE_SERVICE_ROLE_KEY` (server-only secret)
   - `SUPABASE_STORAGE_BUCKET`
   - `CORS_ORIGINS` (exact production frontend origin, no `*`)
   - `DEMO_WORKSPACE_ID`
   - `MAX_UPLOAD_BYTES` (capped to 4 MB automatically in production)
   - `MAX_PDF_PAGES`
   - `LLM_API_KEY` (optional)
   - `LLM_BASE_URL` (optional)
   - `LLM_MODEL` (optional)
   - `GOOGLE_CLIENT_ID` (optional)
5. Deploy and copy the backend production URL (e.g., `https://<backend-project>.vercel.app`).
6. Verify `GET /api/health` returns `status: "ok"` and `max_upload_bytes: 4194304`.

---

## Step 3: Deploy the Frontend Vercel Project

1. In Vercel, click **Add New → Project** and import this same repository again.
2. Set **Root Directory** to `frontend`.
3. Framework Preset is **Next.js** (`frontend/vercel.json`).
4. Add the following **Environment Variable names**:
   - `BACKEND_API_URL` (the production URL of the backend Vercel project from Step 2; used server-side by `next.config.mjs` to proxy `/api/:path*`)
   - `NEXT_PUBLIC_API_BASE_URL` (leave **empty** or omit in production so browser requests use same-origin `/api/...`)
   - `NEXT_PUBLIC_GOOGLE_CLIENT_ID` (optional; same OAuth Client ID as backend `GOOGLE_CLIENT_ID`)
5. Deploy and copy the frontend production URL (e.g., `https://<frontend-project>.vercel.app`).

---

## Step 4: Wire Origin & OAuth Settings

1. In the **backend** Vercel project, ensure `CORS_ORIGINS` includes the exact frontend production URL (no trailing slash, no `*`), then redeploy if updated.
2. If using **Sign in with Google**, open Google Cloud Console → **APIs & Services → Credentials → OAuth 2.0 Client ID**:
   - Add your frontend production URL to **Authorized JavaScript origins**.
   - Ensure test users are listed under **Audience** if the OAuth consent screen is in Testing mode.

---

## Step 5: Smoke-Test Production

1. Open the frontend URL and verify the landing page loads.
2. Sign in (email/password, Google, or demo account).
3. In DevTools → **Application → Cookies**, verify `lg_session` has `HttpOnly`, `Secure`, and `SameSite=Lax`, and `lg_csrf` has `Secure` and `SameSite=Lax`.
4. Upload a small PDF (under 4 MB) and confirm it extracts text and persists across page refreshes (stored in Supabase Postgres + private Storage).
5. Verify a file larger than 4 MB is rejected cleanly with an error message.
6. Run **Verify integrity** on the Audit Log page.

---

## Local Development

Local development continues to work unchanged with SQLite and local uploads:
- Backend: copy `backend/.env.example` to `backend/.env` (keep `ENVIRONMENT=development`), then run `uvicorn app.main:app --reload --port 8010`.
- Frontend: copy `frontend/.env.example` to `frontend/.env.local` (with `NEXT_PUBLIC_API_BASE_URL=http://localhost:8010` and `BACKEND_API_URL=http://localhost:8010`), then run `npm run dev`.
