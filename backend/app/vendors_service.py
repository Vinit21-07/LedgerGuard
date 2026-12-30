from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP

from pydantic import BaseModel, Field

from app.audit_checks import (
    check_duplicate_invoice,
    check_grand_total,
    check_gstins,
    check_line_totals,
    check_missing_fields,
    check_subtotal,
    check_tax_amounts,
    check_tax_regime,
)
from app.audit_parser import parse_document_pages
from app.doc_classifier import resolve_doc_type
from app.models import Document

TWO_PLACES = Decimal("0.01")
ZERO = Decimal("0.00")


def _q(val: Decimal) -> Decimal:
    return val.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def _norm_item(name: str) -> str:
    return " ".join(name.lower().strip().split())


class VendorInvoiceRow(BaseModel):
    document_id: str
    original_filename: str
    doc_number: str | None = None
    doc_date: str | None = None
    grand_total: str | None = None
    flagged_count: int = 0


class VendorPricePoint(BaseModel):
    doc_number: str | None = None
    doc_date: str | None = None
    unit_price: str


class VendorItemPriceHistory(BaseModel):
    description: str
    points: list[VendorPricePoint] = Field(default_factory=list)


class VendorPriceAlert(BaseModel):
    description: str
    previous_invoice_number: str | None = None
    previous_date: str | None = None
    previous_unit_price: str
    current_invoice_number: str | None = None
    current_date: str | None = None
    current_unit_price: str
    difference: str
    percent_change: str


class VendorSummaryOut(BaseModel):
    supplier_gstin: str | None = None
    gstin_key: str
    supplier_name: str
    invoice_count: int
    total_billed: str
    flagged_count: int
    price_alert_count: int
    invoices: list[VendorInvoiceRow] = Field(default_factory=list)
    price_alerts: list[VendorPriceAlert] = Field(default_factory=list)
    price_history: list[VendorItemPriceHistory] = Field(default_factory=list)


def _is_invoice_document(doc: Document) -> bool:
    pages = [(p.page_number, p.text_content) for p in doc.pages]
    return resolve_doc_type(doc.doc_type, pages) == "invoice"


def _sort_key(doc_date: str | None, created_at_iso: str) -> tuple[str, str]:
    # Sort chronologically by invoice date when present, then creation timestamp.
    return (doc_date or created_at_iso[:10], created_at_iso)


def build_vendor_summaries(docs: list[Document]) -> list[VendorSummaryOut]:
    """Group an organization's invoices by supplier GSTIN using Decimal-only math."""
    grouped: dict[str, list[tuple[Document, object]]] = defaultdict(list)

    parsed_entries = []
    for doc in docs:
        if not _is_invoice_document(doc):
            continue
        pages = [(p.page_number, p.text_content) for p in doc.pages]
        data = parse_document_pages(pages, doc_type="invoice")
        parsed_entries.append((doc, data))

    for doc, data in parsed_entries:
        raw_gstin = (data.supplier_gstin or "").strip().upper()
        key = raw_gstin if raw_gstin else "MISSING-GSTIN"
        grouped[key].append((doc, data))

    vendors: list[VendorSummaryOut] = []
    for gstin_key, entries in grouped.items():
        # Sort chronologically (oldest -> newest) to detect price increases over time.
        entries.sort(
            key=lambda pair: _sort_key(
                pair[1].doc_date,
                pair[0].created_at.isoformat() if pair[0].created_at else "",
            )
        )

        supplier_name = "Unknown supplier"
        total_billed = ZERO
        total_flagged = 0
        invoice_rows: list[VendorInvoiceRow] = []
        price_alerts: list[VendorPriceAlert] = []
        item_histories: dict[str, VendorItemPriceHistory] = {}
        last_item_state: dict[str, tuple[Decimal, str | None, str | None]] = {}
        seen_invoices: list[dict[str, str]] = []

        for doc, data in entries:
            if data.supplier_name and data.supplier_name.strip():
                supplier_name = data.supplier_name.strip()

            if data.grand_total is not None:
                total_billed += _q(data.grand_total)

            findings = []
            findings.extend(check_missing_fields(data))
            findings.extend(check_gstins(data))
            findings.extend(check_line_totals(data))
            findings.extend(check_subtotal(data))
            findings.extend(check_tax_regime(data))
            findings.extend(check_tax_amounts(data))
            findings.extend(check_grand_total(data))
            if seen_invoices:
                findings.extend(check_duplicate_invoice(data, seen_invoices))

            if data.doc_number and data.supplier_gstin:
                seen_invoices.append(
                    {
                        "id": doc.id,
                        "doc_number": data.doc_number,
                        "supplier_gstin": data.supplier_gstin,
                    }
                )

            inv_flagged = sum(1 for f in findings if f.severity != "info")
            total_flagged += inv_flagged

            invoice_rows.append(
                VendorInvoiceRow(
                    document_id=doc.id,
                    original_filename=doc.original_filename,
                    doc_number=data.doc_number,
                    doc_date=data.doc_date,
                    grand_total=f"{_q(data.grand_total):.2f}"
                    if data.grand_total is not None
                    else None,
                    flagged_count=inv_flagged,
                )
            )

            # Track unit-price changes over time and alert on increases vs previous invoice.
            for item in data.line_items:
                item_key = _norm_item(item.description)
                curr_price = _q(item.unit_price)

                if item_key not in item_histories:
                    item_histories[item_key] = VendorItemPriceHistory(
                        description=item.description.strip()
                    )
                item_histories[item_key].points.append(
                    VendorPricePoint(
                        doc_number=data.doc_number,
                        doc_date=data.doc_date,
                        unit_price=f"{curr_price:.2f}",
                    )
                )

                prev = last_item_state.get(item_key)
                if prev is not None:
                    prev_price, prev_num, prev_date = prev
                    if curr_price > prev_price:
                        diff = curr_price - prev_price
                        pct = (
                            f"{_q((diff / prev_price) * Decimal('100')):+.2f}%"
                            if prev_price != ZERO
                            else "N/A%"
                        )
                        price_alerts.append(
                            VendorPriceAlert(
                                description=item.description.strip(),
                                previous_invoice_number=prev_num,
                                previous_date=prev_date,
                                previous_unit_price=f"{prev_price:.2f}",
                                current_invoice_number=data.doc_number,
                                current_date=data.doc_date,
                                current_unit_price=f"{curr_price:.2f}",
                                difference=f"{diff:+.2f}",
                                percent_change=pct,
                            )
                        )

                last_item_state[item_key] = (curr_price, data.doc_number, data.doc_date)

        vendors.append(
            VendorSummaryOut(
                supplier_gstin=None if gstin_key == "MISSING-GSTIN" else gstin_key,
                gstin_key=gstin_key,
                supplier_name=supplier_name,
                invoice_count=len(entries),
                total_billed=f"{_q(total_billed):.2f}",
                flagged_count=total_flagged,
                price_alert_count=len(price_alerts),
                invoices=list(reversed(invoice_rows)),  # newest first for display
                price_alerts=price_alerts,
                price_history=list(item_histories.values()),
            )
        )

    vendors.sort(key=lambda v: (-v.price_alert_count, -v.flagged_count, v.supplier_name.lower()))
    return vendors
