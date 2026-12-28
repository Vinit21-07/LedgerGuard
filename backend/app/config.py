from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment / .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Runtime environment: "development" (default, local SQLite/disk) or "production" (strict Supabase-only)
    ENVIRONMENT: str = "development"
    VERCEL: str | None = None

    # Server-only demo workspace (never accepted from client requests)
    DEMO_WORKSPACE_ID: str = "demo-workspace"

    # Database: defaults to local SQLite; set to Supabase PostgreSQL session pooler URL to enable Postgres
    DATABASE_URL: str = "sqlite:///./ledgerguard.db"
    UPLOAD_DIR: str = "./uploads"
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Storage: defaults to local disk; set STORAGE_BACKEND=supabase for private Supabase Storage
    STORAGE_BACKEND: str = "local"
    SUPABASE_URL: str | None = None
    # SERVER-ONLY secret: never expose in frontend or commit to git
    SUPABASE_SERVICE_ROLE_KEY: str | None = None
    SUPABASE_STORAGE_BUCKET: str = "ledgerguard-documents"

    MAX_UPLOAD_BYTES: int = 10 * 1024 * 1024  # 10 MB
    MAX_PDF_PAGES: int = 20

    # Optional LLM settings for contract review (app works fully without a key)
    LLM_API_KEY: str | None = None
    LLM_BASE_URL: str = "https://api.openai.com/v1"
    LLM_MODEL: str = "gpt-4o-mini"

    # Optional Google Identity Services OAuth Client ID
    GOOGLE_CLIENT_ID: str | None = None

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def upload_path(self) -> Path:
        return Path(self.UPLOAD_DIR)

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.strip().lower().startswith("sqlite")

    @property
    def is_postgres(self) -> bool:
        url = self.DATABASE_URL.strip().lower()
        return url.startswith("postgres://") or url.startswith("postgresql")

    @property
    def uses_supabase_storage(self) -> bool:
        return self.STORAGE_BACKEND.strip().lower() == "supabase"

    @property
    def is_production(self) -> bool:
        return (
            self.ENVIRONMENT.strip().lower() == "production"
            or bool((self.VERCEL or "").strip())
        )

    @property
    def effective_max_upload_bytes(self) -> int:
        # Vercel serverless request body limit is 4.5 MB; enforce 4 MB cap in production.
        if self.is_production:
            return min(self.MAX_UPLOAD_BYTES, 4 * 1024 * 1024)
        return self.MAX_UPLOAD_BYTES

    def validate_production_settings(self) -> None:
        """Fail fast in production if local/in-memory/insecure fallbacks are configured."""
        if not self.is_production:
            return
        if not self.is_postgres:
            raise RuntimeError(
                "Production requires Supabase PostgreSQL DATABASE_URL (SQLite is forbidden in production)."
            )
        if not self.uses_supabase_storage:
            raise RuntimeError(
                "Production requires STORAGE_BACKEND=supabase (local uploads are forbidden in production)."
            )
        if not (self.SUPABASE_URL or "").strip() or not (self.SUPABASE_SERVICE_ROLE_KEY or "").strip():
            raise RuntimeError(
                "Production requires SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in backend environment."
            )
        if "*" in self.cors_origins_list:
            raise RuntimeError(
                "Wildcard '*' is forbidden in CORS_ORIGINS in production."
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()
