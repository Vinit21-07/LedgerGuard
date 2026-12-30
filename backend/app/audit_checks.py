from difflib import SequenceMatcher
from decimal import Decimal, ROUND_HALF_UP

from app.audit_schemas import (
    AuditComparison,
    AuditFinding,
    AuditRunResponse,
    AuditSummary,
    ComparisonLineRow,
    ComparisonTotals,
    ExtractedDocumentData,
    FieldProvenance,
)
from app.gstin import extract_state_code, validate_gstin

TWO_PLACES = Decimal("0.01")
ZERO = Decimal("0.00")
GSTIN_CHECK_NOTE = "format check only, not government verified"


def _q(val: Decimal) -> Decimal:
    return val.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def _fmt_money(val: Decimal) -> str:
    return f"{_q(val):.2f}"


def _prov(doc: ExtractedDocumentData, field: str) -> FieldProvenance:
    return doc.provenance.get(field) or FieldProvenance()


def _norm_item_name(name: str) -> str:
    return " ".join(name.lower().strip().split())


def check_missing_fields(doc: ExtractedDocumentData) -> list[AuditFinding]:
    """Check required fields are present on the invoice."""
    findings: list[AuditFinding] = []
    required = [
        ("supplier_name", "Supplier Name"),
        ("supplier_gstin", "Supplier GSTIN"),
        ("buyer_name", "Buyer Name"),
        ("buyer_gstin", "Buyer GSTIN"),
        ("doc_number", "Invoice Number"),
        ("doc_date", "Invoice Date"),
        ("place_of_supply", "Place of Supply"),
        ("subtotal", "Subtotal"),
        ("grand_total", "Grand Total"),
    ]
    for field_name, label in required:
        val = getattr(doc, field_name)
        if val is None or (isinstance(val, str) and not val.strip()):
            findings.append(
                AuditFinding(
                    code="missing_field",
                    title=f"Missing required field: {label}",
                    severity="high",
                    expected_value=f"{label} present",
                    observed_value="Missing",
                    difference="1 field missing",
                    page=None,
                    source_text=None,
                )
            )
    if not doc.line_items:
        findings.append(
            AuditFinding(
                code="missing_field",
                title="Missing line items",
                severity="critical",
                expected_value="At least 1 line item",
                observed_value="0 line items",
                difference="0 items",
                page=None,
                source_text=None,
            )
        )
    return findings


def check_gstins(doc: ExtractedDocumentData) -> list[AuditFinding]:
    """Validate supplier and buyer GSTIN format and mod-36 checksum."""
    findings: list[AuditFinding] = []
    for field_name, label in [
        ("supplier_gstin", "Supplier GSTIN"),
        ("buyer_gstin", "Buyer GSTIN"),
    ]:
        value = getattr(doc, field_name)
        if not value or not value.strip():
            # Already flagged by check_missing_fields; still emit clear info if called standalone.
            continue
        is_valid, reason = validate_gstin(value)
        p = _prov(doc, field_name)
        if not is_valid:
            findings.append(
                AuditFinding(
                    code="gstin_invalid",
                    title=f"Invalid {label}",
                    severity="high",
                    expected_value="Valid 15-char GSTIN matching mod-36 checksum",
                    observed_value=value.strip(),
                    difference=reason,
                    page=p.page,
                    source_text=p.source_text or f"{label}: {value}",
                    note=GSTIN_CHECK_NOTE,
                )
            )
        else:
            findings.append(
                AuditFinding(
                    code="gstin_valid",
                    title=f"{label} passed format & checksum",
                    severity="info",
                    expected_value="Valid 15-char GSTIN matching mod-36 checksum",
                    observed_value=value.strip(),
                    difference="0",
                    page=p.page,
                    source_text=p.source_text or f"{label}: {value}",
                    note=GSTIN_CHECK_NOTE,
                )
            )
    return findings


def check_line_totals(doc: ExtractedDocumentData) -> list[AuditFinding]:
    """Verify each line item satisfies quantity * unit_price == line_total."""
    findings: list[AuditFinding] = []
    for item in doc.line_items:
        expected = _q(item.quantity * item.unit_price)
        observed = _q(item.line_total)
        diff = observed - expected
        if diff != ZERO:
            findings.append(
                AuditFinding(
                    code="line_total_mismatch",
                    title=f"Line total mismatch: {item.description}",
                    severity="high",
                    expected_value=_fmt_money(expected),
                    observed_value=_fmt_money(observed),
                    difference=f"{diff:+.2f}",
                    page=item.page,
                    source_text=item.source_text,
                )
            )
    return findings


