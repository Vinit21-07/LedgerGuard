import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from app.clause_rag import NO_REFERENCE_TEXT, retrieve_checklist_reference
from app.contract_schemas import (
    ClauseType,
    ContractFinding,
    ContractPageText,
    ContractReviewResponse,
    ContractReviewSummary,
    Severity,
)

_WHITESPACE_RE = re.compile(r"\s+")
_FORBIDDEN_WORDS_RE = re.compile(r"\b(?:illegal|unenforceable)\b", re.IGNORECASE)
_VALID_CLAUSE_TYPES: set[str] = {
    "payment",
    "renewal",
    "termination",
    "price_change",
    "liability",
    "indemnity",
    "confidentiality",
    "ip",
    "dispute",
}
_VALID_SEVERITIES: set[str] = {"critical", "high", "medium", "low", "info"}


def normalize_whitespace(text: str) -> str:
    """Collapse all whitespace runs (spaces, newlines, tabs) to a single space."""
    return _WHITESPACE_RE.sub(" ", text).strip()


_SEVERITY_RANK: dict[str, int] = {
    "critical": 0,
    "high": 1,
    "medium": 2,
    "low": 3,
    "info": 4,
}


def sanitize_legal_language(text: str) -> str:
    """Ensure findings never state 'illegal' or 'unenforceable' and avoid broken phrasing.

    Uses plain wording and keeps 'review required' at most once.
    """
    cleaned = _FORBIDDEN_WORDS_RE.sub("review required", text)
    # Collapse repeated "review required and review required"
    cleaned = re.sub(
        r"\breview required\s+(?:and|or|,)\s+review required\b",
        "review required",
        cleaned,
        flags=re.IGNORECASE,
    )
    # Fix awkward templates like "requires review required" / "meaning review required"
    cleaned = re.sub(
        r"\brequires\s+review required\b",
        "needs review",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\bmeaning\s+review required\b",
        "which needs review",
        cleaned,
        flags=re.IGNORECASE,
    )
    # Collapse adjacent duplicates
    cleaned = re.sub(
        r"(?:\breview required\b[\s,;—\-]*){2,}",
        "review required ",
        cleaned,
        flags=re.IGNORECASE,
    )
    # Keep at most one occurrence of "review required" in a sentence
    matches = list(re.finditer(r"\breview required\b", cleaned, flags=re.IGNORECASE))
    if len(matches) > 1:
        for m in reversed(matches[1:]):
            cleaned = cleaned[: m.start()] + cleaned[m.end() :]
    return _WHITESPACE_RE.sub(" ", cleaned).strip()


def quote_exists_in_page(quote: str, page_text: str) -> bool:
    """Verify exact quote exists word-for-word in the page text after whitespace normalization."""
    norm_quote = normalize_whitespace(quote)
    if not norm_quote:
        return False
    norm_page = normalize_whitespace(page_text)
    return norm_quote in norm_page


@dataclass(frozen=True)
class ClauseRule:
    clause_type: ClauseType
    title: str
    severity: Severity
    patterns: tuple[re.Pattern[str], ...]
    explanation: str
    lawyer_question: str


