from datetime import datetime, timezone
from typing import Literal

import pymupdf
from pydantic import BaseModel, Field, field_serializer

AuditEventType = Literal[
    "upload",
    "analysis",
    "correction",
    "accept",
    "dismiss",
    "export",
    "delete",
]


class AuditEventCreate(BaseModel):
    event_type: AuditEventType
    subject: str = Field(..., max_length=255)
    summary: str = Field(..., max_length=500)


class AuditEventOut(BaseModel):
    id: int
    workspace_id: str
    event_type: str
    subject: str
    summary: str
    prev_hash: str = ""
    entry_hash: str = ""
    created_at: datetime

    @field_serializer("created_at")
    def serialize_created_at(self, value: datetime) -> str:
        dt = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
        return dt.isoformat()


class ReportFindingItem(BaseModel):
    title: str
    category: str = "Audit"
    severity: str
    expected_value: str | None = None
    observed_value: str | None = None
    difference: str | None = None
    page: int | None = None
    source_text: str | None = None
    decision: str = "open"


class ExportReportRequest(BaseModel):
    report_title: str = "LedgerGuard Review Report"
    document_names: list[str] = Field(default_factory=list)
    findings: list[ReportFindingItem] = Field(default_factory=list)
    is_demo_data: bool = False


class VendorEmailFinding(BaseModel):
    title: str
    expected_value: str | None = None
    observed_value: str | None = None
    difference: str | None = None
    page: int | None = None


class DraftVendorEmailRequest(BaseModel):
    supplier_name: str | None = None
    invoice_number: str | None = None
    po_number: str | None = None
    findings: list[VendorEmailFinding] = Field(default_factory=list)


class DraftVendorEmailResponse(BaseModel):
    subject: str
    body: str
    generated_by: str = "template"
    notice: str = "Draft only — review before sending. LedgerGuard never sends emails automatically."


DISCLAIMER_TEXT = (
    "DISCLAIMER: This report is generated automatically for operational screening only. "
    "It is NOT legal or tax advice. All findings marked 'review required' should be "
    "verified by a qualified accountant, tax advisor, or lawyer before taking action."
)


def build_vendor_email_draft(payload: DraftVendorEmailRequest) -> DraftVendorEmailResponse:
    """Build a polite, deterministic vendor discrepancy email from audit findings (no LLM)."""
    supplier = (payload.supplier_name or "Team").strip()
    inv_num = (payload.invoice_number or "your recent invoice").strip()
    po_num = (payload.po_number or "our purchase order").strip()

    subject = f"Query regarding Invoice {inv_num} (Ref: PO {po_num})"

    bullet_lines: list[str] = []
    for idx, f in enumerate(payload.findings, start=1):
        parts: list[str] = [f"{idx}. {f.title}"]
        if f.expected_value:
            parts.append(f"Expected: {f.expected_value}")
        if f.observed_value:
            parts.append(f"Observed: {f.observed_value}")
        if f.difference:
            parts.append(f"Difference: {f.difference}")
        if f.page:
            parts.append(f"(Page {f.page})")
        bullet_lines.append(" | ".join(parts))

    findings_block = (
        "\n".join(bullet_lines)
        if bullet_lines
        else "- Please confirm all invoice totals and PO references match."
    )

    body = (
        f"Dear {supplier},\n\n"
        f"Thank you for submitting invoice {inv_num} referencing purchase order {po_num}. "
        f"During our internal review, we noticed the following discrepancy(ies) that need clarification before we process payment:\n\n"
        f"{findings_block}\n\n"
        f"Could you please review these items and share either a revised invoice or a supporting credit note/explanation at your earliest convenience?\n\n"
        f"Best regards,\n"
        f"Accounts Payable Team"
    )

    return DraftVendorEmailResponse(subject=subject, body=body)


