from pathlib import Path

import httpx
import pytest

from app.config import Settings
from app.database import normalize_database_url
from app.storage_service import (
    LocalStorageBackend,
    SupabaseStorageBackend,
    get_storage_backend,
)

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
MIGRATIONS_DIR = REPO_ROOT / "backend" / "migrations"


def test_default_fallback_is_sqlite_and_local_storage(tmp_path: Path):
    cfg = Settings(
        DATABASE_URL=f"sqlite:///{tmp_path / 'local.db'}",
        STORAGE_BACKEND="local",
        UPLOAD_DIR=str(tmp_path / "uploads"),
    )
    assert cfg.is_sqlite is True
    assert cfg.is_postgres is False
    assert cfg.uses_supabase_storage is False

    backend = get_storage_backend(cfg)
    assert isinstance(backend, LocalStorageBackend)
    backend.put("abc.pdf", b"%PDF-1.4 demo", "application/pdf")
    assert backend.get("abc.pdf") == b"%PDF-1.4 demo"
    backend.delete("abc.pdf")
    assert not (tmp_path / "uploads" / "abc.pdf").exists()


def test_supabase_session_pooler_url_normalization():
    raw_pg = "postgresql://postgres.projref:secret@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
    assert normalize_database_url(raw_pg).startswith("postgresql+psycopg://")

    raw_old = "postgres://postgres.projref:secret@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
    assert normalize_database_url(raw_old).startswith("postgresql+psycopg://")

    cfg = Settings(DATABASE_URL=raw_pg)
    assert cfg.is_postgres is True
    assert cfg.is_sqlite is False


def test_supabase_storage_requires_service_key_and_url():
    cfg = Settings(
        STORAGE_BACKEND="supabase",
        SUPABASE_URL="",
        SUPABASE_SERVICE_ROLE_KEY="",
    )
    with pytest.raises(RuntimeError, match="SUPABASE_SERVICE_ROLE_KEY"):
        get_storage_backend(cfg)


def test_supabase_storage_private_upload_read_and_delete():
    seen_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append(request)
        if request.method == "POST":
            return httpx.Response(200, json={"Key": "ledgerguard-documents/test.pdf"})
        if request.method == "GET":
            return httpx.Response(200, content=b"%PDF-1.4 private")
        if request.method == "DELETE":
            return httpx.Response(204)
        return httpx.Response(405)

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as client:
        store = SupabaseStorageBackend(
            supabase_url="https://demo-proj.supabase.co",
            service_role_key="test-service-role-placeholder",
            bucket="ledgerguard-documents",
            client=client,
        )
        store.put("test.pdf", b"%PDF-1.4 private", "application/pdf")
        data = store.get("test.pdf")
        store.delete("test.pdf")

    assert data == b"%PDF-1.4 private"
    assert len(seen_requests) == 3

    # Verify private endpoints (never /public/) and server-side service role headers
    for req in seen_requests:
        assert "/public/" not in str(req.url)
        assert req.headers.get("authorization") == "Bearer test-service-role-placeholder"
        assert req.headers.get("apikey") == "test-service-role-placeholder"
    assert "/object/authenticated/" in str(seen_requests[1].url)


def test_migrations_enable_rls_on_all_tables_and_private_bucket():
    schema_sql = (MIGRATIONS_DIR / "001_initial_schema.sql").read_text(encoding="utf-8")
    bucket_sql = (MIGRATIONS_DIR / "002_private_storage_bucket.sql").read_text(encoding="utf-8")

    expected_tables = (
        "organizations",
        "users",
        "user_sessions",
        "documents",
        "document_pages",
        "invoice_records",
        "audit_events",
    )
    for table in expected_tables:
        assert f"CREATE TABLE IF NOT EXISTS {table}" in schema_sql
        assert f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;" in schema_sql

    assert "REVOKE ALL ON TABLE" in schema_sql
    assert "FROM anon" in schema_sql
    assert "FROM authenticated" in schema_sql

    # Private bucket check (public = FALSE)
    assert "FALSE" in bucket_sql
    assert "public = FALSE" in bucket_sql
    assert "ALTER TABLE storage.objects ENABLE ROW LEVEL SECURITY;" in bucket_sql


def test_service_role_key_never_appears_in_frontend_source():
    frontend_src = REPO_ROOT / "frontend" / "src"
    for path in frontend_src.rglob("*"):
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore").lower()
        assert "supabase_service_role_key" not in text, f"Found service key ref in {path}"
        assert "service_role" not in text, f"Found service_role ref in {path}"