def check_subtotal(doc: ExtractedDocumentData) -> list[AuditFinding]:
    """Verify sum of calculated line totals equals printed subtotal."""
    if not doc.line_items or doc.subtotal is None:
        return []
    expected = _q(sum((item.quantity * item.unit_price for item in doc.line_items), ZERO))
    observed = _q(doc.subtotal)
    diff = observed - expected
    if diff != ZERO:
        p = _prov(doc, "subtotal")
        return [
            AuditFinding(
                code="subtotal_mismatch",
                title="Subtotal does not match sum of line items",
                severity="high",
                expected_value=_fmt_money(expected),
                observed_value=_fmt_money(observed),
                difference=f"{diff:+.2f}",
                page=p.page,
                source_text=p.source_text,
            )
        ]
    return []


def check_tax_regime(doc: ExtractedDocumentData) -> list[AuditFinding]:
    """Check CGST+SGST (intra-state) vs IGST (inter-state) based on state codes or names."""
    supplier_state = extract_state_code(doc.supplier_gstin)
    pos_state = extract_state_code(doc.place_of_supply)
    if not pos_state and doc.place_of_supply and doc.place_of_supply.strip():
        p = _prov(doc, "place_of_supply")
        return [
            AuditFinding(
                code="place_of_supply_unreadable",
                title="Place of Supply could not be read for GST check",
                severity="medium",
                expected_value="Valid 2-digit GST state code or Indian state/UT name",
                observed_value=doc.place_of_supply.strip(),
                difference="unrecognized state",
                page=p.page,
                source_text=p.source_text or doc.place_of_supply.strip(),
                note="Could not verify CGST/SGST vs IGST automatically. Please confirm Place of Supply.",
            )
        ]
    if not supplier_state or not pos_state:
        return []

    cgst = _q(doc.cgst or ZERO)
    sgst = _q(doc.sgst or ZERO)
    igst = _q(doc.igst or ZERO)
    is_intra_state = supplier_state == pos_state

    findings: list[AuditFinding] = []
    if is_intra_state and igst > ZERO:
        p = _prov(doc, "igst")
        findings.append(
            AuditFinding(
                code="tax_regime_mismatch",
                title="IGST charged on intra-state supply",
                severity="high",
                expected_value=f"CGST + SGST (state {supplier_state} -> {pos_state}), IGST = 0.00",
                observed_value=f"IGST = {_fmt_money(igst)}, CGST = {_fmt_money(cgst)}, SGST = {_fmt_money(sgst)}",
                difference=f"{igst:+.2f} IGST",
                page=p.page,
                source_text=p.source_text,
            )
        )
    elif not is_intra_state and (cgst > ZERO or sgst > ZERO):
        p = _prov(doc, "cgst")
        findings.append(
            AuditFinding(
                code="tax_regime_mismatch",
                title="CGST/SGST charged on inter-state supply",
                severity="high",
                expected_value=f"IGST only (state {supplier_state} -> {pos_state}), CGST/SGST = 0.00",
                observed_value=f"CGST = {_fmt_money(cgst)}, SGST = {_fmt_money(sgst)}, IGST = {_fmt_money(igst)}",
                difference=f"{(cgst + sgst):+.2f} CGST+SGST",
                page=p.page,
                source_text=p.source_text,
            )
        )
    return findings


