from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload

from app.audit_chain import GENESIS_HASH, compute_audit_entry_hash, verify_audit_chain
from app.audit_checks import run_invoice_po_audit
from app.audit_parser import parse_document_pages
from app.audit_schemas import (
    AuditRunRequest,
    AuditRunResponse,
    DemoPairResponse,
    ExtractedDocumentData,
)
from app.auth import (
    AuthContext,
    CSRF_COOKIE_NAME,
    CSRF_HEADER_NAME,
    SESSION_COOKIE_NAME,
    clear_session_cookie,
    create_session,
    ensure_demo_account,
    generate_invite_code,
    get_current_session,
    hash_password,
    set_session_cookie,
    verify_csrf_token,
    verify_password,
)
from app.config import Settings, get_settings
from app.google_auth import DbRateLimiter, verify_google_id_token
from app.contract_llm import call_optional_llm
from app.contract_review import run_contract_review
from app.contract_schemas import ContractReviewResponse
from app.contract_synthetic import generate_synthetic_vendor_agreement_pdf
from app.database import Base, SessionLocal, engine, get_db
from app.llm_extract import extract_with_fallback
from app.models import AuditEvent, Document, DocumentPage, Organization, User, UserSession
from app.pdf_service import read_upload_with_limit, validate_and_extract_pdf
from app.report_service import (
    AuditEventCreate,
    AuditEventOut,
    DraftVendorEmailRequest,
    DraftVendorEmailResponse,
    ExportReportRequest,
    build_vendor_email_draft,
    generate_review_report_pdf,
)
from app.schemas import DocumentDetailOut, DocumentSummaryOut, HealthLimits, HealthResponse
from app.storage_service import get_storage_backend
from app.synthetic_pdfs import generate_synthetic_invoice_pdf, generate_synthetic_po_pdf
from app.vision_extract import VISION_VERIFY_LABEL, extract_text_from_image_vision


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=1, max_length=160)
    organization_name: str | None = Field(default=None, max_length=160)
    invite_code: str | None = Field(default=None, max_length=32)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)


class GoogleAuthRequest(BaseModel):
    credential: str = Field(..., min_length=10)
    organization_name: str | None = Field(default=None, max_length=160)
    invite_code: str | None = Field(default=None, max_length=32)


class AuthUserOut(BaseModel):
    id: str
    email: str
    full_name: str
    organization_id: str
    organization_name: str
    role: str
    invite_code: str | None = None
    is_demo: bool


