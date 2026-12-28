-- LedgerGuard — Migration 002: Private Supabase Storage Bucket
-- Ensures the bucket is PRIVATE (public = false) and denies direct public/anon access.
-- All uploads/downloads/deletes are performed server-side by FastAPI using SUPABASE_SERVICE_ROLE_KEY.

BEGIN;

INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES (
    'ledgerguard-documents',
    'ledgerguard-documents',
    FALSE,
    10485760,
    ARRAY['application/pdf', 'image/png', 'image/jpeg']
)
ON CONFLICT (id) DO UPDATE SET
    public = FALSE,
    file_size_limit = EXCLUDED.file_size_limit,
    allowed_mime_types = EXCLUDED.allowed_mime_types;

-- Ensure RLS is enabled on storage.objects (default in Supabase).
ALTER TABLE storage.objects ENABLE ROW LEVEL SECURITY;

-- Remove any accidental public policies for this bucket.
DROP POLICY IF EXISTS "ledgerguard_public_read" ON storage.objects;
DROP POLICY IF EXISTS "ledgerguard_public_write" ON storage.objects;

COMMIT;
