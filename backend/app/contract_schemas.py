from typing import Literal

from pydantic import BaseModel, Field

ClauseType = Literal[
    "payment",
    "renewal",
    "termination",
    "price_change",
    "liability",
    "indemnity",
    "confidentiality",
    "ip",
    "dispute",
]

Severity = Literal["critical", "high", "medium", "low", "info"]
FindingSource = Literal["rule", "llm", "rule+llm"]
FindingStatus = Literal["open", "accepted", "dismissed"]


class ContractPageText(BaseModel):
    page_number: int
    text_content: str


class ContractFinding(BaseModel):
    id: str
    clause_type: ClauseType
    title: str
    exact_quote: str
    page: int
    severity: Severity
    explanation: str
    lawyer_question: str
    source: FindingSource = "rule"
    status: FindingStatus = "open"
    checklist_ref_id: str | None = None
    checklist_ref_title: str | None = None
    checklist_ref_source: str = "no reference found"


class ContractReviewSummary(BaseModel):
    total_findings: int
    high_or_critical: int
    medium: int
    low_or_info: int
    discarded_llm_count: int


class ContractReviewResponse(BaseModel):
    document_id: str
    filename: str
    label: str | None = None
    used_llm: bool = False
    llm_status: str
    pages: list[ContractPageText]
    findings: list[ContractFinding] = Field(default_factory=list)
    discarded_llm_count: int = 0
    summary: ContractReviewSummary
