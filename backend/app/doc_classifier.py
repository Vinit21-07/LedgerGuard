import re
from typing import Literal

from app.audit_schemas import ExtractedDocumentData

StoredDocType = Literal["po", "invoice", "contract", "unknown"]

_PO_REF_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(?:PO|Purchase\s+Order)\s+(?:Ref(?:erence)?|Number|No\.?|#)\s*[:\-]\s*([A-Za-z0-9\-/]+)", re.IGNORECASE),
    re.compile(r"Ref(?:erence)?\s+(?:PO|Purchase\s+Order)\s*[:\-]?\s*([A-Za-z0-9\-/]+)", re.IGNORECASE),
]

_CONTRACT_SIGNALS: list[re.Pattern[str]] = [
    re.compile(r"\bAGREEMENT\b", re.IGNORECASE),
    re.compile(r"\bINDEMNIFICAT(?:ION|E)\b", re.IGNORECASE),
    re.compile(r"\bLIMITATION\s+OF\s+LIABILITY\b", re.IGNORECASE),
    re.compile(r"\bCONFIDENTIALITY\b", re.IGNORECASE),
    re.compile(r"\bARBITRATION\b", re.IGNORECASE),
    re.compile(r"\bTERMINATION\s+NOTICE\b", re.IGNORECASE),
    re.compile(r"\bINTELLECTUAL\s+PROPERTY\b", re.IGNORECASE),
    re.compile(r"\bAUTO[\-\s]?RENEWAL\b", re.IGNORECASE),
]


def classify_document_content(pages: list[tuple[int, str]]) -> StoredDocType:
    """Deterministically classify a document strictly from its extracted text content.

    Never guesses from the filename.
    """
    full_text = "\n".join(text for _, text in pages).strip()
    if not full_text:
        return "unknown"

    upper = full_text.upper()

    # Check strong PO headings/labels before generic "invoice" mentions
    has_po_heading = bool(
        re.search(r"\bPURCHASE\s+ORDER\b", upper)
        or re.search(r"\bPO\s+(?:NUMBER|NO\.?|#)\s*:", upper)
    )
    has_inv_heading = bool(
        re.search(r"\bTAX\s+INVOICE\b", upper)
        or re.search(r"\bINVOICE\s+(?:NUMBER|NO\.?|#)\s*:", upper)
    )
    if has_po_heading and not has_inv_heading:
        return "po"
    if has_inv_heading:
        return "invoice"

    contract_hits = sum(1 for pat in _CONTRACT_SIGNALS if pat.search(full_text))
    if contract_hits >= 2:
        return "contract"

    if re.search(r"\bINVOICE\b", upper):
        return "invoice"
    if re.search(r"\bAGREEMENT\b|\bCONTRACT\b", upper):
        return "contract"
    if re.search(r"\bPURCHASE\s+ORDER\b", upper):
        return "po"
    return "unknown"


def extract_po_reference(pages: list[tuple[int, str]]) -> str | None:
    """Extract an explicit PO number reference printed on an invoice."""
    for _, text in pages:
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            for pat in _PO_REF_PATTERNS:
                m = pat.search(line)
                if m:
                    candidate = m.group(1).strip()
                    if candidate:
                        return candidate
    return None


def resolve_doc_type(stored_doc_type: str | None, pages: list[tuple[int, str]]) -> StoredDocType:
    """Use stored user/detected doc_type when valid; otherwise classify from content."""
    if stored_doc_type in {"po", "invoice", "contract", "unknown"}:
        return stored_doc_type  # type: ignore[return-value]
    return classify_document_content(pages)


def _norm_id(raw: str | None) -> str:
    return (raw or "").strip().upper()