# Deterministic keyword rules covering all 9 clause types.
# Specific higher-risk variants (e.g., late fee, 12-month auto-renewal, 90-day notice,
# unilateral price revision, broad indemnity) are checked with clear guidance.
CLAUSE_RULES: tuple[ClauseRule, ...] = (
    ClauseRule(
        clause_type="payment",
        title="Late fee / overdue payment penalty",
        severity="high",
        patterns=(
            re.compile(r"\blate\s+fee\b", re.IGNORECASE),
            re.compile(r"\boverdue\b.*\b(?:interest|penalty|compound|per\s+month)\b", re.IGNORECASE),
            re.compile(r"\bpayment\s+terms\b", re.IGNORECASE),
            re.compile(r"\binvoices?\s+within\s+\d+\s+days\b", re.IGNORECASE),
        ),
        explanation=(
            "This payment clause includes overdue penalties or late fees that can compound "
            "quickly on delayed payments — review required."
        ),
        lawyer_question=(
            "Is the late-fee rate, compounding structure, and grace period reasonable and "
            "aligned with applicable Indian MSME payment rules?"
        ),
    ),
    ClauseRule(
        clause_type="renewal",
        title="Auto-renewal clause (review required)",
        severity="high",
        patterns=(
            re.compile(r"\bautomatically\s+renew\b", re.IGNORECASE),
            re.compile(r"\bauto[\s-]?renew(?:al|s|ed)?\b", re.IGNORECASE),
            re.compile(r"\bsuccessive\s+\d+[\s-]?month\s+renewal\b", re.IGNORECASE),
        ),
        explanation=(
            "The agreement may lock your business into another full term automatically "
            "unless you cancel before a deadline — review required."
        ),
        lawyer_question=(
            "Can we switch this to mutual written renewal, or require the vendor to send "
            "a reminder 30 days before the renewal deadline?"
        ),
    ),
    ClauseRule(
        clause_type="termination",
        title="Long cancellation / termination notice",
        severity="high",
        patterns=(
            re.compile(r"\b\d+[\s-]?days?\s+(?:prior\s+)?written\s+(?:cancellation\s+)?notice\b", re.IGNORECASE),
            re.compile(r"\btermination\s+for\s+convenience\b", re.IGNORECASE),
            re.compile(r"\bearly\s+termination\b", re.IGNORECASE),
            re.compile(r"\bcancellation\s+notice\b", re.IGNORECASE),
        ),
        explanation=(
            "A long advance cancellation window (such as 90 days) can trap cash flow if "
            "the service stops delivering value — review required."
        ),
        lawyer_question=(
            "Can the notice period be shortened (e.g., 30 days) and include a right to "
            "terminate immediately for material breach with a pro-rata refund?"
        ),
    ),
    ClauseRule(
        clause_type="price_change",
        title="One-sided price revision clause",
        severity="high",
        patterns=(
            re.compile(r"\bunilaterally\s+(?:increase|revise|change)\b.*\b(?:price|pricing|fee|fees)\b", re.IGNORECASE),
            re.compile(r"\bprice\s+revision\b", re.IGNORECASE),
            re.compile(r"\brevise\s+(?:unit\s+)?pricing\b", re.IGNORECASE),
            re.compile(r"\bwithout\s+requiring\s+.*\bconsent\b", re.IGNORECASE),
        ),
        explanation=(
            "The vendor reserves the right to raise prices without mutual written consent, "
            "creating unbudgeted cost exposure — review required."
        ),
        lawyer_question=(
            "Can price increases be capped (e.g., once a year up to a fixed %) and only "
            "apply upon renewal with an option for us to exit?"
        ),
    ),
    ClauseRule(
        clause_type="indemnity",
        title="Broad / uncapped indemnity clause",
        severity="critical",
        patterns=(
            re.compile(r"\bindemnif(?:y|ies|ication)\b", re.IGNORECASE),
            re.compile(r"\bhold\s+harmless\b", re.IGNORECASE),
            re.compile(r"\bany\s+and\s+all\s+claims\b", re.IGNORECASE),
        ),
        explanation=(
            "A broad, uncapped indemnity can make your business financially responsible for "
            "losses caused by third parties or even outside your direct control — review required."
        ),
        lawyer_question=(
            "Should this indemnity be narrowed to direct claims caused by our breach or "
            "negligence, made mutual, and capped at a fixed multiple of fees paid?"
        ),
    ),
    ClauseRule(
        clause_type="liability",
        title="Limitation of liability clause",
        severity="medium",
        patterns=(
            re.compile(r"\blimitation\s+of\s+liability\b", re.IGNORECASE),
            re.compile(r"\baggregate\s+liability\b", re.IGNORECASE),
            re.compile(r"\bconsequential\s+damages\b", re.IGNORECASE),
        ),
        explanation=(
            "The vendor caps its own financial exposure while potentially leaving your "
            "obligations uncapped — review required."
        ),
        lawyer_question=(
            "Is the liability cap mutual and proportionate to contract risk, with clear "
            "carve-outs for confidentiality breaches and willful misconduct?"
        ),
    ),
    ClauseRule(
        clause_type="confidentiality",
        title="Confidentiality obligations",
        severity="low",
        patterns=(
            re.compile(r"\bconfidential\s+information\b", re.IGNORECASE),
            re.compile(r"\bnon-disclosure\b", re.IGNORECASE),
            re.compile(r"\bshall\s+not\s+disclose\b", re.IGNORECASE),
        ),
        explanation=(
            "Defines how sensitive business data must be protected and how long secrecy "
            "obligations survive after termination — review required."
        ),
        lawyer_question=(
            "Are standard exclusions included (publicly known info, independently "
            "developed data, court/regulatory orders)?"
        ),
    ),
    ClauseRule(
        clause_type="ip",
        title="Intellectual property ownership",
        severity="medium",
        patterns=(
            re.compile(r"\bintellectual\s+property\b", re.IGNORECASE),
            re.compile(r"\bsole\s+property\s+of\s+(?:vendor|supplier)\b", re.IGNORECASE),
            re.compile(r"\bnon-exclusive\s+license\b", re.IGNORECASE),
        ),
        explanation=(
            "Clarifies who owns background IP and paid deliverables, and whether your "
            "right to use them ends with the contract — review required."
        ),
        lawyer_question=(
            "Will our business retain ownership or a perpetual license to custom "
            "deliverables paid for under this agreement?"
        ),
    ),
    ClauseRule(
        clause_type="dispute",
        title="Dispute resolution / arbitration clause",
        severity="low",
        patterns=(
            re.compile(r"\barbitration\b", re.IGNORECASE),
            re.compile(r"\bdispute\s+resolution\b", re.IGNORECASE),
            re.compile(r"\bexclusive\s+jurisdiction\b", re.IGNORECASE),
        ),
        explanation=(
            "Sets the forum, seat, and process for resolving disagreements, which affects "
            "legal costs and convenience — review required."
        ),
        lawyer_question=(
            "Is the arbitration seat and governing jurisdiction practical for our business, "
            "and is an escalation/mediation step included first?"
        ),
    ),
)


