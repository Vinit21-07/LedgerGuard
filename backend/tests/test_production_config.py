"""Tests for Vercel production configuration, serverless DB safety, cookies, and DB rate limits."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from app.config import Settings
from app.database import Base, build_engine, get_db
from app.config import get_settings
from app.google_auth import DbRateLimiter
from app.main import create_app
from tests.csrf_helper import attach_csrf_header

REPO_ROOT = Path(__file__).resolve().parents[2]


def _valid_prod_settings(**overrides) -> Settings:
    data = {
        "ENVIRONMENT": "production",
        "DATABASE_URL": "postgresql://postgres.ref:secret@aws-0-ap-south-1.pooler.supabase.com:5432/postgres",
        "STORAGE_BACKEND": "supabase",
        "SUPABASE_URL": "https://example.supabase.co",
        "SUPABASE_SERVICE_ROLE_KEY": "placeholder-service-key",
        "SUPABASE_STORAGE_BUCKET": "ledgerguard-documents",
        "CORS_ORIGINS": "https://app.example.com",
    }
    data.update(overrides)
    return Settings(**data)


def test_production_rejects_sqlite():
    cfg = _valid_prod_settings(DATABASE_URL="sqlite:///./ledgerguard.db")
    with pytest.raises(RuntimeError, match="SQLite is forbidden"):
        cfg.validate_production_settings()


def test_production_rejects_local_storage():
    cfg = _valid_prod_settings(STORAGE_BACKEND="local")
    with pytest.raises(RuntimeError, match="local uploads are forbidden"):
        cfg.validate_production_settings()


def test_production_rejects_missing_supabase_credentials():
    cfg = _valid_prod_settings(SUPABASE_SERVICE_ROLE_KEY="")
    with pytest.raises(RuntimeError, match="SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY"):
        cfg.validate_production_settings()


def test_production_rejects_wildcard_cors():
    cfg = _valid_prod_settings(CORS_ORIGINS="https://app.example.com, *")
    with pytest.raises(RuntimeError, match="Wildcard '\\*' is forbidden"):
        cfg.validate_production_settings()


def test_production_accepts_valid_supabase_config():
    cfg = _valid_prod_settings()
    assert cfg.is_production is True
    assert cfg.is_postgres is True
    assert cfg.uses_supabase_storage is True
    cfg.validate_production_settings()


def test_vercel_env_var_enables_production_mode():
    cfg = _valid_prod_settings(ENVIRONMENT="development", VERCEL="1")
    assert cfg.is_production is True
    assert cfg.effective_max_upload_bytes == 4 * 1024 * 1024


def test_upload_limit_capped_at_4mb_in_production():
    dev_cfg = Settings(ENVIRONMENT="development", MAX_UPLOAD_BYTES=10 * 1024 * 1024)
    prod_cfg = _valid_prod_settings(MAX_UPLOAD_BYTES=10 * 1024 * 1024)
    assert dev_cfg.effective_max_upload_bytes == 10 * 1024 * 1024
    assert prod_cfg.effective_max_upload_bytes == 4 * 1024 * 1024


def test_serverless_engine_uses_null_pool():
    from unittest.mock import patch

    with patch("app.database.create_engine") as mock_create_engine:
        build_engine(
            "postgresql://user:pass@aws-0-ap-south-1.pooler.supabase.com:5432/postgres",
            serverless=True,
        )
        mock_create_engine.assert_called_once()
        args, kwargs = mock_create_engine.call_args
        assert args[0].startswith("postgresql+psycopg://")
        assert kwargs.get("poolclass") is NullPool
        assert kwargs.get("pool_pre_ping") is True


def test_db_rate_limiter_persists_across_instances(tmp_path: Path):
    db_path = tmp_path / "rl.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    try:
        # Simulate two separate serverless instances sharing the same database
        instance_a = DbRateLimiter(max_attempts=3, window_seconds=60)
        instance_b = DbRateLimiter(max_attempts=3, window_seconds=60)

        with SessionLocal() as db:
            assert instance_a.check_and_record(db, "1.2.3.4:a@b.com")[0] is True
        with SessionLocal() as db:
            assert instance_b.check_and_record(db, "1.2.3.4:a@b.com")[0] is True
        with SessionLocal() as db:
            assert instance_a.check_and_record(db, "1.2.3.4:a@b.com")[0] is True
        with SessionLocal() as db:
            allowed, retry_after = instance_b.check_and_record(db, "1.2.3.4:a@b.com")
            assert allowed is False
            assert retry_after >= 1
    finally:
        engine.dispose()


def test_production_sets_secure_session_and_csrf_cookies(tmp_path: Path):
    db_path = tmp_path / "prod_cookie.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    prod_cfg = _valid_prod_settings()
    app = create_app()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    def override_get_settings():
        return prod_cfg

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = override_get_settings

    try:
        with TestClient(app, base_url="https://testserver") as client:
            attach_csrf_header(client)
            res = client.post("/api/auth/demo")
            assert res.status_code == 200
            set_cookies = [v.lower() for k, v in res.headers.multi_items() if k.lower() == "set-cookie"]
            assert any("lg_session=" in c and "httponly" in c and "secure" in c for c in set_cookies)
            assert any("lg_csrf=" in c and "secure" in c for c in set_cookies)

            health = client.get("/api/health")
            assert health.status_code == 200
            assert health.json()["limits"]["max_upload_bytes"] == 4 * 1024 * 1024

            logout = client.post("/api/auth/logout")
            assert logout.status_code == 204
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_migration_enables_rls_on_auth_rate_limits():
    sql_path = REPO_ROOT / "backend" / "migrations" / "001_initial_schema.sql"
    sql = sql_path.read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS auth_rate_limits" in sql
    assert "ix_auth_rate_limits_key_ts" in sql
    assert "ALTER TABLE auth_rate_limits ENABLE ROW LEVEL SECURITY;" in sql
    assert "auth_rate_limits FROM anon;" in sql
    assert "auth_rate_limits FROM authenticated;" in sql


def test_vercel_configs_and_next_proxy_exist():
    backend_vercel = json.loads((REPO_ROOT / "backend" / "vercel.json").read_text(encoding="utf-8"))
    assert backend_vercel["builds"][0]["src"] == "api/index.py"
    assert backend_vercel["builds"][0]["use"] == "@vercel/python"
    assert (REPO_ROOT / "backend" / "api" / "index.py").exists()

    frontend_vercel = json.loads((REPO_ROOT / "frontend" / "vercel.json").read_text(encoding="utf-8"))
    assert frontend_vercel["framework"] == "nextjs"

    next_cfg = (REPO_ROOT / "frontend" / "next.config.mjs").read_text(encoding="utf-8")
    assert "rewrites()" in next_cfg
    assert "BACKEND_API_URL" in next_cfg
    assert 'source: "/api/:path*"' in next_cfg
    assert "devIndicators: false" in next_cfg

    deploy_doc = (REPO_ROOT / "docs" / "DEPLOY.md").read_text(encoding="utf-8")
    assert "DATABASE_URL" in deploy_doc
    assert "SUPABASE_SERVICE_ROLE_KEY" in deploy_doc
    assert "BACKEND_API_URL" in deploy_doc
