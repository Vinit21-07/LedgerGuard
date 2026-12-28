import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import AuthRateLimit

GOOGLE_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}
GOOGLE_TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"


class DbRateLimiter:
    """Serverless-safe database-backed sliding-window rate limiter.

    Stores attempt timestamps in `auth_rate_limits` so cold starts and multiple
    serverless instances share consistent rate-limit state with no in-memory state.
    """

    def __init__(self, max_attempts: int = 10, window_seconds: int = 60) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds

    def check_and_record(self, db: Session, key: str) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(seconds=self.window_seconds)

        # Prune expired rows for this key
        db.execute(
            delete(AuthRateLimit).where(
                AuthRateLimit.bucket_key == key,
                AuthRateLimit.created_at <= cutoff,
            )
        )

        count = db.execute(
            select(func.count(AuthRateLimit.id)).where(
                AuthRateLimit.bucket_key == key,
                AuthRateLimit.created_at > cutoff,
            )
        ).scalar_one()

        if count >= self.max_attempts:
            oldest = db.execute(
                select(func.min(AuthRateLimit.created_at)).where(
                    AuthRateLimit.bucket_key == key,
                    AuthRateLimit.created_at > cutoff,
                )
            ).scalar_one()
            if oldest is not None:
                if oldest.tzinfo is None:
                    oldest = oldest.replace(tzinfo=timezone.utc)
                elapsed = (now - oldest).total_seconds()
                retry_after = max(1, int(self.window_seconds - elapsed))
            else:
                retry_after = self.window_seconds
            db.commit()
            return False, retry_after

        db.add(AuthRateLimit(bucket_key=key, created_at=now))
        db.commit()
        return True, 0

    def reset(self, db: Session) -> None:
        db.execute(delete(AuthRateLimit))
        db.commit()


class LoginRateLimiter:
    """Simple in-memory sliding-window rate limiter for auth endpoints."""

    def __init__(self, max_attempts: int = 10, window_seconds: int = 60) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check_and_record(self, key: str) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        q = self._hits[key]
        while q and q[0] <= cutoff:
            q.popleft()
        if len(q) >= self.max_attempts:
            retry_after = max(1, int(self.window_seconds - (now - q[0])))
            return False, retry_after
        q.append(now)
        return True, 0

    def reset(self) -> None:
        self._hits.clear()


def verify_google_id_token(id_token: str, expected_client_id: str) -> dict[str, Any]:
    """Verify a Google Identity Services ID token strictly on the backend.

    Checks:
    - Token signature & integrity via Google's verification endpoint
    - Audience (`aud`) matches GOOGLE_CLIENT_ID from env
    - Issuer (`iss`) is accounts.google.com / https://accounts.google.com
    - Expiration (`exp`) is in the future
    - Email is verified (`email_verified`)

    Raises ValueError on any failed check.
    """
    if not expected_client_id or expected_client_id.startswith("your-id."):
        raise ValueError("Google Sign-In is not configured (missing real GOOGLE_CLIENT_ID).")

    if not id_token or len(id_token) < 20:
        raise ValueError("Invalid Google ID token.")

    try:
        with httpx.Client(timeout=10.0) as client:
            res = client.get(GOOGLE_TOKENINFO_URL, params={"id_token": id_token})
    except Exception as exc:
        raise ValueError(f"Could not contact Google token verification service ({type(exc).__name__}).") from exc

    if res.status_code != 200:
        raise ValueError("Google rejected the ID token signature or format.")

    claims = res.json()
    return validate_google_claims(claims, expected_client_id)


def validate_google_claims(claims: dict[str, Any], expected_client_id: str) -> dict[str, Any]:
    """Validate audience, issuer, expiry, and email verification on decoded Google claims."""
    aud = str(claims.get("aud") or "")
    if aud != expected_client_id:
        raise ValueError("Google ID token audience does not match GOOGLE_CLIENT_ID.")

    iss = str(claims.get("iss") or "")
    if iss not in GOOGLE_ISSUERS:
        raise ValueError("Google ID token issuer is invalid.")

    try:
        exp = int(claims.get("exp") or 0)
    except (TypeError, ValueError) as exc:
        raise ValueError("Google ID token expiry is invalid.") from exc

    if exp <= int(time.time()):
        raise ValueError("Google ID token has expired.")

    email_verified = claims.get("email_verified")
    if email_verified not in (True, "true", "True"):
        raise ValueError("Google account email is not verified.")

    email = str(claims.get("email") or "").strip().lower()
    if not email:
        raise ValueError("Google ID token is missing an email claim.")

    name = str(claims.get("name") or email.split("@")[0]).strip()
    return {"email": email, "name": name, "sub": str(claims.get("sub") or "")}
