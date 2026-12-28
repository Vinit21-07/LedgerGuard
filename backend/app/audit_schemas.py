from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

Severity = Literal["critical", "high", "medium", "low", "info"]
DocType = Literal["po", "invoice"]


class LineItem(BaseModel):
    """Extracted line item. All monetary and quantity values use Decimal."""

    description: str
    quantity: Decimal
    unit_price: Decimal
    line_total: Decimal
    page: int | None = None
    source_text: str | None = None


class FieldProvenance(BaseModel):
    page: int | None = None
    source_text: str | None = None


class ExtractedDocumentData(BaseModel):
    """Structured fields extracted deterministically from a PO or Invoice PDF."""

    doc_type: DocType
    supplier_name: str | None = None
    supplier_gstin: str | None = None
    buyer_name: str | None = None
    buyer_gstin: str | None = None
    doc_number: str | None = None
    doc_date: str | None = None
    place_of_supply: str | None = None
    gst_rate: Decimal | None = None
    line_items: list[LineItem] = Field(default_factory=list)
    subtotal: Decimal | None = None
    cgst: Decimal | None = None
    sgst: Decimal | None = None
    igst: Decimal | None = None
    grand_total: Decimal | None = None
    # Provenance map: field name -> {page, source_text}
    provenance: dict[str, FieldProvenance] = Field(default_factory=dict)
    # Extraction metadata for template-first + optional LLM fallback
    extraction_method: Literal["template", "llm_fallback", "template_incomplete_no_llm"] = "template"
    requires_confirmation: bool = False
    external_llm_used: bool = False
    external_llm_notice: str | None = None
    extraction_status: str | None = None
    ungrounded_fields: list[str] = Field(default_factory=list)


class AuditFinding(BaseModel):
    """Single deterministic audit finding with full source citation."""

    code: str
    title: str
    severity: Severity
    expected_value: str | None = None
    observed_value: str | None = None
    difference: str | None = None
    page: int | None = None
    source_text: str | None = None
    note: str | None = None


class AuditSummary(BaseModel):
    total_findings: int
    critical: int
    high: int
    medium: int
    low: int
    info: int
    # Non-info findings (discrepancies requiring attention) vs passed checks (info)
    issues_count: int = 0
    passed_count: int = 0


class AuditRunRequest(BaseModel):
    po_document_id: str | None = None
    invoice_document_id: str | None = None
    po_data: ExtractedDocumentData
    invoice_data: ExtractedDocumentData
    # Optional list of existing invoices (used for unit tests or API overrides)
    existing_invoices: list[dict[str, str]] | None = None
    # Optional user-approved fuzzy matches: normalized_invoice_desc -> normalized_po_desc
    approved_fuzzy_matches: dict[str, str] = Field(default_factory=dict)


class AuditRunResponse(BaseModel):
    summary: AuditSummary
    findings: list[AuditFinding]
    po_data: ExtractedDocumentData
    invoice_data: ExtractedDocumentData


class DemoPairResponse(BaseModel):
    label: str = "SYNTHETIC"
    po_document_id: str
    invoice_document_id: str
    po_data: ExtractedDocumentData
    invoice_data: ExtractedDocumentData
    audit: AuditRunResponse