def generate_review_report_pdf(payload: ExportReportRequest) -> bytes:
    """Generate a clean multi-page PDF review report using PyMuPDF."""
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    doc = pymupdf.open()
    try:
        margin_x = 40
        max_x = 555
        page_height = 842
        bottom_limit = page_height - 65

        def _draw_logo_header(p: pymupdf.Page, x: float, y_top: float) -> None:
            # Vector shield mark matching <Logo /> (blue fill, subtle lines, white check)
            shield = p.new_shape()
            shield.draw_polyline(
                [
                    (x + 12, y_top + 1),
                    (x + 22, y_top + 5),
                    (x + 22, y_top + 13),
                    (x + 18, y_top + 19),
                    (x + 12, y_top + 23),
                    (x + 6, y_top + 19),
                    (x + 2, y_top + 13),
                    (x + 2, y_top + 5),
                    (x + 12, y_top + 1),
                ]
            )
            shield.finish(fill=(0.184, 0.42, 1.0), color=(0.184, 0.42, 1.0), width=0.5)
            shield.commit()

            marks = p.new_shape()
            marks.draw_line((x + 7, y_top + 8.5), (x + 17, y_top + 8.5))
            marks.draw_line((x + 7, y_top + 11.5), (x + 13, y_top + 11.5))
            marks.finish(color=(1, 1, 1), width=1.1, lineCap=1)
            marks.commit()

            chk = p.new_shape()
            chk.draw_polyline(
                [
                    (x + 8.5, y_top + 15),
                    (x + 11.2, y_top + 17.8),
                    (x + 16.5, y_top + 12),
                ]
            )
            chk.finish(color=(1, 1, 1), width=1.6, lineCap=1, lineJoin=1)
            chk.commit()

            p.insert_text((x + 30, y_top + 16), "Ledger", fontsize=12.5, color=(0.043, 0.063, 0.149), fontname="hebo")
            p.insert_text((x + 72, y_top + 16), "Guard", fontsize=12.5, color=(0.184, 0.42, 1.0), fontname="hebo")

        def new_page(title_text: str) -> tuple[pymupdf.Page, float]:
            p = doc.new_page(width=595, height=page_height)
            _draw_logo_header(p, margin_x, 18)
            p.insert_text((margin_x + 126, 34), f"—  {title_text}", fontsize=11.5, color=(0.09, 0.14, 0.25))
            p.draw_line((margin_x, 48), (max_x, 48), color=(0.75, 0.78, 0.84), width=0.8)
            # Footer disclaimer on every page
            p.draw_line((margin_x, page_height - 54), (max_x, page_height - 54), color=(0.8, 0.82, 0.86), width=0.6)
            p.insert_textbox(
                pymupdf.Rect(margin_x, page_height - 48, max_x, page_height - 14),
                DISCLAIMER_TEXT,
                fontsize=7.2,
                color=(0.35, 0.37, 0.42),
                lineheight=1.25,
            )
            return p, 68.0

        page, y = new_page(payload.report_title)

        if payload.is_demo_data:
            banner = pymupdf.Rect(margin_x, y - 8, max_x, y + 14)
            page.draw_rect(banner, color=(0.75, 0.45, 0.0), fill=(1.0, 0.96, 0.88))
            page.insert_text(
                (margin_x + 8, y + 6),
                "DEMO DATA — SYNTHETIC DOCUMENTS USED FOR HACKATHON DEMONSTRATION",
                fontsize=8.5,
                color=(0.55, 0.25, 0.0),
            )
            y += 28

        page.insert_text((margin_x, y), f"Report Date: {generated_at}", fontsize=9.5, color=(0.2, 0.24, 0.3))
        y += 16

        docs_label = ", ".join(payload.document_names) if payload.document_names else "None specified"
        rect = pymupdf.Rect(margin_x, y, max_x, y + 48)
        page.insert_textbox(
            rect,
            f"Documents Reviewed: {docs_label}",
            fontsize=9.5,
            color=(0.15, 0.18, 0.24),
            lineheight=1.3,
        )
        y += max(22, ((len(docs_label) // 78) + 1) * 14 + 8)

        page.insert_text(
            (margin_x, y),
            f"Total Findings: {len(payload.findings)}",
            fontsize=9.5,
            color=(0.1, 0.12, 0.18),
        )
        y += 18

        # Explicit disclaimer box at the top of the report as well
        disc_rect = pymupdf.Rect(margin_x, y, max_x, y + 36)
        page.draw_rect(disc_rect, color=(0.78, 0.8, 0.85), fill=(0.96, 0.97, 0.98))
        page.insert_textbox(
            pymupdf.Rect(margin_x + 8, y + 6, max_x - 8, y + 32),
            DISCLAIMER_TEXT,
            fontsize=7.8,
            color=(0.25, 0.28, 0.34),
            lineheight=1.25,
        )
        y += 48

        if not payload.findings:
            page.insert_text(
                (margin_x, y),
                "No findings recorded for the selected documents.",
                fontsize=10,
                color=(0.35, 0.38, 0.44),
            )
        else:
            for idx, f in enumerate(payload.findings, start=1):
                source_str = (f.source_text or "—").replace("\n", " ").strip()
                est_source_lines = max(1, (len(source_str) // 85) + 1)
                block_height = 80 + est_source_lines * 11

                if y + block_height > bottom_limit:
                    page, y = new_page(f"{payload.report_title} (continued)")

                box = pymupdf.Rect(margin_x, y, max_x, y + block_height)
                page.draw_rect(box, color=(0.82, 0.84, 0.88), fill=(1, 1, 1), width=0.6)

                header = f"{idx}. [{f.severity.upper()}] {f.title}"
                page.insert_textbox(
                    pymupdf.Rect(margin_x + 8, y + 6, max_x - 8, y + 22),
                    header,
                    fontsize=8.8,
                    color=(0.08, 0.12, 0.22),
                    lineheight=1.15,
                )

                meta_line = (
                    f"Category: {f.category}   |   Decision: {f.decision.upper()}   |   "
                    f"Page: {f.page if f.page is not None else '—'}"
                )
                page.insert_text(
                    (margin_x + 8, y + 32),
                    meta_line,
                    fontsize=8.0,
                    color=(0.2, 0.24, 0.34),
                )

                values_line = (
                    f"Expected: {f.expected_value or '—'}   |   "
                    f"Observed: {f.observed_value or '—'}   |   "
                    f"Difference: {f.difference or '—'}"
                )
                page.insert_text(
                    (margin_x + 8, y + 46),
                    values_line,
                    fontsize=8.0,
                    color=(0.25, 0.28, 0.35),
                )

                page.insert_textbox(
                    pymupdf.Rect(margin_x + 8, y + 54, max_x - 8, y + block_height - 4),
                    f"Source text: {source_str}",
                    fontsize=7.8,
                    color=(0.3, 0.33, 0.38),
                    lineheight=1.25,
                )

                y += block_height + 10

        return doc.tobytes()
    finally:
        doc.close()
