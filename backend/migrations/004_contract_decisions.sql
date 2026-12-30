-- PayParakh — Migration 004: Persisted Contract Finding Decisions (accept / dismiss)
-- Safe to run on Supabase PostgreSQL via SQL Editor (idempotent).
-- For local SQLite, Base.metadata.create_all creates this table automatically.

BEGIN;

CREATE TABLE IF NOT EXISTS contract_finding_decisions (
    id SERIAL PRIMARY KEY,
    organization_id VARCHAR(64) NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    document_id VARCHAR(36) NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    clause_type VARCHAR(64) NOT NULL,
    finding_title VARCHAR(255) NOT NULL,
    page INTEGER,
    decision VARCHAR(16) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_contract_decision_key UNIQUE (document_id, clause_type, finding_title, page)
);

CREATE INDEX IF NOT EXISTS ix_contract_decisions_org_doc
    ON contract_finding_decisions (organization_id, document_id);

ALTER TABLE contract_finding_decisions ENABLE ROW LEVEL SECURITY;

COMMIT;