def check_tax_amounts(doc: ExtractedDocumentData) -> list[AuditFinding]:
    """Verify tax amounts using Decimal arithmetic.

    Supports mixed GST rates per line item. If any line item lacks a rate and
    no document-level gst_rate exists, reports 'needs confirmation' instead of guessing.
    """
    has_line_rates = any(item.gst_rate is not None for item in doc.line_items)
    findings: list[AuditFinding] = []

    if has_line_rates:
        missing_rate_items = [
            item.description
            for item in doc.line_items
            if item.gst_rate is None and doc.gst_rate is None
        ]
        if missing_rate_items:
            p = _prov(doc, "gst_rate")
            return [
                AuditFinding(
                    code="tax_rate_unknown",
                    title="GST rate needs confirmation for one or more line items",
                    severity="medium",
                    expected_value="GST rate specified on every line item",
                    observed_value=f"Missing rate on: {', '.join(missing_rate_items)}",
                    difference="needs confirmation",
                    page=p.page,
                    source_text=p.source_text,
                    note="Mixed GST rates detected; missing rates need confirmation before tax calculation.",
                )
            ]
        expected_total_tax = _q(
            sum(
                (
                    (
                        (item.quantity * item.unit_price)
                        * (item.gst_rate if item.gst_rate is not None else doc.gst_rate)  # type: ignore[operator]
                    )
                    / Decimal("100")
                    for item in doc.line_items
                ),
                ZERO,
            )
        )
    else:
        if doc.subtotal is None or doc.gst_rate is None:
            return []
        subtotal = _q(doc.subtotal)
        expected_total_tax = _q((subtotal * doc.gst_rate) / Decimal("100"))

    cgst = _q(doc.cgst or ZERO)
    sgst = _q(doc.sgst or ZERO)
    igst = _q(doc.igst or ZERO)
    observed_total_tax = _q(cgst + sgst + igst)

    supplier_state = extract_state_code(doc.supplier_gstin)
    pos_state = extract_state_code(doc.place_of_supply)
    is_intra = bool(supplier_state and pos_state and supplier_state == pos_state)

    if is_intra:
        raw_half = expected_total_tax / Decimal("2")
        expected_half = _q(raw_half)
        rupee_half = raw_half.quantize(Decimal("1"), rounding=ROUND_HALF_UP)

        def _matches_separate_rounding(observed: Decimal) -> bool:
            if observed == expected_half:
                return True
            # Allow separate rounding of CGST/SGST to the nearest rupee
            if observed == observed.to_integral_value() and observed == rupee_half:
                return True
            # Allow 1-paise independent half-tax rounding difference
            if abs(observed - raw_half) <= Decimal("0.01"):
                return True
            return False

        # Also check per-line separate CGST/SGST rounding when per-line rates exist
        if has_line_rates:
            expected_half_per_line = sum(
                (
                    _q(
                        (
                            (item.quantity * item.unit_price)
                            * (
                                item.gst_rate
                                if item.gst_rate is not None
                                else doc.gst_rate  # type: ignore[operator]
                            )
                        )
                        / Decimal("200")
                    )
                    for item in doc.line_items
                ),
                ZERO,
            )
        else:
            expected_half_per_line = expected_half

        cgst_ok = _matches_separate_rounding(cgst) or cgst == expected_half_per_line
        sgst_ok = _matches_separate_rounding(sgst) or sgst == expected_half_per_line

        if not cgst_ok:
            p = _prov(doc, "cgst")
            findings.append(
                AuditFinding(
                    code="tax_mismatch",
                    title="CGST amount mismatch",
                    severity="high",
                    expected_value=_fmt_money(expected_half),
                    observed_value=_fmt_money(cgst),
                    difference=f"{(cgst - expected_half):+.2f}",
                    page=p.page,
                    source_text=p.source_text,
                )
            )
        if not sgst_ok:
            p = _prov(doc, "sgst")
            findings.append(
                AuditFinding(
                    code="tax_mismatch",
                    title="SGST amount mismatch",
                    severity="high",
                    expected_value=_fmt_money(expected_half),
                    observed_value=_fmt_money(sgst),
                    difference=f"{(sgst - expected_half):+.2f}",
                    page=p.page,
                    source_text=p.source_text,
                )
            )
    else:
        diff = observed_total_tax - expected_total_tax
        if diff != ZERO:
            p = _prov(doc, "igst") if doc.igst is not None else _prov(doc, "subtotal")
            findings.append(
                AuditFinding(
                    code="tax_mismatch",
                    title="Total tax amount mismatch",
                    severity="high",
                    expected_value=_fmt_money(expected_total_tax),
                    observed_value=_fmt_money(observed_total_tax),
                    difference=f"{diff:+.2f}",
                    page=p.page,
                    source_text=p.source_text,
                )
            )
    return findings


