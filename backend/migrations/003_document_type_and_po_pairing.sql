-- PayParakh — Migration 003: Content-Based Document Type & Invoice-to-PO Pairing
-- Safe to run on Supabase PostgreSQL via SQL Editor (idempotent).
-- For local SQLite, lifespan runs safe ALTER TABLE statements automatically.

BEGIN;

ALTER TABLE documents
    ADD COLUMN IF NOT EXISTS doc_type VARCHAR(16);

ALTER TABLE documents
    ADD COLUMN IF NOT EXISTS paired_po_document_id VARCHAR(36)
    REFERENCES documents(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS ix_documents_doc_type ON documents (workspace_id, doc_type);
CREATE INDEX IF NOT EXISTS ix_documents_paired_po ON documents (paired_po_document_id);

COMMIT;
