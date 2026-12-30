-- Migration 005: Add nullable google_sub column to users for safe Google sign-in
-- Prevents linking Google logins to existing password accounts by email alone.
-- Safe to run multiple times (idempotent).

ALTER TABLE users
    ADD COLUMN IF NOT EXISTS google_sub VARCHAR(128);

CREATE UNIQUE INDEX IF NOT EXISTS ix_users_google_sub
    ON users (google_sub)
    WHERE google_sub IS NOT NULL;