def check_grand_total(doc: ExtractedDocumentData) -> list[AuditFinding]:
    """Verify subtotal + CGST + SGST + IGST equals printed grand total.

    Whole-rupee differences of at most 0.50 are reported as low-severity "round-off".
    Larger gaps or non-whole-rupee mismatches remain critical.
    """
    if doc.subtotal is None or doc.grand_total is None:
        return []
    cgst = _q(doc.cgst or ZERO)
    sgst = _q(doc.sgst or ZERO)
    igst = _q(doc.igst or ZERO)
    expected = _q(doc.subtotal + cgst + sgst + igst)
    observed = _q(doc.grand_total)
    diff = observed - expected
    if diff != ZERO:
        p = _prov(doc, "grand_total")
        is_whole_rupee = observed == observed.to_integral_value()
        if is_whole_rupee and abs(diff) <= Decimal("0.50"):
            return [
                AuditFinding(
                    code="grand_total_round_off",
                    title="Minor round-off on grand total",
                    severity="low",
                    expected_value=_fmt_money(expected),
                    observed_value=_fmt_money(observed),
                    difference=f"{diff:+.2f}",
                    page=p.page,
                    source_text=p.source_text,
                    note="Printed whole-rupee grand total differs by at most ₹0.50 (round-off).",
                )
            ]
        return [
            AuditFinding(
                code="grand_total_mismatch",
                title="Printed grand total does not match calculated total",
                severity="critical",
                expected_value=_fmt_money(expected),
                observed_value=_fmt_money(observed),
                difference=f"{diff:+.2f}",
                page=p.page,
                source_text=p.source_text,
            )
        ]
    return []


def check_duplicate_invoice(
    invoice: ExtractedDocumentData,
    existing_invoices: list[dict[str, str]],
) -> list[AuditFinding]:
    """Flag if supplier GSTIN + invoice number already exists in the workspace."""
    if not invoice.doc_number or not invoice.supplier_gstin:
        return []
    target_num = invoice.doc_number.strip().upper()
    target_gstin = invoice.supplier_gstin.strip().upper()

    for prev in existing_invoices:
        prev_num = (prev.get("doc_number") or "").strip().upper()
        prev_gstin = (prev.get("supplier_gstin") or "").strip().upper()
        if prev_num == target_num and prev_gstin == target_gstin:
            p = _prov(invoice, "doc_number")
            return [
                AuditFinding(
                    code="duplicate_invoice",
                    title="Duplicate invoice detected",
                    severity="critical",
                    expected_value="Unique invoice number per supplier GSTIN",
                    observed_value=f"{invoice.doc_number} ({invoice.supplier_gstin})",
                    difference="Duplicate match",
                    page=p.page,
                    source_text=p.source_text,
                    note=f"Matches existing invoice record {prev.get('id', '')}".strip(),
                )
            ]
    return []


FUZZY_MATCH_THRESHOLD = 0.65


def _pair_line_items_one_to_one(
    po_items: list,
    inv_items: list,
    approvals: dict[str, str],
) -> tuple[list[int | None], set[int]]:
    """Pair invoice line items with PO line items one-to-one without overwriting repeats.

    Matching order:
    1. Exact normalized (description, quantity, unit_price).
    2. Exact normalized description against unused PO lines.
    3. Approved fuzzy match against unused PO lines.
    """
    paired: list[int | None] = [None] * len(inv_items)
    used_po: set[int] = set()

    # Pass 1: exact (description, qty, unit_price)
    for inv_idx, inv_item in enumerate(inv_items):
        inv_key = _norm_item_name(inv_item.description)
        inv_price = _q(inv_item.unit_price)
        for po_idx, po_item in enumerate(po_items):
            if po_idx in used_po:
                continue
            if (
                _norm_item_name(po_item.description) == inv_key
                and po_item.quantity == inv_item.quantity
                and _q(po_item.unit_price) == inv_price
            ):
                paired[inv_idx] = po_idx
                used_po.add(po_idx)
                break

    # Pass 2: exact normalized description
    for inv_idx, inv_item in enumerate(inv_items):
        if paired[inv_idx] is not None:
            continue
        inv_key = _norm_item_name(inv_item.description)
        for po_idx, po_item in enumerate(po_items):
            if po_idx in used_po:
                continue
            if _norm_item_name(po_item.description) == inv_key:
                paired[inv_idx] = po_idx
                used_po.add(po_idx)
                break

    # Pass 3: approved fuzzy match
    for inv_idx, inv_item in enumerate(inv_items):
        if paired[inv_idx] is not None:
            continue
        inv_key = _norm_item_name(inv_item.description)
        approved_po_key = approvals.get(inv_key)
        if not approved_po_key:
            continue
        for po_idx, po_item in enumerate(po_items):
            if po_idx in used_po:
                continue
            if _norm_item_name(po_item.description) == approved_po_key:
                paired[inv_idx] = po_idx
                used_po.add(po_idx)
                break

    return paired, used_po


