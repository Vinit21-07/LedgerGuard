from abc import ABC, abstractmethod
from pathlib import Path

import httpx
from fastapi import HTTPException, status

from app.config import Settings


class StorageBackend(ABC):
    """Abstract binary file store scoped by random UUID object keys."""

    @abstractmethod
    def put(self, key: str, data: bytes, content_type: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def get(self, key: str) -> bytes:
        raise NotImplementedError

    @abstractmethod
    def delete(self, key: str) -> None:
        raise NotImplementedError


class LocalStorageBackend(StorageBackend):
    """Default local filesystem storage under UPLOAD_DIR."""

    def __init__(self, upload_dir: Path) -> None:
        self.upload_dir = upload_dir

    def _resolve_safe(self, key: str) -> Path:
        base = self.upload_dir.resolve()
        candidate = (base / Path(key).name).resolve()
        if base not in candidate.parents and candidate != base:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid storage key.",
            )
        return candidate

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        path = self._resolve_safe(key)
        path.write_bytes(data)

    def get(self, key: str) -> bytes:
        path = self._resolve_safe(key)
        if not path.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Stored file not found.",
            )
        return path.read_bytes()

    def delete(self, key: str) -> None:
        path = self._resolve_safe(key)
        if path.exists():
            path.unlink(missing_ok=True)


class SupabaseStorageBackend(StorageBackend):
    """Private Supabase Storage bucket accessed ONLY with the backend service role key.

    Never exposes public URLs; all access flows through FastAPI endpoints protected
    by session authentication and organisation checks.
    """

    def __init__(
        self,
        supabase_url: str,
        service_role_key: str,
        bucket: str,
        client: httpx.Client | None = None,
    ) -> None:
        self.supabase_url = supabase_url.rstrip("/")
        self.service_role_key = service_role_key
        self.bucket = bucket.strip()
        self._client = client

    def _headers(self, content_type: str | None = None) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.service_role_key}",
            "apikey": self.service_role_key,
        }
        if content_type:
            headers["Content-Type"] = content_type
        return headers

    def _object_url(self, key: str) -> str:
        safe_key = Path(key).name
        return f"{self.supabase_url}/storage/v1/object/{self.bucket}/{safe_key}"

    def _request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str],
        content: bytes | None = None,
    ) -> httpx.Response:
        if self._client is not None:
            return self._client.request(method, url, headers=headers, content=content)
        with httpx.Client(timeout=20.0) as client:
            return client.request(method, url, headers=headers, content=content)

    def put(self, key: str, data: bytes, content_type: str) -> None:
        url = self._object_url(key)
        headers = self._headers(content_type)
        headers["x-upsert"] = "false"
        try:
            res = self._request("POST", url, headers=headers, content=data)
            res.raise_for_status()
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Failed to store file in private Supabase Storage ({type(exc).__name__}).",
            ) from exc

    def get(self, key: str) -> bytes:
        url = f"{self.supabase_url}/storage/v1/object/authenticated/{self.bucket}/{Path(key).name}"
        try:
            res = self._request("GET", url, headers=self._headers())
            if res.status_code == 404:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Stored file not found.",
                )
            res.raise_for_status()
            return res.content
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Failed to read file from private Supabase Storage ({type(exc).__name__}).",
            ) from exc

    def delete(self, key: str) -> None:
        url = self._object_url(key)
        try:
            res = self._request("DELETE", url, headers=self._headers())
            # Treat already-deleted object as idempotent success
            if res.status_code not in (200, 204, 404):
                res.raise_for_status()
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Failed to delete file from private Supabase Storage ({type(exc).__name__}).",
            ) from exc


def get_storage_backend(cfg: Settings) -> StorageBackend:
    """Return configured StorageBackend (defaults to local disk)."""
    if cfg.uses_supabase_storage:
        url = (cfg.SUPABASE_URL or "").strip()
        key = (cfg.SUPABASE_SERVICE_ROLE_KEY or "").strip()
        bucket = (cfg.SUPABASE_STORAGE_BUCKET or "").strip()
        if not url or not key or not bucket:
            raise RuntimeError(
                "STORAGE_BACKEND=supabase requires SUPABASE_URL, "
                "SUPABASE_SERVICE_ROLE_KEY, and SUPABASE_STORAGE_BUCKET in backend/.env."
            )
        return SupabaseStorageBackend(
            supabase_url=url,
            service_role_key=key,
            bucket=bucket,
        )
    return LocalStorageBackend(cfg.upload_path)
