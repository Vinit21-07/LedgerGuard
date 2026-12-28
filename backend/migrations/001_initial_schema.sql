-- LedgerGuard — Migration 001: Initial PostgreSQL Schema + Row Level Security (RLS)
-- Safe to run on Supabase PostgreSQL via SQL Editor or scripts/run_migrations.py.
-- All application access goes through FastAPI (server-side session + org checks).
-- Direct public/anon/authenticated PostgREST access is blocked by RLS with zero permissive policies.

BEGIN;

CREATE TABLE IF NOT EXISTS organizations (
    id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(160) NOT NULL,
    invite_code VARCHAR(32) UNIQUE,
    is_demo BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_organizations_invite_code ON organizations (invite_code);

CREATE TABLE IF NOT EXISTS users (
    id VARCHAR(36) PRIMARY KEY,
    organization_id VARCHAR(64) NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    email VARCHAR(255) NOT NULL UNIQUE,
    full_name VARCHAR(160) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(16) NOT NULL DEFAULT 'member',
    is_demo BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_users_organization_id ON users (organization_id);
CREATE INDEX IF NOT EXISTS ix_users_email ON users (email);

CREATE TABLE IF NOT EXISTS user_sessions (
    token VARCHAR(128) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    organization_id VARCHAR(64) NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_user_sessions_user_id ON user_sessions (user_id);
CREATE INDEX IF NOT EXISTS ix_user_sessions_organization_id ON user_sessions (organization_id);

CREATE TABLE IF NOT EXISTS documents (
    id VARCHAR(36) PRIMARY KEY,
    workspace_id VARCHAR(64) NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    is_demo_workspace BOOLEAN NOT NULL DEFAULT TRUE,
    original_filename VARCHAR(255) NOT NULL,
    stored_filename VARCHAR(128) NOT NULL UNIQUE,
    file_size_bytes INTEGER NOT NULL,
    page_count INTEGER NOT NULL,
    sha256_hash VARCHAR(64) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'extracted',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_documents_workspace_id ON documents (workspace_id);
CREATE INDEX IF NOT EXISTS ix_documents_org_created ON documents (workspace_id, created_at);

CREATE TABLE IF NOT EXISTS document_pages (
    id SERIAL PRIMARY KEY,
    document_id VARCHAR(36) NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page_number INTEGER NOT NULL,
    text_content TEXT NOT NULL,
    char_count INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_document_pages_document_id ON document_pages (document_id);

CREATE TABLE IF NOT EXISTS invoice_records (
    id SERIAL PRIMARY KEY,
    organization_id VARCHAR(64) NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    document_id VARCHAR(36) NOT NULL UNIQUE REFERENCES documents(id) ON DELETE CASCADE,
    supplier_gstin VARCHAR(15) NOT NULL,
    invoice_number VARCHAR(64) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_invoice_org_supplier_number UNIQUE (organization_id, supplier_gstin, invoice_number)
);

CREATE INDEX IF NOT EXISTS ix_invoice_records_organization_id ON invoice_records (organization_id);
CREATE INDEX IF NOT EXISTS ix_invoice_records_supplier_gstin ON invoice_records (supplier_gstin);
CREATE INDEX IF NOT EXISTS ix_invoice_records_invoice_number ON invoice_records (invoice_number);
CREATE INDEX IF NOT EXISTS ix_invoice_org_supplier_number ON invoice_records (organization_id, supplier_gstin, invoice_number);

CREATE TABLE IF NOT EXISTS audit_events (
    id SERIAL PRIMARY KEY,
    workspace_id VARCHAR(64) NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    event_type VARCHAR(32) NOT NULL,
    subject VARCHAR(255) NOT NULL,
    summary VARCHAR(500) NOT NULL,
    prev_hash VARCHAR(64) NOT NULL DEFAULT repeat('0', 64),
    entry_hash VARCHAR(64) NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_audit_events_workspace_id ON audit_events (workspace_id);
CREATE INDEX IF NOT EXISTS ix_audit_events_event_type ON audit_events (event_type);
CREATE INDEX IF NOT EXISTS ix_audit_events_org_id ON audit_events (workspace_id, id);

CREATE TABLE IF NOT EXISTS auth_rate_limits (
    id SERIAL PRIMARY KEY,
    bucket_key VARCHAR(255) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_auth_rate_limits_bucket_key ON auth_rate_limits (bucket_key);
CREATE INDEX IF NOT EXISTS ix_auth_rate_limits_key_ts ON auth_rate_limits (bucket_key, created_at);

-- Enforce Row Level Security on every application table.
-- With no permissive policies for anon/authenticated roles, direct public access is denied by default.
ALTER TABLE organizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_pages ENABLE ROW LEVEL SECURITY;
ALTER TABLE invoice_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE auth_rate_limits ENABLE ROW LEVEL SECURITY;

-- Explicitly revoke direct privileges from public/anon/authenticated PostgREST roles if they exist.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        REVOKE ALL ON TABLE organizations, users, user_sessions, documents, document_pages, invoice_records, audit_events, auth_rate_limits FROM anon;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        REVOKE ALL ON TABLE organizations, users, user_sessions, documents, document_pages, invoice_records, audit_events, auth_rate_limits FROM authenticated;
    END IF;
END $$;

COMMIT;
