from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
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
    document_name: str = "General"
    title: str
    category: str = "Audit"
    severity: str
    expected_value: str | None = None
    observed_value: str | None = None
    difference: str | None = None
    page: int | None = None
    source_text: str | None = None
    explanation: str | None = None
    decision: str = "open"


class ExportReportRequest(BaseModel):
    report_title: str = "PayParakh Review Report"
    document_names: list[str] = Field(default_factory=list)
    document_ids: list[str] = Field(default_factory=list)
    use_server_data: bool = False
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
    notice: str = "Draft only — review before sending. PayParakh never sends emails automatically."


DISCLAIMER_TEXT = (
    "DISCLAIMER: This report is generated automatically for operational screening only. "
    "It is NOT legal or tax advice. All findings marked 'review required' should be "
    "verified by a qualified accountant, tax advisor, or lawyer before taking action."
)

_FONT_CANDIDATES: list[Path] = [
    # Bundled open-licensed font if placed at backend/app/fonts/NotoSans-Regular.ttf
    Path(__file__).resolve().parent / "fonts" / "NotoSans-Regular.ttf",
    # Common Linux Unicode fonts (Vercel / Docker)
    Path("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
    # Common Windows Unicode fonts
    Path(r"C:\Windows\Fonts\segoeui.ttf"),
    Path(r"C:\Windows\Fonts\arial.ttf"),
]


def _find_unicode_font_path() -> str | None:
    """Return path to the first available Unicode TTF font supporting ₹ and —."""
    for candidate in _FONT_CANDIDATES:
        if candidate.is_file():
            try:
                f = pymupdf.Font(fontfile=str(candidate))
                if f.has_glyph(0x20B9) and f.has_glyph(0x2014):
                    return str(candidate)
            except Exception:
                continue
    return None


def _wrap_text(text: str, max_chars: int = 92) -> list[str]:
    """Word-wrap text into lines without clipping."""
    cleaned = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    out: list[str] = []
    for para in cleaned.split("\n"):
        words = para.split()
        if not words:
            continue
        curr = words[0]
        for w in words[1:]:
            if len(curr) + 1 + len(w) <= max_chars:
                curr = f"{curr} {w}"
            else:
                out.append(curr)
                # Hard-break extraordinarily long single tokens
                while len(w) > max_chars:
                    out.append(w[:max_chars])
                    w = w[max_chars:]
                curr = w
        if curr:
            out.append(curr)
    return out or ["—"]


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
    """Generate a multi-page Unicode-safe PDF review report using PyMuPDF.

    - Embeds a Unicode TTF font (Noto Sans / DejaVu / system Unicode) so ₹ and — render properly.
    - Groups findings by document.
    - Separates passed checks (severity == 'info') and excludes them from 'Total Findings'.
    - Shows Expected, Observed, Difference, Explanation, and verbatim Source text separately.
    """
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    uni_font_path = _find_unicode_font_path()
    font_name = "uni" if uni_font_path else "helv"

    issue_findings = [f for f in payload.findings if f.severity.lower() != "info"]
    passed_checks = [f for f in payload.findings if f.severity.lower() == "info"]

    doc = pymupdf.open()
    try:
        margin_x = 40
        max_x = 555
        text_width = max_x - margin_x - 16
        page_height = 842
        bottom_limit = page_height - 68

        def _attach_font(p: pymupdf.Page) -> None:
            if uni_font_path:
                p.insert_font(fontname="uni", fontfile=uni_font_path)

        def _draw_logo_header(p: pymupdf.Page, x: float, y_top: float) -> None:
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

            p.insert_text((x + 30, y_top + 16), "Pay", fontsize=12.5, color=(0.043, 0.063, 0.149), fontname=font_name)
            p.insert_text((x + 54, y_top + 16), "Parakh", fontsize=12.5, color=(0.184, 0.42, 1.0), fontname=font_name)

        def new_page(title_text: str) -> tuple[pymupdf.Page, float]:
            p = doc.new_page(width=595, height=page_height)
            _attach_font(p)
            _draw_logo_header(p, margin_x, 18)
            p.insert_text(
                (margin_x + 116, 34),
                f"—  {title_text}",
                fontsize=10.5,
                color=(0.09, 0.14, 0.25),
                fontname=font_name,
            )
            p.draw_line((margin_x, 48), (max_x, 48), color=(0.75, 0.78, 0.84), width=0.8)
            # Footer disclaimer on every page
            p.draw_line((margin_x, page_height - 54), (max_x, page_height - 54), color=(0.8, 0.82, 0.86), width=0.6)
            p.insert_textbox(
                pymupdf.Rect(margin_x, page_height - 48, max_x, page_height - 14),
                DISCLAIMER_TEXT,
                fontsize=7.2,
                color=(0.35, 0.37, 0.42),
                fontname=font_name,
                lineheight=1.25,
            )
            return p, 68.0

        def _write_wrapped_lines(
            p: pymupdf.Page,
            x: float,
            y_pos: float,
            lines: list[str],
            fontsize: float,
            color: tuple[float, float, float],
            line_step: float = 11.0,
        ) -> float:
            for ln in lines:
                p.insert_text((x, y_pos), ln, fontsize=fontsize, color=color, fontname=font_name)
                y_pos += line_step
            return y_pos

        page, y = new_page(payload.report_title)

        if payload.is_demo_data:
            banner = pymupdf.Rect(margin_x, y - 8, max_x, y + 14)
            page.draw_rect(banner, color=(0.75, 0.45, 0.0), fill=(1.0, 0.96, 0.88))
            page.insert_text(
                (margin_x + 8, y + 6),
                "DEMO DATA — SYNTHETIC DOCUMENTS USED FOR DEMONSTRATION",
                fontsize=8.2,
                color=(0.55, 0.25, 0.0),
                fontname=font_name,
            )
            y += 28

        page.insert_text((margin_x, y), f"Report Date: {generated_at}", fontsize=9.2, color=(0.2, 0.24, 0.3), fontname=font_name)
        y += 15

        docs_label = ", ".join(payload.document_names) if payload.document_names else "None specified"
        doc_lines = _wrap_text(f"Documents Reviewed: {docs_label}", max_chars=88)
        y = _write_wrapped_lines(page, margin_x, y, doc_lines, 9.2, (0.15, 0.18, 0.24), line_step=12.5)
        y += 4

        page.insert_text(
            (margin_x, y),
            f"Total Findings: {len(issue_findings)}  (Passed checks excluded: {len(passed_checks)})",
            fontsize=9.2,
            color=(0.1, 0.12, 0.18),
            fontname=font_name,
        )
        y += 14

        # Explicit disclaimer box at the top of the report
        disc_lines = _wrap_text(DISCLAIMER_TEXT, max_chars=96)
        disc_h = len(disc_lines) * 10.5 + 12
        disc_rect = pymupdf.Rect(margin_x, y, max_x, y + disc_h)
        page.draw_rect(disc_rect, color=(0.78, 0.8, 0.85), fill=(0.96, 0.97, 0.98))
        _write_wrapped_lines(page, margin_x + 8, y + 12, disc_lines, 7.6, (0.25, 0.28, 0.34), line_step=10.5)
        y += disc_h + 14

        def _render_finding_card(f: ReportFindingItem, idx: int) -> None:
            nonlocal page, y
            header_lines = _wrap_text(f"{idx}. [{f.severity.upper()}] {f.title}", max_chars=86)
            meta_line = (
                f"Category: {f.category}  |  Decision: {f.decision.upper()}  |  "
                f"Page: {f.page if f.page is not None else '—'}"
            )
            val_lines = _wrap_text(
                f"Expected: {f.expected_value or '—'}  |  "
                f"Observed: {f.observed_value or '—'}  |  "
                f"Difference: {f.difference or '—'}",
                max_chars=90,
            )
            expl_lines = _wrap_text(f"Explanation: {f.explanation}", max_chars=92) if f.explanation else []
            src_lines = _wrap_text(f"Source text: {(f.source_text or '—').strip()}", max_chars=92)

            total_lines = (
                len(header_lines)
                + 1
                + len(val_lines)
                + len(expl_lines)
                + len(src_lines)
            )
            block_height = 18 + total_lines * 11.2

            if y + block_height > bottom_limit:
                page, y = new_page(f"{payload.report_title} (continued)")

            box = pymupdf.Rect(margin_x, y, max_x, y + block_height)
            page.draw_rect(box, color=(0.82, 0.84, 0.88), fill=(1, 1, 1), width=0.6)

            cy = y + 13
            cy = _write_wrapped_lines(page, margin_x + 8, cy, header_lines, 8.6, (0.08, 0.12, 0.22), line_step=11.0)
            page.insert_text((margin_x + 8, cy), meta_line, fontsize=7.8, color=(0.2, 0.24, 0.34), fontname=font_name)
            cy += 11.5
            cy = _write_wrapped_lines(page, margin_x + 8, cy, val_lines, 7.8, (0.18, 0.22, 0.3), line_step=11.0)
            if expl_lines:
                cy = _write_wrapped_lines(page, margin_x + 8, cy, expl_lines, 7.6, (0.25, 0.28, 0.35), line_step=10.8)
            _write_wrapped_lines(page, margin_x + 8, cy, src_lines, 7.6, (0.3, 0.33, 0.38), line_step=10.8)

            y += block_height + 9

        # Group issue findings by document
        if not issue_findings:
            page.insert_text(
                (margin_x, y),
                "No discrepancy findings recorded for the selected documents.",
                fontsize=9.5,
                color=(0.35, 0.38, 0.44),
                fontname=font_name,
            )
            y += 20
        else:
            grouped: dict[str, list[ReportFindingItem]] = defaultdict(list)
            for f in issue_findings:
                grouped[f.document_name or "General"].append(f)

            global_idx = 1
            for doc_name, items in grouped.items():
                if y + 36 > bottom_limit:
                    page, y = new_page(f"{payload.report_title} (continued)")
                page.draw_rect(
                    pymupdf.Rect(margin_x, y, max_x, y + 18),
                    color=(0.75, 0.8, 0.9),
                    fill=(0.93, 0.95, 0.99),
                    width=0.5,
                )
                page.insert_text(
                    (margin_x + 8, y + 12.5),
                    f"Document: {doc_name} ({len(items)} finding{'s' if len(items) != 1 else ''})",
                    fontsize=8.6,
                    color=(0.08, 0.14, 0.32),
                    fontname=font_name,
                )
                y += 24
                for item in items:
                    _render_finding_card(item, global_idx)
                    global_idx += 1

        # Separate Passed Checks section (excluded from Total Findings)
        if passed_checks:
            if y + 40 > bottom_limit:
                page, y = new_page(f"{payload.report_title} (continued)")
            page.draw_rect(
                pymupdf.Rect(margin_x, y, max_x, y + 18),
                color=(0.65, 0.85, 0.72),
                fill=(0.93, 0.98, 0.95),
                width=0.5,
            )
            page.insert_text(
                (margin_x + 8, y + 12.5),
                f"Passed Checks ({len(passed_checks)}) — excluded from Total Findings",
                fontsize=8.5,
                color=(0.06, 0.36, 0.18),
                fontname=font_name,
            )
            y += 24
            for p_idx, pf in enumerate(passed_checks, start=1):
                p_lines = _wrap_text(
                    f"{p_idx}. [PASSED] {pf.document_name}: {pf.title} — {pf.observed_value or pf.source_text or 'OK'}",
                    max_chars=94,
                )
                needed = len(p_lines) * 10.5 + 8
                if y + needed > bottom_limit:
                    page, y = new_page(f"{payload.report_title} (continued)")
                y = _write_wrapped_lines(page, margin_x + 6, y + 8, p_lines, 7.6, (0.12, 0.35, 0.2), line_step=10.5)
                y += 4

        return doc.tobytes()
    finally:
        doc.close()