def check_po_variance(
    po: ExtractedDocumentData,
    invoice: ExtractedDocumentData,
    approved_fuzzy_matches: dict[str, str] | None = None,
) -> list[AuditFinding]:
    """Compare invoice line items against PO line items one-to-one.

    Handles repeated descriptions without overwriting earlier PO lines.
    """
    findings: list[AuditFinding] = []
    approvals = {
        _norm_item_name(k): _norm_item_name(v)
        for k, v in (approved_fuzzy_matches or {}).items()
    }
    paired_indices, used_po = _pair_line_items_one_to_one(
        po.line_items, invoice.line_items, approvals
    )

    for inv_idx, inv_item in enumerate(invoice.line_items):
        po_idx = paired_indices[inv_idx]
        po_item = po.line_items[po_idx] if po_idx is not None else None

        # Fallback: fuzzy suggestion against unused PO lines
        if po_item is None and len(used_po) < len(po.line_items):
            key = _norm_item_name(inv_item.description)
            best_idx = None
            best_ratio = 0.0
            for cand_idx, cand_item in enumerate(po.line_items):
                if cand_idx in used_po:
                    continue
                ratio = SequenceMatcher(None, key, _norm_item_name(cand_item.description)).ratio()
                if ratio > best_ratio:
                    best_ratio = ratio
                    best_idx = cand_idx

            if best_idx is not None and best_ratio >= FUZZY_MATCH_THRESHOLD:
                candidate = po.line_items[best_idx]
                findings.append(
                    AuditFinding(
                        code="po_fuzzy_match_pending",
                        title=f"Fuzzy match needs approval: {inv_item.description}",
                        severity="medium",
                        expected_value=candidate.description,
                        observed_value=inv_item.description,
                        difference=f"{round(best_ratio * 100)}% similarity",
                        page=inv_item.page,
                        source_text=inv_item.source_text,
                        note="Fuzzy line-item match — user approval required before comparing price/quantity.",
                    )
                )
                continue

        if not po_item:
            findings.append(
                AuditFinding(
                    code="po_unmatched_item",
                    title=f"Invoice item not found on PO: {inv_item.description}",
                    severity="high",
                    expected_value="Item listed on PO",
                    observed_value=inv_item.description,
                    difference="Unmatched line item",
                    page=inv_item.page,
                    source_text=inv_item.source_text,
                )
            )
            continue

        price_diff = _q(inv_item.unit_price - po_item.unit_price)
        if price_diff != ZERO:
            line_impact = _q(price_diff * inv_item.quantity)
            findings.append(
                AuditFinding(
                    code="po_price_variance",
                    title=f"Unit price variance vs PO: {inv_item.description}",
                    severity="high" if price_diff > ZERO else "medium",
                    expected_value=_fmt_money(po_item.unit_price),
                    observed_value=_fmt_money(inv_item.unit_price),
                    difference=f"{price_diff:+.2f} per unit",
                    page=inv_item.page,
                    source_text=inv_item.source_text,
                    note=f"Line impact across {inv_item.quantity} units: {line_impact:+.2f}",
                )
            )

        qty_diff = inv_item.quantity - po_item.quantity
        if qty_diff != ZERO:
            findings.append(
                AuditFinding(
                    code="po_quantity_variance",
                    title=f"Quantity variance vs PO: {inv_item.description}",
                    severity="high" if qty_diff > ZERO else "medium",
                    expected_value=str(po_item.quantity),
                    observed_value=str(inv_item.quantity),
                    difference=f"{qty_diff:+} units",
                    page=inv_item.page,
                    source_text=inv_item.source_text,
                )
            )

    return findings