def _split_candidate_chunks(page_text: str) -> list[str]:
    """Split a page into sentence/paragraph chunks suitable for exact quoting."""
    # Group contiguous non-empty lines into paragraphs first so wrapped PDF lines
    # stay together as one readable clause quote.
    paragraphs: list[str] = []
    current: list[str] = []
    for raw_line in page_text.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            if current:
                paragraphs.append(" ".join(current))
                current = []
            continue
        # Start a new chunk on numbered headings like "2. Term and Auto-Renewal"
        if re.match(r"^\d+\.\s+[A-Z]", stripped) and current:
            paragraphs.append(" ".join(current))
            current = [stripped]
        else:
            current.append(stripped)
    if current:
        paragraphs.append(" ".join(current))
    return paragraphs


def detect_clauses_by_rules(pages: list[tuple[int, str]]) -> list[ContractFinding]:
    """Detect contract clauses using deterministic keyword rules.

    SECURITY: Text is treated strictly as untrusted data. Every quote is pulled
    directly from the page text and verified after whitespace normalization.
    """
    findings: list[ContractFinding] = []
    seen_keys: set[tuple[str, int, str]] = set()

    for page_num, page_text in pages:
        chunks = _split_candidate_chunks(page_text)
        for chunk in chunks:
            # Skip short section headings alone if there is a body chunk next
            norm_chunk = normalize_whitespace(chunk)
            if len(norm_chunk) < 25:
                continue

            for rule in CLAUSE_RULES:
                if not any(p.search(norm_chunk) for p in rule.patterns):
                    continue

                if not quote_exists_in_page(norm_chunk, page_text):
                    continue

                dedupe_key = (rule.clause_type, page_num, norm_chunk[:120])
                if dedupe_key in seen_keys:
                    continue
                seen_keys.add(dedupe_key)

                rag_ref = retrieve_checklist_reference(rule.clause_type, norm_chunk)
                findings.append(
                    ContractFinding(
                        id=str(uuid4()),
                        clause_type=rule.clause_type,
                        title=sanitize_legal_language(rule.title),
                        exact_quote=norm_chunk,
                        page=page_num,
                        severity=rule.severity,
                        explanation=sanitize_legal_language(rule.explanation),
                        lawyer_question=sanitize_legal_language(rule.lawyer_question),
                        source="rule",
                        status="open",
                        checklist_ref_id=rag_ref["id"] if rag_ref else None,
                        checklist_ref_title=rag_ref["title"] if rag_ref else None,
                        checklist_ref_source=(
                            f"Checklist {rag_ref['id']}: {rag_ref['guidance']}"
                            if rag_ref
                            else NO_REFERENCE_TEXT
                        ),
                    )
                )
    return findings


def _quotes_overlap(a: str, b: str) -> bool:
    """Return True if two normalized quotes represent the same clause span."""
    if not a or not b:
        return False
    if a == b:
        return True
    tokens_a = set(re.findall(r"[a-z0-9]+", a.lower()))
    tokens_b = set(re.findall(r"[a-z0-9]+", b.lower()))
    if not tokens_a or not tokens_b:
        return False
    inter = len(tokens_a & tokens_b)
    union = len(tokens_a | tokens_b)
    return (inter / union) >= 0.55


