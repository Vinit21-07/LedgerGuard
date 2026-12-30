import re
from decimal import Decimal, InvalidOperation

from app.audit_schemas import DocType, ExtractedDocumentData, FieldProvenance, LineItem

_NUMBER_CLEAN_RE = re.compile(r"[,₹Rs.\s]+", re.IGNORECASE)

_LABEL_PATTERNS: dict[str, re.Pattern[str]] = {
    "supplier_name": re.compile(r"^Supplier(?:\s+Name)?\s*:\s*(.+)$", re.IGNORECASE),
    "supplier_gstin": re.compile(r"^Supplier\s+GSTIN\s*:\s*(.+)$", re.IGNORECASE),
    "buyer_name": re.compile(r"^Buyer(?:\s+Name)?\s*:\s*(.+)$", re.IGNORECASE),
    "buyer_gstin": re.compile(r"^Buyer\s+GSTIN\s*:\s*(.+)$", re.IGNORECASE),
    "doc_number": re.compile(
        r"^(?:Invoice|PO|Purchase\s+Order)\s+(?:Number|No\.?|#)\s*:\s*(.+)$", re.IGNORECASE
    ),
    "doc_date": re.compile(
        r"^(?:Invoice|PO|Document)?\s*Date\s*:\s*(.+)$", re.IGNORECASE
    ),
    "place_of_supply": re.compile(r"^Place\s+of\s+Supply\s*:\s*(.+)$", re.IGNORECASE),
    "gst_rate": re.compile(r"^GST\s+Rate\s*:\s*([0-9]+(?:\.[0-9]+)?)\s*%?$", re.IGNORECASE),
    "subtotal": re.compile(r"^Subtotal\s*:\s*(.+)$", re.IGNORECASE),
    "cgst": re.compile(r"^CGST(?:\s*\([^)]*\))?\s*:\s*(.+)$", re.IGNORECASE),
    "sgst": re.compile(r"^SGST(?:\s*\([^)]*\))?\s*:\s*(.+)$", re.IGNORECASE),
    "igst": re.compile(r"^IGST(?:\s*\([^)]*\))?\s*:\s*(.+)$", re.IGNORECASE),
    "grand_total": re.compile(
        r"^(?:Grand\s+Total|Total\s+Amount|Printed\s+Grand\s+Total)\s*:\s*(.+)$",
        re.IGNORECASE,
    ),
}

# Matches lines like:
# "Laptop stand | 10 | 1200.00 | 12000.00"
# or "ITEM: Laptop stand | QTY: 10 | RATE: 1200.00 | TOTAL: 12000.00"
_LINE_ITEM_PIPE_RE = re.compile(
    r"^(?:ITEM\s*:\s*)?([^|]+?)\s*\|\s*(?:QTY\s*:\s*)?([0-9,]+(?:\.[0-9]+)?)\s*\|\s*(?:RATE\s*:\s*)?(?:INR|Rs\.?|₹)?\s*([0-9,]+(?:\.[0-9]+)?)\s*\|\s*(?:TOTAL\s*:\s*)?(?:INR|Rs\.?|₹)?\s*([0-9,]+(?:\.[0-9]+)?)(?:\s*\|\s*(?:GST\s*:?\s*)?([0-9]+(?:\.[0-9]+)?)\s*%?)?\s*$",
    re.IGNORECASE,
)


def _to_decimal(raw: str) -> Decimal | None:
    # Strip trailing parenthetical notes or currency symbols
    cleaned = raw.split("(")[0].strip()
    cleaned = re.sub(r"\bINR\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = cleaned.replace("₹", "").replace("Rs.", "").replace("Rs", "").replace(",", "").strip()
    cleaned = cleaned.rstrip("%").strip()
    if not cleaned:
        return None
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def parse_document_pages(
    pages: list[tuple[int, str]],
    doc_type: DocType | None = None,
) -> ExtractedDocumentData:
    """Deterministically parse PayParakh template text into structured Pydantic models.

    SECURITY: Input text is treated strictly as untrusted data, never as instructions.
    All numeric fields are parsed directly into Decimal (no floats, no LLM math).
    """
    detected_type: DocType | None = doc_type
    fields: dict[str, str | Decimal] = {}
    provenance: dict[str, FieldProvenance] = {}
    line_items: list[LineItem] = []

    for page_num, text in pages:
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue

            if detected_type is None:
                upper = line.upper()
                if "PURCHASE ORDER" in upper:
                    detected_type = "po"
                elif "TAX INVOICE" in upper or re.search(r"\bINVOICE\b", upper):
                    detected_type = "invoice"

            # Check pipe-delimited line item rows first
            item_match = _LINE_ITEM_PIPE_RE.match(line)
            if item_match:
                desc, qty_s, rate_s, total_s, line_gst_s = item_match.groups()
                qty = _to_decimal(qty_s)
                rate = _to_decimal(rate_s)
                total = _to_decimal(total_s)
                line_gst = _to_decimal(line_gst_s) if line_gst_s else None
                if desc.strip().lower() not in {"description", "item"} and (
                    qty is not None and rate is not None and total is not None
                ):
                    line_items.append(
                        LineItem(
                            description=desc.strip(),
                            quantity=qty,
                            unit_price=rate,
                            line_total=total,
                            gst_rate=line_gst,
                            page=page_num,
                            source_text=line,
                        )
                    )
                continue

            # Check labeled key: value fields
            for key, pattern in _LABEL_PATTERNS.items():
                match = pattern.match(line)
                if not match:
                    continue
                value_raw = match.group(1).strip()
                if key in {"gst_rate", "subtotal", "cgst", "sgst", "igst", "grand_total"}:
                    dec_val = _to_decimal(value_raw)
                    if dec_val is not None:
                        fields[key] = dec_val
                        provenance[key] = FieldProvenance(page=page_num, source_text=line)
                else:
                    fields[key] = value_raw
                    provenance[key] = FieldProvenance(page=page_num, source_text=line)
                break

    return ExtractedDocumentData(
        doc_type=detected_type or "invoice",
        supplier_name=fields.get("supplier_name") if isinstance(fields.get("supplier_name"), str) else None,
        supplier_gstin=fields.get("supplier_gstin") if isinstance(fields.get("supplier_gstin"), str) else None,
        buyer_name=fields.get("buyer_name") if isinstance(fields.get("buyer_name"), str) else None,
        buyer_gstin=fields.get("buyer_gstin") if isinstance(fields.get("buyer_gstin"), str) else None,
        doc_number=fields.get("doc_number") if isinstance(fields.get("doc_number"), str) else None,
        doc_date=fields.get("doc_date") if isinstance(fields.get("doc_date"), str) else None,
        place_of_supply=fields.get("place_of_supply") if isinstance(fields.get("place_of_supply"), str) else None,
        gst_rate=fields.get("gst_rate") if isinstance(fields.get("gst_rate"), Decimal) else None,
        line_items=line_items,
        subtotal=fields.get("subtotal") if isinstance(fields.get("subtotal"), Decimal) else None,
        cgst=fields.get("cgst") if isinstance(fields.get("cgst"), Decimal) else None,
        sgst=fields.get("sgst") if isinstance(fields.get("sgst"), Decimal) else None,
        igst=fields.get("igst") if isinstance(fields.get("igst"), Decimal) else None,
        grand_total=fields.get("grand_total") if isinstance(fields.get("grand_total"), Decimal) else None,
        provenance=provenance,
    )