def check_po_grand_total(
    po: ExtractedDocumentData,
    invoice: ExtractedDocumentData,
) -> list[AuditFinding]:
    """Compare invoice grand total against the matched PO grand total."""
    if po.grand_total is None or invoice.grand_total is None:
        return []

    po_total = _q(po.grand_total)
    inv_total = _q(invoice.grand_total)
    diff = inv_total - po_total
    if diff == ZERO:
        return []

    if po_total != ZERO:
        pct = _q((diff / po_total) * Decimal("100"))
        difference = f"{diff:+.2f} ({pct:+.2f}%)"
    else:
        difference = f"{diff:+.2f} (N/A%)"

    p = _prov(invoice, "grand_total")
    return [
        AuditFinding(
            code="po_total_mismatch",
            title="Invoice total differs from matched PO",
            severity="high" if diff > ZERO else "medium",
            expected_value=_fmt_money(po_total),
            observed_value=_fmt_money(inv_total),
            difference=difference,
            page=p.page,
            source_text=p.source_text,
        )
    ]


def _tax_total(doc: ExtractedDocumentData) -> Decimal | None:
    if doc.cgst is None and doc.sgst is None and doc.igst is None:
        return None
    return _q((doc.cgst or ZERO) + (doc.sgst or ZERO) + (doc.igst or ZERO))


def build_po_invoice_comparison(
    po: ExtractedDocumentData,
    invoice: ExtractedDocumentData,
    approved_fuzzy_matches: dict[str, str] | None = None,
) -> AuditComparison:
    """Build a side-by-side PO vs Invoice comparison using Decimal only (1-to-1 matching)."""
    approvals = {
        _norm_item_name(k): _norm_item_name(v)
        for k, v in (approved_fuzzy_matches or {}).items()
    }
    paired_indices, used_po = _pair_line_items_one_to_one(
        po.line_items, invoice.line_items, approvals
    )
    rows: list[ComparisonLineRow] = []

    for inv_idx, inv_item in enumerate(invoice.line_items):
        po_idx = paired_indices[inv_idx]
        if po_idx is None:
            rows.append(
                ComparisonLineRow(
                    description=inv_item.description,
                    inv_description=inv_item.description,
                    inv_quantity=str(inv_item.quantity),
                    inv_unit_price=_fmt_money(inv_item.unit_price),
                    inv_line_total=_fmt_money(inv_item.line_total),
                    status="invoice_only",
                )
            )
            continue

        po_item = po.line_items[po_idx]
        qty_diff = inv_item.quantity - po_item.quantity
        price_diff = _q(inv_item.unit_price - po_item.unit_price)
        total_diff = _q(inv_item.line_total - po_item.line_total)
        qty_mismatch = qty_diff != ZERO
        price_mismatch = price_diff != ZERO
        total_mismatch = total_diff != ZERO
        has_mismatch = qty_mismatch or price_mismatch or total_mismatch

        rows.append(
            ComparisonLineRow(
                description=inv_item.description,
                po_description=po_item.description,
                inv_description=inv_item.description,
                po_quantity=str(po_item.quantity),
                inv_quantity=str(inv_item.quantity),
                qty_diff=f"{qty_diff:+}" if qty_mismatch else "0",
                qty_mismatch=qty_mismatch,
                po_unit_price=_fmt_money(po_item.unit_price),
                inv_unit_price=_fmt_money(inv_item.unit_price),
                unit_price_diff=f"{price_diff:+.2f}" if price_mismatch else "0.00",
                unit_price_mismatch=price_mismatch,
                po_line_total=_fmt_money(po_item.line_total),
                inv_line_total=_fmt_money(inv_item.line_total),
                line_total_diff=f"{total_diff:+.2f}" if total_mismatch else "0.00",
                line_total_mismatch=total_mismatch,
                status="mismatch" if has_mismatch else "match",
            )
        )

    for po_idx, po_item in enumerate(po.line_items):
        if po_idx in used_po:
            continue
        rows.append(
            ComparisonLineRow(
                description=po_item.description,
                po_description=po_item.description,
                po_quantity=str(po_item.quantity),
                po_unit_price=_fmt_money(po_item.unit_price),
                po_line_total=_fmt_money(po_item.line_total),
                status="po_only",
            )
        )

    po_sub = _q(po.subtotal) if po.subtotal is not None else None
    inv_sub = _q(invoice.subtotal) if invoice.subtotal is not None else None
    sub_diff_val = (inv_sub - po_sub) if (po_sub is not None and inv_sub is not None) else None

    po_tax = _tax_total(po)
    inv_tax = _tax_total(invoice)
    tax_diff_val = (inv_tax - po_tax) if (po_tax is not None and inv_tax is not None) else None

    po_grand = _q(po.grand_total) if po.grand_total is not None else None
    inv_grand = _q(invoice.grand_total) if invoice.grand_total is not None else None
    grand_diff_val = (
        (inv_grand - po_grand) if (po_grand is not None and inv_grand is not None) else None
    )
    grand_pct: str | None = None
    direction = "missing"
    if grand_diff_val is not None and po_grand is not None:
        if grand_diff_val > ZERO:
            direction = "higher"
        elif grand_diff_val < ZERO:
            direction = "lower"
        else:
            direction = "equal"
        if po_grand != ZERO:
            grand_pct = f"{_q((grand_diff_val / po_grand) * Decimal('100')):+.2f}%"
        else:
            grand_pct = "N/A%"

    totals = ComparisonTotals(
        po_subtotal=_fmt_money(po_sub) if po_sub is not None else None,
        inv_subtotal=_fmt_money(inv_sub) if inv_sub is not None else None,
        subtotal_diff=f"{sub_diff_val:+.2f}" if sub_diff_val is not None else None,
        subtotal_mismatch=bool(sub_diff_val is not None and sub_diff_val != ZERO),
        po_tax_total=_fmt_money(po_tax) if po_tax is not None else None,
        inv_tax_total=_fmt_money(inv_tax) if inv_tax is not None else None,
        tax_total_diff=f"{tax_diff_val:+.2f}" if tax_diff_val is not None else None,
        tax_total_mismatch=bool(tax_diff_val is not None and tax_diff_val != ZERO),
        po_grand_total=_fmt_money(po_grand) if po_grand is not None else None,
        inv_grand_total=_fmt_money(inv_grand) if inv_grand is not None else None,
        grand_total_diff=f"{grand_diff_val:+.2f}" if grand_diff_val is not None else None,
        grand_total_pct=grand_pct,
        grand_total_mismatch=bool(grand_diff_val is not None and grand_diff_val != ZERO),
        difference_direction=direction,
    )

    return AuditComparison(rows=rows, totals=totals)