def validate_and_merge_llm_findings(
    raw_llm_findings: list[dict[str, Any]],
    pages: list[tuple[int, str]],
    existing_findings: list[ContractFinding],
) -> tuple[list[ContractFinding], int]:
    """Verify every LLM finding quote word-for-word against the page text.

    Any LLM finding whose exact_quote is NOT found verbatim (after whitespace
    normalization) in its cited page is DISCARDED.
    Duplicate findings where AI and rules flag the same clause are removed.
    """
    page_map = {num: text for num, text in pages}
    existing_by_clause_page: dict[tuple[str, int], list[ContractFinding]] = {}
    for f in existing_findings:
        existing_by_clause_page.setdefault((f.clause_type, f.page), []).append(f)
    accepted: list[ContractFinding] = []
    discarded_count = 0

    for item in raw_llm_findings:
        if not isinstance(item, dict):
            discarded_count += 1
            continue

        clause_type = str(item.get("clause_type", "")).strip().lower()
        exact_quote = str(item.get("exact_quote", "")).strip()
        page_raw = item.get("page")

        if clause_type not in _VALID_CLAUSE_TYPES or not exact_quote:
            discarded_count += 1
            continue

        try:
            page_num = int(page_raw)
        except (TypeError, ValueError):
            discarded_count += 1
            continue

        page_text = page_map.get(page_num)
        if page_text is None or not quote_exists_in_page(exact_quote, page_text):
            discarded_count += 1
            continue

        norm_quote = normalize_whitespace(exact_quote)
        severity_raw = str(item.get("severity", "medium")).strip().lower()
        severity: Severity = severity_raw if severity_raw in _VALID_SEVERITIES else "medium"  # type: ignore[assignment]

        bucket = existing_by_clause_page.setdefault((clause_type, page_num), [])
        overlap_match = next(
            (
                prev
                for prev in bucket
                if _quotes_overlap(norm_quote, normalize_whitespace(prev.exact_quote))
            ),
            None,
        )
        if overlap_match is not None:
            # Merge: keep verified quote, higher severity, and both sources.
            if _SEVERITY_RANK[severity] < _SEVERITY_RANK[overlap_match.severity]:
                overlap_match.severity = severity
            if overlap_match.source != "llm" and overlap_match.source != "rule+llm":
                overlap_match.source = "rule+llm"
            if len(norm_quote) > len(normalize_whitespace(overlap_match.exact_quote)):
                overlap_match.exact_quote = norm_quote
            continue

        title = sanitize_legal_language(
            str(item.get("title") or f"{clause_type.replace('_', ' ').title()} clause")
        )
        explanation = sanitize_legal_language(
            str(item.get("explanation") or "Flagged for legal review before signing.")
        )
        lawyer_question = sanitize_legal_language(
            str(item.get("lawyer_question") or "Should this clause be negotiated before signing?")
        )

        rag_ref = retrieve_checklist_reference(clause_type, norm_quote)
        new_finding = ContractFinding(
            id=str(uuid4()),
            clause_type=clause_type,  # type: ignore[arg-type]
            title=title,
            exact_quote=norm_quote,
            page=page_num,
            severity=severity,
            explanation=explanation,
            lawyer_question=lawyer_question,
            source="llm",
            status="open",
            checklist_ref_id=rag_ref["id"] if rag_ref else None,
            checklist_ref_title=rag_ref["title"] if rag_ref else None,
            checklist_ref_source=(
                f"Checklist {rag_ref['id']}: {rag_ref['guidance']}"
                if rag_ref
                else NO_REFERENCE_TEXT
            ),
        )
        bucket.append(new_finding)
        accepted.append(new_finding)

    return accepted, discarded_count


def run_contract_review(
    document_id: str,
    filename: str,
    pages: list[tuple[int, str]],
    label: str | None = None,
    llm_caller: Callable[[list[tuple[int, str]]], tuple[list[dict[str, Any]] | None, str]] | None = None,
) -> ContractReviewResponse:
    """Run rule-based contract clause detection plus optional LLM enhancement."""
    findings = detect_clauses_by_rules(pages)
    used_llm = False
    llm_status = "disabled (no LLM_API_KEY configured — using deterministic rules only)"
    discarded_llm_count = 0

    if llm_caller is not None:
        raw_llm, llm_status = llm_caller(pages)
        if raw_llm is not None:
            used_llm = True
            llm_accepted, discarded_llm_count = validate_and_merge_llm_findings(
                raw_llm, pages, findings
            )
            findings.extend(llm_accepted)

    summary = ContractReviewSummary(
        total_findings=len(findings),
        high_or_critical=sum(1 for f in findings if f.severity in {"critical", "high"}),
        medium=sum(1 for f in findings if f.severity == "medium"),
        low_or_info=sum(1 for f in findings if f.severity in {"low", "info"}),
        discarded_llm_count=discarded_llm_count,
    )

    return ContractReviewResponse(
        document_id=document_id,
        filename=filename,
        label=label,
        used_llm=used_llm,
        llm_status=llm_status,
        pages=[ContractPageText(page_number=n, text_content=t) for n, t in pages],
        findings=findings,
        discarded_llm_count=discarded_llm_count,
        summary=summary,
    )
