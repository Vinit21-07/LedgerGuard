import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.models import AuditEvent, Document, InvoiceRecord, Organization, User, UserSession
from app.storage_service import StorageBackend

SESSION_COOKIE_NAME = "lg_session"
CSRF_COOKIE_NAME = "lg_csrf"
CSRF_HEADER_NAME = "X-CSRF-Token"
SESSION_TTL_DAYS = 7
DEMO_ORG_TTL_HOURS = 24
DEMO_USER_EMAIL = "demo@payparakh.local"
DEMO_USER_NAME = "Demo Reviewer"
DEMO_ORG_NAME = "Demo MSME Workspace"


def generate_invite_code() -> str:
    """Generate a readable, high-entropy organisation invite code (e.g., LG-AB12-CD34)."""
    raw = secrets.token_hex(4).upper()
    return f"LG-{raw[:4]}-{raw[4:]}"


@dataclass(frozen=True)
class AuthContext:
    user: User
    organization: Organization
    session_token: str


def hash_password(password: str) -> str:
    """Hash a password using stdlib scrypt with a random 16-byte salt."""
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1)
    return f"scrypt${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a stored scrypt hash using constant-time comparison."""
    parts = stored_hash.split("$")
    if len(parts) != 3 or parts[0] != "scrypt":
        return False
    try:
        salt = bytes.fromhex(parts[1])
        expected = bytes.fromhex(parts[2])
    except ValueError:
        return False
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1)
    return hmac.compare_digest(derived, expected)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def ensure_demo_account(db: Session, cfg: Settings) -> tuple[Organization, User]:
    """Idempotently ensure the legacy demo organization exists with invite codes disabled."""
    org = db.execute(
        select(Organization).where(Organization.id == cfg.DEMO_WORKSPACE_ID)
    ).scalar_one_or_none()
    if org is None:
        org = Organization(
            id=cfg.DEMO_WORKSPACE_ID,
            name=DEMO_ORG_NAME,
            invite_code=None,
            is_demo=True,
        )
        db.add(org)
        db.commit()
        db.refresh(org)
    elif org.invite_code is not None:
        org.invite_code = None
        db.commit()
        db.refresh(org)

    user = db.execute(
        select(User).where(User.email == DEMO_USER_EMAIL)
    ).scalar_one_or_none()
    if user is None:
        user = User(
            id=str(uuid4()),
            organization_id=org.id,
            email=DEMO_USER_EMAIL,
            full_name=DEMO_USER_NAME,
            # Random unusable password so demo login is strictly via the dedicated one-click route
            password_hash=hash_password(secrets.token_urlsafe(32)),
            role="admin",
            is_demo=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    return org, user


def create_ephemeral_demo_account(db: Session) -> tuple[Organization, User]:
    """Create an isolated temporary demo organisation and user for a single demo session.

    Invite codes are strictly disabled (invite_code=None).
    """
    short_id = uuid4().hex
    org = Organization(
        id=f"demo-{short_id}",
        name=DEMO_ORG_NAME,
        invite_code=None,
        is_demo=True,
    )
    db.add(org)
    db.flush()

    user = User(
        id=str(uuid4()),
        organization_id=org.id,
        email=f"demo-{short_id[:16]}@demo.payparakh.local",
        full_name=DEMO_USER_NAME,
        password_hash=hash_password(secrets.token_urlsafe(32)),
        role="admin",
        is_demo=True,
    )
    db.add(user)
    db.commit()
    db.refresh(org)
    db.refresh(user)
    return org, user


def cleanup_expired_demo_orgs(
    db: Session,
    storage: StorageBackend | None = None,
    ttl_hours: int = DEMO_ORG_TTL_HOURS,
) -> int:
    """Expire and delete old demo organisations along with their users, sessions,
    documents, audit logs, invoice records, and stored files.
    """
    cutoff = datetime.now(timezone.utc) - timedelta(hours=ttl_hours)
    demo_orgs = (
        db.execute(select(Organization).where(Organization.is_demo.is_(True)))
        .scalars()
        .all()
    )
    expired = [org for org in demo_orgs if _as_utc(org.created_at) <= cutoff]
    if not expired:
        return 0

    deleted_count = 0
    for org in expired:
        org_docs = (
            db.execute(select(Document).where(Document.workspace_id == org.id))
            .scalars()
            .all()
        )
        for doc in org_docs:
            if storage is not None:
                try:
                    storage.delete(doc.stored_filename)
                except Exception:
                    pass
            db.delete(doc)

        db.execute(delete(AuditEvent).where(AuditEvent.workspace_id == org.id))
        db.execute(delete(InvoiceRecord).where(InvoiceRecord.organization_id == org.id))
        db.execute(delete(UserSession).where(UserSession.organization_id == org.id))
        db.execute(delete(User).where(User.organization_id == org.id))
        db.delete(org)
        deleted_count += 1

    db.commit()
    return deleted_count


def create_session(db: Session, user: User) -> str:
    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(days=SESSION_TTL_DAYS)
    sess = UserSession(
        token=token,
        user_id=user.id,
        organization_id=user.organization_id,
        expires_at=expires_at,
    )
    db.add(sess)
    db.commit()
    return token


def set_session_cookie(response: Response, token: str, *, secure: bool = False) -> None:
    csrf_token = secrets.token_urlsafe(24)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=secure,
        max_age=SESSION_TTL_DAYS * 24 * 3600,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,  # readable by frontend JS for double-submit CSRF header
        samesite="lax",
        secure=secure,
        max_age=SESSION_TTL_DAYS * 24 * 3600,
        path="/",
    )


def clear_session_cookie(response: Response, *, secure: bool = False) -> None:
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/", samesite="lax", secure=secure)
    response.delete_cookie(key=CSRF_COOKIE_NAME, path="/", samesite="lax", secure=secure)


def verify_csrf_token(request: Request) -> None:
    """Validate double-submit CSRF token on state-changing requests."""
    cookie_token = request.cookies.get(CSRF_COOKIE_NAME)
    header_token = request.headers.get(CSRF_HEADER_NAME)
    if not cookie_token or not header_token or not hmac.compare_digest(cookie_token, header_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF verification failed. Missing or invalid X-CSRF-Token header.",
        )


def get_current_session(
    request: Request,
    db: Session = Depends(get_db),
) -> AuthContext:
    """Resolve authenticated user and organization STRICTLY from the HTTP-only session cookie."""
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in.",
        )

    sess = db.execute(
        select(UserSession).where(UserSession.token == token)
    ).scalar_one_or_none()
    if sess is None or _as_utc(sess.expires_at) <= datetime.now(timezone.utc):
        if sess is not None:
            db.delete(sess)
            db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired or invalid. Please sign in again.",
        )

    user = db.execute(select(User).where(User.id == sess.user_id)).scalar_one_or_none()
    org = db.execute(
        select(Organization).where(Organization.id == sess.organization_id)
    ).scalar_one_or_none()
    if user is None or org is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session user or organization no longer exists.",
        )

    return AuthContext(user=user, organization=org, session_token=token)