def run_invoice_po_audit(
    po: ExtractedDocumentData,
    invoice: ExtractedDocumentData,
    existing_invoices: list[dict[str, str]] | None = None,
    approved_fuzzy_matches: dict[str, str] | None = None,
) -> AuditRunResponse:
    """Run all deterministic audit checks on an invoice vs its purchase order."""
    findings: list[AuditFinding] = []
    findings.extend(check_missing_fields(invoice))
    findings.extend(check_gstins(invoice))
    findings.extend(check_line_totals(invoice))
    findings.extend(check_subtotal(invoice))
    findings.extend(check_tax_regime(invoice))
    findings.extend(check_tax_amounts(invoice))
    findings.extend(check_grand_total(invoice))
    if existing_invoices:
        findings.extend(check_duplicate_invoice(invoice, existing_invoices))
    findings.extend(
        check_po_variance(po, invoice, approved_fuzzy_matches=approved_fuzzy_matches)
    )
    findings.extend(check_po_grand_total(po, invoice))

    info_count = sum(1 for f in findings if f.severity == "info")
    summary = AuditSummary(
        total_findings=len(findings),
        critical=sum(1 for f in findings if f.severity == "critical"),
        high=sum(1 for f in findings if f.severity == "high"),
        medium=sum(1 for f in findings if f.severity == "medium"),
        low=sum(1 for f in findings if f.severity == "low"),
        info=info_count,
        issues_count=len(findings) - info_count,
        passed_count=info_count,
    )

    comparison = build_po_invoice_comparison(
        po, invoice, approved_fuzzy_matches=approved_fuzzy_matches
    )

    return AuditRunResponse(
        summary=summary,
        findings=findings,
        po_data=po,
        invoice_data=invoice,
        comparison=comparison,
    )