def _to_auth_user_out(user: User, org: Organization) -> AuthUserOut:
    return AuthUserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        organization_id=org.id,
        organization_name=org.name,
        role=user.role,
        invite_code=org.invite_code if user.role == "admin" else None,
        is_demo=user.is_demo or org.is_demo,
    )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    settings.validate_production_settings()
    if not settings.uses_supabase_storage:
        settings.upload_path.mkdir(parents=True, exist_ok=True)
    if settings.is_sqlite:
        Base.metadata.create_all(bind=engine)
        # Safe SQLite column additions for existing local DB files
        with engine.begin() as conn:
            for stmt in (
                "ALTER TABLE organizations ADD COLUMN invite_code VARCHAR(32)",
                "ALTER TABLE users ADD COLUMN role VARCHAR(16) NOT NULL DEFAULT 'member'",
            ):
                try:
                    conn.exec_driver_sql(stmt)
                except Exception:
                    pass
    if settings.is_sqlite:
        db = SessionLocal()
        try:
            ensure_demo_account(db, settings)
        finally:
            db.close()
    yield


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="LedgerGuard API",
        description="Contract and invoice risk-screening prototype for Indian MSMEs.",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Accept", CSRF_HEADER_NAME],
    )

    rate_limiter = DbRateLimiter(max_attempts=10, window_seconds=60)
    app.state.rate_limiter = rate_limiter

    CSRF_EXEMPT_PATHS = {
        "/api/auth/login",
        "/api/auth/register",
        "/api/auth/google",
        "/api/auth/demo",
    }

    @app.middleware("http")
    async def csrf_middleware(request: Request, call_next):
        if (
            request.method in {"POST", "PUT", "PATCH", "DELETE"}
            and request.url.path not in CSRF_EXEMPT_PATHS
            and SESSION_COOKIE_NAME in request.cookies
        ):
            try:
                verify_csrf_token(request)
            except HTTPException as exc:
                return JSONResponse(
                    status_code=exc.status_code,
                    content={"detail": exc.detail},
                )
        return await call_next(request)

    def _enforce_rate_limit(request: Request, db: Session, bucket_suffix: str = "") -> None:
        client_ip = request.client.host if request.client else "unknown"
        key = f"{client_ip}:{bucket_suffix.lower()}"
        allowed, retry_after = rate_limiter.check_and_record(db, key)
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many authentication attempts. Try again in {retry_after} seconds.",
                headers={"Retry-After": str(retry_after)},
            )

    def _resolve_org_and_role(
        db: Session,
        organization_name: str | None,
        invite_code: str | None,
        default_org_name: str,
    ) -> tuple[Organization, str, bool]:
        if invite_code and invite_code.strip():
            code = invite_code.strip().upper()
            org = db.execute(
                select(Organization).where(Organization.invite_code == code)
            ).scalar_one_or_none()
            if org is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Invalid organisation invite code.",
                )
            return org, "member", False

        org_name = (organization_name or "").strip() or default_org_name
        org = Organization(
            id=str(uuid4()),
            name=org_name,
            invite_code=generate_invite_code(),
            is_demo=False,
        )
        return org, "admin", True

    # --- Auth Endpoints (HTTP-only session cookies, CSRF, rate limit, roles) ---

    @app.post(
        "/api/auth/register",
        response_model=AuthUserOut,
        status_code=status.HTTP_201_CREATED,
        tags=["auth"],
    )
    def register(
        payload: RegisterRequest,
        request: Request,
        response: Response,
        db: Session = Depends(get_db),
        cfg: Settings = Depends(get_settings),
    ) -> AuthUserOut:
        normalized_email = payload.email.strip().lower()
        _enforce_rate_limit(request, db, normalized_email)

        existing = db.execute(
            select(User).where(User.email == normalized_email)
        ).scalar_one_or_none()
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )

        if not (payload.invite_code and payload.invite_code.strip()) and not (
            payload.organization_name and payload.organization_name.strip()
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Provide either an organisation name (to create) or an invite code (to join).",
            )

        org, role, is_new_org = _resolve_org_and_role(
            db,
            payload.organization_name,
            payload.invite_code,
            default_org_name=f"{payload.full_name.strip()}'s Organisation",
        )
        if is_new_org:
            db.add(org)
            db.flush()

        user = User(
            id=str(uuid4()),
            organization_id=org.id,
            email=normalized_email,
            full_name=payload.full_name.strip(),
            password_hash=hash_password(payload.password),
            role=role,
            is_demo=False,
        )
        db.add(user)
        db.commit()
        db.refresh(org)
        db.refresh(user)

        token = create_session(db, user)
        set_session_cookie(response, token, secure=cfg.is_production)
        return _to_auth_user_out(user, org)

    @app.post("/api/auth/login", response_model=AuthUserOut, tags=["auth"])
    def login(
        payload: LoginRequest,
        request: Request,
        response: Response,
        db: Session = Depends(get_db),
        cfg: Settings = Depends(get_settings),
    ) -> AuthUserOut:
        normalized_email = payload.email.strip().lower()
        _enforce_rate_limit(request, db, normalized_email)

        user = db.execute(
            select(User).where(User.email == normalized_email)
        ).scalar_one_or_none()
        if user is None or not verify_password(payload.password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )

        org = db.execute(
            select(Organization).where(Organization.id == user.organization_id)
        ).scalar_one()
        token = create_session(db, user)
        set_session_cookie(response, token, secure=cfg.is_production)
        return _to_auth_user_out(user, org)

    @app.post("/api/auth/google", response_model=AuthUserOut, tags=["auth"])
    def login_google(
        payload: GoogleAuthRequest,
        request: Request,
        response: Response,
        db: Session = Depends(get_db),
        cfg: Settings = Depends(get_settings),
    ) -> AuthUserOut:
        _enforce_rate_limit(request, db, "google")
        try:
            claims = verify_google_id_token(
                payload.credential, cfg.GOOGLE_CLIENT_ID or ""
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=str(exc),
            ) from exc

        email = claims["email"]
        user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
        if user is None:
            org, role, is_new_org = _resolve_org_and_role(
                db,
                payload.organization_name,
                payload.invite_code,
                default_org_name=f"{claims['name']}'s Organisation",
            )
            if is_new_org:
                db.add(org)
                db.flush()
            user = User(
                id=str(uuid4()),
                organization_id=org.id,
                email=email,
                full_name=claims["name"],
                password_hash=hash_password(str(uuid4())),
                role=role,
                is_demo=False,
            )
            db.add(user)
            db.commit()
            db.refresh(org)
            db.refresh(user)
        else:
            org = db.execute(
                select(Organization).where(Organization.id == user.organization_id)
            ).scalar_one()

        token = create_session(db, user)
        set_session_cookie(response, token, secure=cfg.is_production)
        return _to_auth_user_out(user, org)

    @app.post("/api/auth/invite/rotate", response_model=AuthUserOut, tags=["auth"])
    def rotate_invite_code(
        auth: AuthContext = Depends(get_current_session),
        db: Session = Depends(get_db),
    ) -> AuthUserOut:
        if auth.user.role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only organisation admins can rotate the invite code.",
            )
        auth.organization.invite_code = generate_invite_code()
        db.add(auth.organization)
        db.commit()
        db.refresh(auth.organization)
        return _to_auth_user_out(auth.user, auth.organization)

    @app.post("/api/auth/demo", response_model=AuthUserOut, tags=["auth"])
    def login_demo(
        response: Response,
        db: Session = Depends(get_db),
        cfg: Settings = Depends(get_settings),
    ) -> AuthUserOut:
        org, user = ensure_demo_account(db, cfg)
        token = create_session(db, user)
        set_session_cookie(response, token, secure=cfg.is_production)
        return _to_auth_user_out(user, org)

    @app.post("/api/auth/logout", status_code=status.HTTP_204_NO_CONTENT, tags=["auth"])
    def logout(
        response: Response,
        auth: AuthContext = Depends(get_current_session),
        db: Session = Depends(get_db),
        cfg: Settings = Depends(get_settings),
    ) -> None:
        sess = db.execute(
            select(UserSession).where(UserSession.token == auth.session_token)
        ).scalar_one_or_none()
        if sess is not None:
            db.delete(sess)
            db.commit()
        clear_session_cookie(response, secure=cfg.is_production)

    @app.get("/api/auth/me", response_model=AuthUserOut, tags=["auth"])
    def get_me(auth: AuthContext = Depends(get_current_session)) -> AuthUserOut:
        return _to_auth_user_out(auth.user, auth.organization)

    @app.get("/api/health", response_model=HealthResponse, tags=["system"])
    def health_check(cfg: Settings = Depends(get_settings)) -> HealthResponse:
        return HealthResponse(
            status="ok",
            service="ledgerguard-api",
            workspace_mode="demo",
            workspace_id=cfg.DEMO_WORKSPACE_ID,
            limits=HealthLimits(
                max_upload_bytes=cfg.effective_max_upload_bytes,
                max_pdf_pages=cfg.MAX_PDF_PAGES,
            ),
        )

    @app.post(
        "/api/documents/upload",
        response_model=DocumentDetailOut,
        status_code=status.HTTP_201_CREATED,
        tags=["documents"],
    )
    async def upload_document(
        file: UploadFile = File(...),
        auth: AuthContext = Depends(get_current_session),
        db: Session = Depends(get_db),
        cfg: Settings = Depends(get_settings),
    ) -> DocumentDetailOut:
        max_bytes = cfg.effective_max_upload_bytes
        raw_bytes = await read_upload_with_limit(file, max_bytes)

        storage = get_storage_backend(cfg)
        processed = validate_and_extract_pdf(
            raw_bytes=raw_bytes,
            original_filename=file.filename,
            upload_dir=cfg.upload_path,
            max_bytes=max_bytes,
            max_pages=cfg.MAX_PDF_PAGES,
            vision_caller=lambda img_bytes, mime: extract_text_from_image_vision(
                img_bytes, mime, cfg
            ),
            storage=storage,
        )

        # Organization ID is ALWAYS derived from the server session — never from client input.
        document = Document(
            id=processed.document_id,
            workspace_id=auth.organization.id,
            is_demo_workspace=auth.organization.is_demo,
            original_filename=processed.original_filename,
            stored_filename=processed.stored_filename,
            file_size_bytes=processed.file_size_bytes,
            page_count=processed.page_count,
            sha256_hash=processed.sha256_hash,
            status=processed.status,
            pages=[
                DocumentPage(
                    page_number=p.page_number,
                    text_content=p.text_content,
                    char_count=p.char_count,
                )
                for p in processed.pages
            ],
        )

        try:
            db.add(document)
            db.commit()
            db.refresh(document)
        except Exception:
            db.rollback()
            storage.delete(processed.stored_filename)
            raise

        _log_event(
            db,
            auth.organization.id,
            "upload",
            document.original_filename,
            f"Uploaded PDF ({document.page_count} pages, {document.file_size_bytes} bytes, stored as {document.stored_filename})",
        )

        stmt = (
            select(Document)
            .options(selectinload(Document.pages))
            .where(Document.id == document.id, Document.workspace_id == auth.organization.id)
        )
        saved_doc = db.execute(stmt).scalar_one()
        return DocumentDetailOut.model_validate(saved_doc)

    @app.get("/api/documents", response_model=list[DocumentSummaryOut], tags=["documents"])
    def list_documents(
        auth: AuthContext = Depends(get_current_session),
        db: Session = Depends(get_db),
    ) -> list[DocumentSummaryOut]:
        stmt = (
            select(Document)
            .where(Document.workspace_id == auth.organization.id)
            .order_by(desc(Document.created_at))
        )
        docs = db.execute(stmt).scalars().all()
        return [DocumentSummaryOut.model_validate(d) for d in docs]

    @app.get(
        "/api/documents/{document_id}",
        response_model=DocumentDetailOut,
        tags=["documents"],
    )
    def get_document(
        document_id: str,
        auth: AuthContext = Depends(get_current_session),
        db: Session = Depends(get_db),
    ) -> DocumentDetailOut:
        stmt = (
            select(Document)
            .options(selectinload(Document.pages))
            .where(
                Document.id == document_id,
                Document.workspace_id == auth.organization.id,
            )
        )
        doc = db.execute(stmt).scalar_one_or_none()
        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found.",
            )
        return DocumentDetailOut.model_validate(doc)

    @app.delete(
        "/api/documents/{document_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["documents"],
    )
    def delete_document(
        document_id: str,
        auth: AuthContext = Depends(get_current_session),
        db: Session = Depends(get_db),
        cfg: Settings = Depends(get_settings),
    ) -> None:
        stmt = select(Document).where(
            Document.id == document_id,
            Document.workspace_id == auth.organization.id,
        )
        doc = db.execute(stmt).scalar_one_or_none()
        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found.",
            )
        stored_filename = doc.stored_filename
        deleted_name = doc.original_filename
        db.delete(doc)
        db.commit()
        get_storage_backend(cfg).delete(stored_filename)
        _log_event(
            db,
            auth.organization.id,
            "delete",
            deleted_name,
            f"Deleted document {document_id}, stored PDF file, and extracted pages",
        )

    def _log_event(
        db: Session,
        workspace_id: str,
        event_type: str,
        subject: str,
        summary: str,
    ) -> AuditEvent:
        """Persist a metadata-only tamper-evident audit log event (hash-chained SHA-256)."""
        last_evt = db.execute(
            select(AuditEvent)
            .where(AuditEvent.workspace_id == workspace_id)
            .order_by(desc(AuditEvent.id))
            .limit(1)
        ).scalar_one_or_none()
        prev_hash = last_evt.entry_hash if last_evt and last_evt.entry_hash else GENESIS_HASH

        clean_type = event_type[:32]
        clean_subject = subject[:255]
        clean_summary = summary[:500]
        created_at = datetime.now(timezone.utc)
        entry_hash = compute_audit_entry_hash(
            workspace_id=workspace_id,
            event_type=clean_type,
            subject=clean_subject,
            summary=clean_summary,
            created_at=created_at,
            prev_hash=prev_hash,
        )

        evt = AuditEvent(
            workspace_id=workspace_id,
            event_type=clean_type,
            subject=clean_subject,
            summary=clean_summary,
            prev_hash=prev_hash,
            entry_hash=entry_hash,
            created_at=created_at,
        )
        db.add(evt)
        db.commit()
        db.refresh(evt)
        return evt

    def _save_pdf_bytes(
        raw_bytes: bytes,
        filename: str,
        db: Session,
        cfg: Settings,
        org_id: str,
        is_demo: bool,
    ) -> Document:
        storage = get_storage_backend(cfg)
        processed = validate_and_extract_pdf(
            raw_bytes=raw_bytes,
            original_filename=filename,
            upload_dir=cfg.upload_path,
            max_bytes=cfg.effective_max_upload_bytes,
            max_pages=cfg.MAX_PDF_PAGES,
            storage=storage,
        )
        document = Document(
            id=processed.document_id,
            workspace_id=org_id,
            is_demo_workspace=is_demo,
            original_filename=processed.original_filename,
            stored_filename=processed.stored_filename,
            file_size_bytes=processed.file_size_bytes,
            page_count=processed.page_count,
            sha256_hash=processed.sha256_hash,
            status="extracted",
            pages=[
                DocumentPage(
                    page_number=p.page_number,
                    text_content=p.text_content,
                    char_count=p.char_count,
                )
                for p in processed.pages
            ],
        )
        try:
            db.add(document)
            db.commit()
            db.refresh(document)
        except Exception:
            db.rollback()
            storage.delete(processed.stored_filename)
            raise

        stmt = (
            select(Document)
            .options(selectinload(Document.pages))
            .where(Document.id == document.id, Document.workspace_id == org_id)
        )
        saved = db.execute(stmt).scalar_one()
        _log_event(
            db,
            org_id,
            "upload",
            saved.original_filename,
            f"Stored PDF ({saved.page_count} pages, {saved.file_size_bytes} bytes, stored as {saved.stored_filename})",
        )
        return saved

    def _collect_existing_invoices(
        db: Session,
        org_id: str,
        exclude_doc_id: str | None = None,
    ) -> list[dict[str, str]]:
        stmt = (
            select(Document)
            .options(selectinload(Document.pages))
            .where(Document.workspace_id == org_id)
        )
        docs = db.execute(stmt).scalars().all()
        existing: list[dict[str, str]] = []
        for doc in docs:
            if exclude_doc_id and doc.id == exclude_doc_id:
                continue
            parsed = parse_document_pages(
                [(p.page_number, p.text_content) for p in doc.pages]
            )
            if parsed.doc_type == "invoice" and parsed.doc_number and parsed.supplier_gstin:
                existing.append(
                    {
                        "id": doc.id,
                        "doc_number": parsed.doc_number,
                        "supplier_gstin": parsed.supplier_gstin,
                    }
                )
        return existing

    @app.get(
        "/api/documents/{document_id}/extract",
        response_model=ExtractedDocumentData,
        tags=["audit"],
    )
    def extract_document_fields(
        document_id: str,
        auth: AuthContext = Depends(get_current_session),
        db: Session = Depends(get_db),
        cfg: Settings = Depends(get_settings),
    ) -> ExtractedDocumentData:
        stmt = (
            select(Document)
            .options(selectinload(Document.pages))
            .where(
                Document.id == document_id,
                Document.workspace_id == auth.organization.id,
            )
        )
        doc = db.execute(stmt).scalar_one_or_none()
        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found.",
            )
        pages = [(p.page_number, p.text_content) for p in doc.pages]
        result = extract_with_fallback(pages, cfg)
        if doc.status == "vision_extracted":
            result = result.model_copy(
                update={
                    "requires_confirmation": True,
                    "external_llm_used": True,
                    "external_llm_notice": (
                        f"{VISION_VERIFY_LABEL}. Content was extracted from an image or "
                        "scanned PDF using an external LLM vision provider. Confirm all fields before running checks."
                    ),
                    "extraction_status": VISION_VERIFY_LABEL,
                }
            )
        return result

    @app.post(
        "/api/audit/demo-pair",
        response_model=DemoPairResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["audit"],
    )
    def create_demo_pair(
        auth: AuthContext = Depends(get_current_session),
        db: Session = Depends(get_db),
        cfg: Settings = Depends(get_settings),
    ) -> DemoPairResponse:
        org_id = auth.organization.id
        po_doc = _save_pdf_bytes(
            generate_synthetic_po_pdf(), "SYNTHETIC_PO_2026_001.pdf", db, cfg, org_id, auth.organization.is_demo
        )
        inv_doc = _save_pdf_bytes(
            generate_synthetic_invoice_pdf(), "SYNTHETIC_INV_2026_001.pdf", db, cfg, org_id, auth.organization.is_demo
        )

        po_data = parse_document_pages(
            [(p.page_number, p.text_content) for p in po_doc.pages], doc_type="po"
        )
        inv_data = parse_document_pages(
            [(p.page_number, p.text_content) for p in inv_doc.pages], doc_type="invoice"
        )
        existing_invoices = _collect_existing_invoices(
            db, org_id, exclude_doc_id=inv_doc.id
        )
        audit = run_invoice_po_audit(
            po=po_data, invoice=inv_data, existing_invoices=existing_invoices
        )
        return DemoPairResponse(
            label="SYNTHETIC",
            po_document_id=po_doc.id,
            invoice_document_id=inv_doc.id,
            po_data=po_data,
            invoice_data=inv_data,
            audit=audit,
        )

    @app.post(
        "/api/audit/run",
        response_model=AuditRunResponse,
        tags=["audit"],
    )
    def run_audit(
        payload: AuditRunRequest,
        auth: AuthContext = Depends(get_current_session),
        db: Session = Depends(get_db),
    ) -> AuditRunResponse:
        existing_invoices = (
            payload.existing_invoices
            if payload.existing_invoices is not None
            else _collect_existing_invoices(
                db, auth.organization.id, exclude_doc_id=payload.invoice_document_id
            )
        )
        result = run_invoice_po_audit(
            po=payload.po_data,
            invoice=payload.invoice_data,
            existing_invoices=existing_invoices,
            approved_fuzzy_matches=payload.approved_fuzzy_matches,
        )
        _log_event(
            db,
            auth.organization.id,
            "analysis",
            payload.invoice_data.doc_number or "Invoice vs PO",
            f"Invoice vs PO audit completed ({result.summary.issues_count} findings, {result.summary.critical} critical, {result.summary.high} high)",
        )
        return result

    @app.post(
        "/api/contracts/demo",
        response_model=ContractReviewResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["contracts"],
    )
    def create_and_review_demo_contract(
        auth: AuthContext = Depends(get_current_session),
        db: Session = Depends(get_db),
        cfg: Settings = Depends(get_settings),
    ) -> ContractReviewResponse:
        org_id = auth.organization.id
        doc = _save_pdf_bytes(
            generate_synthetic_vendor_agreement_pdf(),
            "SYNTHETIC_VENDOR_AGREEMENT_2026.pdf",
            db,
            cfg,
            org_id,
            auth.organization.is_demo,
        )
        pages = [(p.page_number, p.text_content) for p in doc.pages]
        review = run_contract_review(
            document_id=doc.id,
            filename=doc.original_filename,
            pages=pages,
            label="SYNTHETIC",
            llm_caller=lambda p: call_optional_llm(p, cfg),
        )
        _log_event(
            db,
            org_id,
            "analysis",
            doc.original_filename,
            f"Contract review completed ({review.summary.total_findings} clauses flagged, llm_used={review.used_llm})",
        )
        return review

    @app.post(
        "/api/contracts/{document_id}/review",
        response_model=ContractReviewResponse,
        tags=["contracts"],
    )
    def review_uploaded_contract(
        document_id: str,
        auth: AuthContext = Depends(get_current_session),
        db: Session = Depends(get_db),
        cfg: Settings = Depends(get_settings),
    ) -> ContractReviewResponse:
        stmt = (
            select(Document)
            .options(selectinload(Document.pages))
            .where(
                Document.id == document_id,
                Document.workspace_id == auth.organization.id,
            )
        )
        doc = db.execute(stmt).scalar_one_or_none()
        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found.",
            )
        pages = [(p.page_number, p.text_content) for p in doc.pages]
        review = run_contract_review(
            document_id=doc.id,
            filename=doc.original_filename,
            pages=pages,
            label="SYNTHETIC" if "SYNTHETIC" in doc.original_filename.upper() else None,
            llm_caller=lambda p: call_optional_llm(p, cfg),
        )
        _log_event(
            db,
            auth.organization.id,
            "analysis",
            doc.original_filename,
            f"Contract review completed ({review.summary.total_findings} clauses flagged, llm_used={review.used_llm})",
        )
        return review

    @app.get("/api/audit-log", response_model=list[AuditEventOut], tags=["audit-log"])
    def get_audit_log(
        auth: AuthContext = Depends(get_current_session),
        db: Session = Depends(get_db),
    ) -> list[AuditEventOut]:
        stmt = (
            select(AuditEvent)
            .where(AuditEvent.workspace_id == auth.organization.id)
            .order_by(desc(AuditEvent.created_at), desc(AuditEvent.id))
            .limit(200)
        )
        events = db.execute(stmt).scalars().all()
        return [
            AuditEventOut(
                id=e.id,
                workspace_id=e.workspace_id,
                event_type=e.event_type,
                subject=e.subject,
                summary=e.summary,
                prev_hash=e.prev_hash,
                entry_hash=e.entry_hash,
                created_at=e.created_at,
            )
            for e in events
        ]

    @app.get("/api/audit-log/verify", tags=["audit-log"])
    def verify_audit_log(
        auth: AuthContext = Depends(get_current_session),
        db: Session = Depends(get_db),
    ) -> dict:
        """Verify integrity of the organization's tamper-evident SHA-256 hash chain."""
        events = (
            db.execute(
                select(AuditEvent)
                .where(AuditEvent.workspace_id == auth.organization.id)
                .order_by(AuditEvent.id.asc())
            )
            .scalars()
            .all()
        )
        return verify_audit_chain(list(events))

    @app.post(
        "/api/audit-log",
        response_model=AuditEventOut,
        status_code=status.HTTP_201_CREATED,
        tags=["audit-log"],
    )
    def create_audit_log_entry(
        payload: AuditEventCreate,
        auth: AuthContext = Depends(get_current_session),
        db: Session = Depends(get_db),
    ) -> AuditEventOut:
        e = _log_event(
            db,
            auth.organization.id,
            payload.event_type,
            payload.subject,
            payload.summary,
        )
        return AuditEventOut(
            id=e.id,
            workspace_id=e.workspace_id,
            event_type=e.event_type,
            subject=e.subject,
            summary=e.summary,
            prev_hash=e.prev_hash,
            entry_hash=e.entry_hash,
            created_at=e.created_at,
        )

    @app.post("/api/reports/export-pdf", tags=["reports"])
    def export_report_pdf(
        payload: ExportReportRequest,
        auth: AuthContext = Depends(get_current_session),
        db: Session = Depends(get_db),
    ) -> Response:
        pdf_bytes = generate_review_report_pdf(payload)
        _log_event(
            db,
            auth.organization.id,
            "export",
            payload.report_title,
            f"Exported PDF report covering {len(payload.document_names)} document(s) and {len(payload.findings)} finding(s)",
        )
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": 'attachment; filename="ledgerguard-review-report.pdf"'
            },
        )

    @app.post(
        "/api/audit/draft-email",
        response_model=DraftVendorEmailResponse,
        tags=["audit"],
    )
    def draft_vendor_email(
        payload: DraftVendorEmailRequest,
        _auth: AuthContext = Depends(get_current_session),
    ) -> DraftVendorEmailResponse:
        """Build a template-based vendor discrepancy email draft (no LLM, never sends)."""
        return build_vendor_email_draft(payload)

    DEMO_FILENAMES = (
        "SYNTHETIC_PO_2026_001.pdf",
        "SYNTHETIC_INV_2026_001.pdf",
        "SYNTHETIC_VENDOR_AGREEMENT_2026.pdf",
    )

    @app.post(
        "/api/demo/load",
        status_code=status.HTTP_201_CREATED,
        tags=["demo"],
    )
    def load_demo_data(
        auth: AuthContext = Depends(get_current_session),
        db: Session = Depends(get_db),
        cfg: Settings = Depends(get_settings),
    ) -> dict:
        """Replace earlier demo data only (never user uploads), then run real upload and analysis."""
        org_id = auth.organization.id
        is_demo = auth.organization.is_demo
        old_demo_docs = (
            db.execute(
                select(Document).where(
                    Document.workspace_id == org_id,
                    Document.original_filename.in_(DEMO_FILENAMES),
                )
            )
            .scalars()
            .all()
        )
        replaced_count = 0
        for old_doc in old_demo_docs:
            old_key = old_doc.stored_filename
            db.delete(old_doc)
            get_storage_backend(cfg).delete(old_key)
            replaced_count += 1
        if replaced_count > 0:
            db.commit()

        po_doc = _save_pdf_bytes(
            generate_synthetic_po_pdf(), "SYNTHETIC_PO_2026_001.pdf", db, cfg, org_id, is_demo
        )
        inv_doc = _save_pdf_bytes(
            generate_synthetic_invoice_pdf(), "SYNTHETIC_INV_2026_001.pdf", db, cfg, org_id, is_demo
        )
        contract_doc = _save_pdf_bytes(
            generate_synthetic_vendor_agreement_pdf(),
            "SYNTHETIC_VENDOR_AGREEMENT_2026.pdf",
            db,
            cfg,
            org_id,
            is_demo,
        )

        po_data = parse_document_pages(
            [(p.page_number, p.text_content) for p in po_doc.pages], doc_type="po"
        )
        inv_data = parse_document_pages(
            [(p.page_number, p.text_content) for p in inv_doc.pages], doc_type="invoice"
        )
        existing_invoices = _collect_existing_invoices(
            db, org_id, exclude_doc_id=inv_doc.id
        )
        audit = run_invoice_po_audit(
            po=po_data, invoice=inv_data, existing_invoices=existing_invoices
        )
        _log_event(
            db,
            org_id,
            "analysis",
            inv_doc.original_filename,
            f"Demo data invoice vs PO audit completed ({audit.summary.issues_count} findings)",
        )

        contract_review = run_contract_review(
            document_id=contract_doc.id,
            filename=contract_doc.original_filename,
            pages=[(p.page_number, p.text_content) for p in contract_doc.pages],
            label="SYNTHETIC",
            llm_caller=lambda p: call_optional_llm(p, cfg),
        )
        _log_event(
            db,
            org_id,
            "analysis",
            contract_doc.original_filename,
            f"Demo data contract review completed ({contract_review.summary.total_findings} clauses flagged)",
        )

        return {
            "label": "Demo data",
            "po_document_id": po_doc.id,
            "invoice_document_id": inv_doc.id,
            "contract_document_id": contract_doc.id,
            "invoice_audit_summary": audit.summary.model_dump(),
            "contract_review_summary": contract_review.summary.model_dump(),
        }

    @app.get("/api/samples/{sample_type}", tags=["samples"])
    def download_sample_pdf(sample_type: str) -> Response:
        """Download a labelled SYNTHETIC sample PDF for trying the app."""
        mapping = {
            "po": ("SYNTHETIC_PO_2026_001.pdf", generate_synthetic_po_pdf),
            "invoice": ("SYNTHETIC_INV_2026_001.pdf", generate_synthetic_invoice_pdf),
            "contract": ("SYNTHETIC_VENDOR_AGREEMENT_2026.pdf", generate_synthetic_vendor_agreement_pdf),
        }
        entry = mapping.get(sample_type.lower())
        if entry is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Unknown sample file. Choose: po, invoice, or contract.",
            )
        filename, gen_fn = entry
        pdf_bytes = gen_fn()
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.get("/api/settings/org", tags=["settings"])
    def get_org_settings(
        auth: AuthContext = Depends(get_current_session),
        db: Session = Depends(get_db),
    ) -> dict:
        """Return organisation details and member list scoped strictly to the session org."""
        members = (
            db.execute(
                select(User)
                .where(User.organization_id == auth.organization.id)
                .order_by(User.created_at.asc())
            )
            .scalars()
            .all()
        )
        return {
            "organization_id": auth.organization.id,
            "organization_name": auth.organization.name,
            "is_demo": auth.organization.is_demo,
            "role": auth.user.role,
            "invite_code": auth.organization.invite_code if auth.user.role == "admin" else None,
            "members": [
                {
                    "id": m.id,
                    "full_name": m.full_name,
                    "email": m.email,
                    "role": m.role,
                    "created_at": (
                        m.created_at.replace(tzinfo=timezone.utc)
                        if m.created_at.tzinfo is None
                        else m.created_at.astimezone(timezone.utc)
                    ).isoformat(),
                }
                for m in members
            ],
        }

    @app.delete("/api/settings/org/data", tags=["settings"])
    def delete_all_org_data(
        auth: AuthContext = Depends(get_current_session),
        db: Session = Depends(get_db),
        cfg: Settings = Depends(get_settings),
    ) -> dict:
        """Delete all documents, stored files, and audit logs for this org (admin only)."""
        if auth.user.role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only organisation admins can delete all organisation data.",
            )
        org_id = auth.organization.id
        docs = (
            db.execute(select(Document).where(Document.workspace_id == org_id))
            .scalars()
            .all()
        )
        deleted_docs = 0
        for d in docs:
            old_key = d.stored_filename
            db.delete(d)
            get_storage_backend(cfg).delete(old_key)
            deleted_docs += 1

        old_events = (
            db.execute(select(AuditEvent).where(AuditEvent.workspace_id == org_id))
            .scalars()
            .all()
        )
        for e in old_events:
            db.delete(e)
        db.commit()

        _log_event(
            db,
            org_id,
            "delete",
            auth.organization.name,
            f"Admin {auth.user.email} deleted all organisation data ({deleted_docs} document(s) removed)",
        )
        return {"deleted_documents": deleted_docs, "organization_id": org_id}

    return app


app = create_app()