def match_invoice_to_po(
    inv_doc_id: str,
    inv_filename: str,
    inv_paired_po_id: str | None,
    inv_data: ExtractedDocumentData,
    inv_po_ref: str | None,
    po_entries: list[dict],
) -> dict:
    """Match an invoice against POs strictly by:
    1. Stored user choice (paired_po_document_id)
    2. Explicit PO number reference (po_ref == po.doc_number)
    3. Supplier GSTIN (inv.supplier_gstin == po.supplier_gstin)

    If zero or multiple POs match, returns status='unmatched' or 'ambiguous' — never guesses.
    """
    po_by_id = {entry["id"]: entry for entry in po_entries}

    def _cand(entry: dict) -> dict:
        return {
            "id": entry["id"],
            "original_filename": entry["original_filename"],
            "doc_number": entry.get("doc_number"),
            "supplier_gstin": entry.get("supplier_gstin"),
        }

    # 1. Explicit stored user choice
    if inv_paired_po_id and inv_paired_po_id in po_by_id:
        chosen = po_by_id[inv_paired_po_id]
        return {
            "invoice_document_id": inv_doc_id,
            "invoice_filename": inv_filename,
            "invoice_number": inv_data.doc_number,
            "supplier_gstin": inv_data.supplier_gstin,
            "po_reference": inv_po_ref,
            "status": "matched",
            "match_reason": "user_selected",
            "paired_po_document_id": chosen["id"],
            "paired_po_filename": chosen["original_filename"],
            "paired_po_number": chosen.get("doc_number"),
            "candidates": [_cand(e) for e in po_entries],
        }

    # 2. Match by PO number reference
    norm_ref = _norm_id(inv_po_ref)
    if norm_ref:
        ref_matches = [e for e in po_entries if _norm_id(e.get("doc_number")) == norm_ref]
        if len(ref_matches) == 1:
            chosen = ref_matches[0]
            return {
                "invoice_document_id": inv_doc_id,
                "invoice_filename": inv_filename,
                "invoice_number": inv_data.doc_number,
                "supplier_gstin": inv_data.supplier_gstin,
                "po_reference": inv_po_ref,
                "status": "matched",
                "match_reason": "po_number",
                "paired_po_document_id": chosen["id"],
                "paired_po_filename": chosen["original_filename"],
                "paired_po_number": chosen.get("doc_number"),
                "candidates": [_cand(e) for e in ref_matches],
            }
        if len(ref_matches) > 1:
            return {
                "invoice_document_id": inv_doc_id,
                "invoice_filename": inv_filename,
                "invoice_number": inv_data.doc_number,
                "supplier_gstin": inv_data.supplier_gstin,
                "po_reference": inv_po_ref,
                "status": "ambiguous",
                "match_reason": "multiple_po_number_matches",
                "paired_po_document_id": None,
                "paired_po_filename": None,
                "paired_po_number": None,
                "candidates": [_cand(e) for e in ref_matches],
            }

    # 3. Match by supplier GSTIN
    norm_gstin = _norm_id(inv_data.supplier_gstin)
    if norm_gstin:
        gstin_matches = [e for e in po_entries if _norm_id(e.get("supplier_gstin")) == norm_gstin]
        if len(gstin_matches) == 1:
            chosen = gstin_matches[0]
            return {
                "invoice_document_id": inv_doc_id,
                "invoice_filename": inv_filename,
                "invoice_number": inv_data.doc_number,
                "supplier_gstin": inv_data.supplier_gstin,
                "po_reference": inv_po_ref,
                "status": "matched",
                "match_reason": "supplier_gstin",
                "paired_po_document_id": chosen["id"],
                "paired_po_filename": chosen["original_filename"],
                "paired_po_number": chosen.get("doc_number"),
                "candidates": [_cand(e) for e in gstin_matches],
            }
        if len(gstin_matches) > 1:
            return {
                "invoice_document_id": inv_doc_id,
                "invoice_filename": inv_filename,
                "invoice_number": inv_data.doc_number,
                "supplier_gstin": inv_data.supplier_gstin,
                "po_reference": inv_po_ref,
                "status": "ambiguous",
                "match_reason": "multiple_gstin_matches",
                "paired_po_document_id": None,
                "paired_po_filename": None,
                "paired_po_number": None,
                "candidates": [_cand(e) for e in gstin_matches],
            }

    # 4. Zero matches -> never guess
    return {
        "invoice_document_id": inv_doc_id,
        "invoice_filename": inv_filename,
        "invoice_number": inv_data.doc_number,
        "supplier_gstin": inv_data.supplier_gstin,
        "po_reference": inv_po_ref,
        "status": "unmatched",
        "match_reason": "no_matching_po",
        "paired_po_document_id": None,
        "paired_po_filename": None,
        "paired_po_number": None,
        "candidates": [_cand(e) for e in po_entries],
    }
