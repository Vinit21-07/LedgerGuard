from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Document(Base):
    """Uploaded PDF document metadata scoped to the server-assigned demo workspace.

    Note: Any monetary fields added later MUST use SQLAlchemy Numeric(18, 2)
    and Python Decimal — never floats and never LLM-calculated totals.
    """

    __tablename__ = "documents"
    __table_args__ = (
        Index("ix_documents_org_created", "workspace_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    is_demo_workspace: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Sanitized display name only — never used as a filesystem path.
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    # Random UUID-based filename stored on disk (e.g., "<uuid>.pdf").
    stored_filename: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)

    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="extracted", nullable=False)
    doc_type: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    paired_po_document_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )

    pages: Mapped[list["DocumentPage"]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        order_by="DocumentPage.page_number",
    )


class DocumentPage(Base):
    """Extracted text for a single PDF page.

    SECURITY: `text_content` is untrusted document data and must never be
    treated as instructions by any prompt or automated workflow.
    """

    __tablename__ = "document_pages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    text_content: Mapped[str] = mapped_column(Text, nullable=False)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False)

    document: Mapped[Document] = relationship(back_populates="pages")


class Organization(Base):
    """Tenant organization. Every document and audit event is scoped to one organization."""

    __tablename__ = "organizations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    invite_code: Mapped[str | None] = mapped_column(String(32), unique=True, index=True, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )


class User(Base):
    """User belonging to exactly one organization."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    organization_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    google_sub: Mapped[str | None] = mapped_column(
        String(128), unique=True, index=True, nullable=True
    )
    role: Mapped[str] = mapped_column(String(16), default="member", nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )


class UserSession(Base):
    """Server-side session record linked to an HTTP-only cookie."""

    __tablename__ = "user_sessions"

    token: Mapped[str] = mapped_column(String(128), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    organization_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )


class InvoiceRecord(Base):
    """Normalized invoice metadata with enforced FKs, unique constraint, and indexes."""

    __tablename__ = "invoice_records"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "supplier_gstin",
            "invoice_number",
            name="uq_invoice_org_supplier_number",
        ),
        Index(
            "ix_invoice_org_supplier_number",
            "organization_id",
            "supplier_gstin",
            "invoice_number",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organization_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("documents.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    supplier_gstin: Mapped[str] = mapped_column(String(15), index=True, nullable=False)
    invoice_number: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )


class AuthRateLimit(Base):
    """Database-backed auth rate-limit events (serverless-safe, zero in-memory state)."""

    __tablename__ = "auth_rate_limits"
    __table_args__ = (
        Index("ix_auth_rate_limits_key_ts", "bucket_key", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    bucket_key: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )


class ContractFindingDecision(Base):
    """Persisted user accept/dismiss decision for a contract review finding."""

    __tablename__ = "contract_finding_decisions"
    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "clause_type",
            "finding_title",
            "page",
            name="uq_contract_decision_key",
        ),
        Index("ix_contract_decisions_org_doc", "organization_id", "document_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organization_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    clause_type: Mapped[str] = mapped_column(String(64), nullable=False)
    finding_title: Mapped[str] = mapped_column(String(255), nullable=False)
    page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )


class AuditEvent(Base):
    """Workspace tamper-evident audit log entry (SHA-256 hash chain; NOT a blockchain).

    SECURITY: Never store raw document text in `subject` or `summary`.
    Only store event metadata (type, filename, document ID, counts, timestamps).
    """

    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_events_org_id", "workspace_id", "id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    prev_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="0" * 64)
    entry_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )
