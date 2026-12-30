from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, field_serializer


def _serialize_utc(dt: datetime) -> str:
    """Guarantee SQLite naive datetimes are serialized as timezone-aware UTC ISO strings."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat()


class HealthLimits(BaseModel):
    max_upload_bytes: int
    max_pdf_pages: int


class HealthResponse(BaseModel):
    status: str
    service: str
    workspace_mode: str
    workspace_id: str
    limits: HealthLimits


class DocumentPageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    page_number: int
    text_content: str
    char_count: int


class DocumentSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    workspace_id: str
    is_demo_workspace: bool
    original_filename: str
    stored_filename: str
    file_size_bytes: int
    page_count: int
    sha256_hash: str
    status: str
    doc_type: str | None = None
    paired_po_document_id: str | None = None
    created_at: datetime

    @field_serializer("created_at")
    def serialize_created_at(self, value: datetime) -> str:
        return _serialize_utc(value)


class DocumentDetailOut(DocumentSummaryOut):
    pages: list[DocumentPageOut]
