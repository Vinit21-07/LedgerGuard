from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Severity = Literal["critical", "high", "medium", "low", "info"]
DocType = Literal["po", "invoice"]


class LineItem(BaseModel):
    """Extracted line item. All monetary and quantity values use Decimal."""

    description: str
    quantity: Decimal
    unit_price: Decimal
    line_total: Decimal
    gst_rate: Decimal | None = None
    page: int | None = None
    source_text: str | None = None

    @field_validator("quantity", "unit_price")
    @classmethod
    def reject_negative_inputs(cls, v: Decimal) -> Decimal:
        if v < Decimal("0"):
            raise ValueError("Value cannot be negative.")
        return v

    @field_validator("gst_rate")
    @classmethod
    def reject_negative_line_gst_rate(cls, v: Decimal | None) -> Decimal | None:
        if v is not None and v < Decimal("0"):
            raise ValueError("GST rate cannot be negative.")
        return v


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

    @field_validator("gst_rate")
    @classmethod
    def reject_negative_gst_rate(cls, v: Decimal | None) -> Decimal | None:
        if v is not None and v < Decimal("0"):
            raise ValueError("GST rate cannot be negative.")
        return v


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
    # False for passive dashboard metric reads (Overview/Reports) so no audit event is logged.
    log_event: bool = True
    # True when re-running after manual field correction so server logs "correction".
    is_correction: bool = False


class ComparisonLineRow(BaseModel):
    """Side-by-side PO vs Invoice line item row computed with Decimal."""

    description: str
    po_description: str | None = None
    inv_description: str | None = None
    po_quantity: str | None = None
    inv_quantity: str | None = None
    qty_diff: str | None = None
    qty_mismatch: bool = False
    po_unit_price: str | None = None
    inv_unit_price: str | None = None
    unit_price_diff: str | None = None
    unit_price_mismatch: bool = False
    po_line_total: str | None = None
    inv_line_total: str | None = None
    line_total_diff: str | None = None
    line_total_mismatch: bool = False
    status: Literal["match", "mismatch", "invoice_only", "po_only"]


class ComparisonTotals(BaseModel):
    """PO vs Invoice totals comparison computed with Decimal."""

    po_subtotal: str | None = None
    inv_subtotal: str | None = None
    subtotal_diff: str | None = None
    subtotal_mismatch: bool = False
    po_tax_total: str | None = None
    inv_tax_total: str | None = None
    tax_total_diff: str | None = None
    tax_total_mismatch: bool = False
    po_grand_total: str | None = None
    inv_grand_total: str | None = None
    grand_total_diff: str | None = None
    grand_total_pct: str | None = None
    grand_total_mismatch: bool = False
    difference_direction: Literal["higher", "lower", "equal", "missing"] = "missing"


class AuditComparison(BaseModel):
    """Full side-by-side comparison payload computed strictly in the backend."""

    rows: list[ComparisonLineRow] = Field(default_factory=list)
    totals: ComparisonTotals = Field(default_factory=ComparisonTotals)


class AuditRunResponse(BaseModel):
    summary: AuditSummary
    findings: list[AuditFinding]
    po_data: ExtractedDocumentData
    invoice_data: ExtractedDocumentData
    comparison: AuditComparison | None = None
    paired_po_filename: str | None = None
    paired_po_number: str | None = None


class DemoPairResponse(BaseModel):
    label: str = "SYNTHETIC"
    po_document_id: str
    invoice_document_id: str
    po_data: ExtractedDocumentData
    invoice_data: ExtractedDocumentData
    audit: AuditRunResponse
