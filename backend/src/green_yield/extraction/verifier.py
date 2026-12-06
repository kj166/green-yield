"""Programmatic anti-hallucination and numeric-grounding citation verifier."""

import re
from datetime import date
from difflib import SequenceMatcher
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

from green_yield.extraction.pdf_parser import ParsedDocument, PDFPage, normalize_text
from green_yield.schemas.bonds import SPTClause
from green_yield.schemas.common import Citation

_NUMBER_RE = re.compile(r"[-+]?\d+(?:,\d{3})*(?:\.\d+)?")


class CitationCheckStatus(str, Enum):
    """Verification outcome for a single extracted verbatim citation."""

    VERIFIED_EXACT = "verified_exact"
    VERIFIED_FUZZY = "verified_fuzzy"
    PAGE_MISMATCH = "page_mismatch"
    HALLUCINATED_UNVERIFIED = "hallucinated_unverified"


class CitationAuditEntry(BaseModel):
    """Audit result for one Citation against the source PDF pages."""

    field_name: str
    citation: Citation
    status: CitationCheckStatus
    match_score: float = Field(..., ge=0.0, le=1.0)
    detected_page: int | None = None
    numeric_grounded: bool = True
    message: str


class ExtractionAuditReport(BaseModel):
    """Complete audit report for an SLB PDF extraction run."""

    document_title: str
    total_pages: int
    pages_scanned: list[int]
    backend_name: str
    verification_status: Literal["PASSED", "NEEDS_REVIEW", "REJECTED"]
    verified_citations_ratio: float = Field(..., ge=0.0, le=1.0)
    spts: list[SPTClause]
    callable_detected: bool = False
    first_call_date: date | None = None
    call_citations: list[Citation] = Field(default_factory=list)
    citation_audits: list[CitationAuditEntry] = Field(default_factory=list)
    audit_flags: list[str] = Field(default_factory=list)


def _best_sliding_similarity(needle: str, haystack: str) -> float:
    """Compute highest SequenceMatcher ratio over windows matching needle length."""
    if not needle or not haystack:
        return 0.0
    if needle in haystack:
        return 1.0
    if len(haystack) <= len(needle):
        return SequenceMatcher(None, needle, haystack).ratio()

    n_len = len(needle)
    window_sizes = sorted({max(10, int(n_len * 0.85)), n_len, min(len(haystack), int(n_len * 1.15))})
    step = max(1, n_len // 12)
    best = 0.0
    for w_len in window_sizes:
        for start in range(0, max(1, len(haystack) - w_len + 1), step):
            chunk = haystack[start : start + w_len]
            ratio = SequenceMatcher(None, needle, chunk).ratio()
            if ratio > best:
                best = ratio
                if best >= 0.99:
                    return best
    return best


def _extract_numeric_tokens(text: str) -> list[float]:
    """Parse numeric values from normalized text (stripping thousand separators)."""
    tokens: list[float] = []
    for raw in _NUMBER_RE.findall(text):
        cleaned = raw.replace(",", "")
        try:
            tokens.append(float(cleaned))
        except ValueError:
            continue
    return tokens


def _check_numeric_grounding(
    expected_groups: list[list[float]],
    quote_text: str,
) -> tuple[bool, list[str]]:
    """Verify every expected numeric group (accepting aliases like bps vs %) is present."""
    if not expected_groups:
        return True, []
    found_nums = _extract_numeric_tokens(quote_text)
    missing: list[str] = []
    for group in expected_groups:
        matched = any(
            any(abs(found - candidate) <= max(1e-6, 1e-4 * abs(candidate)) for found in found_nums)
            for candidate in group
        )
        if not matched:
            missing.append("/".join(f"{v:g}" for v in group))
    return len(missing) == 0, missing


def verify_citation(
    doc: ParsedDocument,
    citation: Citation,
    field_name: str,
    expected_number_groups: list[list[float]] | None = None,
    fuzzy_threshold: float = 0.85,
) -> CitationAuditEntry:
    """Verify a citation's text, page number, and numeric grounding against ``doc``."""
    norm_quote = normalize_text(citation.verbatim_quote).lower()
    pages_by_num: dict[int, PDFPage] = {p.page_number: p for p in doc.pages}

    cited_page = pages_by_num.get(citation.page_number)
    status = CitationCheckStatus.HALLUCINATED_UNVERIFIED
    match_score = 0.0
    detected_page: int | None = None
    msg = ""

    if cited_page is not None:
        cited_haystack = cited_page.normalized_text.lower()
        if norm_quote in cited_haystack:
            status = CitationCheckStatus.VERIFIED_EXACT
            match_score = 1.0
            detected_page = citation.page_number
            msg = f"Exact quote verified on page {citation.page_number}."
        else:
            sim = _best_sliding_similarity(norm_quote, cited_haystack)
            if sim >= fuzzy_threshold:
                status = CitationCheckStatus.VERIFIED_FUZZY
                match_score = sim
                detected_page = citation.page_number
                msg = (
                    f"Fuzzy match ({sim:.2%}) on cited page {citation.page_number}; "
                    "verify exact wording."
                )
            else:
                match_score = sim

    if status == CitationCheckStatus.HALLUCINATED_UNVERIFIED:
        best_other_score = match_score
        best_other_page: int | None = None
        for page in doc.pages:
            if page.page_number == citation.page_number:
                continue
            other_haystack = page.normalized_text.lower()
            if norm_quote in other_haystack:
                best_other_score = 1.0
                best_other_page = page.page_number
                break
            sim = _best_sliding_similarity(norm_quote, other_haystack)
            if sim > best_other_score:
                best_other_score = sim
                best_other_page = page.page_number

        if best_other_page is not None and best_other_score >= fuzzy_threshold:
            status = CitationCheckStatus.PAGE_MISMATCH
            match_score = best_other_score
            detected_page = best_other_page
            msg = (
                f"Quote not found on cited page {citation.page_number}, but matched on "
                f"page {best_other_page} ({best_other_score:.2%})."
            )
        else:
            msg = (
                f"Quote could not be grounded in document (best similarity "
                f"{best_other_score:.2%})."
            )

    numeric_grounded = True
    if expected_number_groups:
        ok, missing = _check_numeric_grounding(expected_number_groups, citation.verbatim_quote)
        if not ok:
            numeric_grounded = False
            msg = f"{msg} Missing expected numeric value(s) in quote: {', '.join(missing)}."

    return CitationAuditEntry(
        field_name=field_name,
        citation=citation,
        status=status,
        match_score=round(match_score, 4),
        detected_page=detected_page,
        numeric_grounded=numeric_grounded,
        message=msg.strip(),
    )


def audit_extraction(
    doc: ParsedDocument,
    pages_scanned: list[int],
    backend_name: str,
    spts: list[SPTClause],
    callable_detected: bool = False,
    first_call_date: date | None = None,
    call_citations: list[Citation] | None = None,
    fuzzy_threshold: float = 0.85,
) -> ExtractionAuditReport:
    """Run full verification and numeric grounding over an extraction payload."""
    call_cits = call_citations or []
    audits: list[CitationAuditEntry] = []
    flags: list[str] = []

    if not spts:
        flags.append("NO_SPTS_EXTRACTED")

    for idx, spt in enumerate(spts):
        if not spt.citations:
            flags.append(f"MISSING_CITATION:spts[{idx}]")
            continue
        expected_groups = [
            [spt.target_value],
            [spt.step_up_bps, spt.step_up_bps / 100.0],
        ]
        for c_idx, cit in enumerate(spt.citations):
            audits.append(
                verify_citation(
                    doc=doc,
                    citation=cit,
                    field_name=f"spts[{idx}].citations[{c_idx}]",
                    expected_number_groups=expected_groups,
                    fuzzy_threshold=fuzzy_threshold,
                )
            )

    if callable_detected and not call_cits:
        flags.append("MISSING_CITATION:call_provision")

    for c_idx, cit in enumerate(call_cits):
        audits.append(
            verify_citation(
                doc=doc,
                citation=cit,
                field_name=f"call_citations[{c_idx}]",
                expected_number_groups=None,
                fuzzy_threshold=fuzzy_threshold,
            )
        )

    for entry in audits:
        if entry.status == CitationCheckStatus.HALLUCINATED_UNVERIFIED:
            flags.append(f"HALLUCINATED_QUOTE:{entry.field_name}")
        elif entry.status == CitationCheckStatus.PAGE_MISMATCH:
            flags.append(f"PAGE_MISMATCH:{entry.field_name}")
        elif entry.status == CitationCheckStatus.VERIFIED_FUZZY:
            flags.append(f"FUZZY_MATCH:{entry.field_name}")
        if not entry.numeric_grounded:
            flags.append(f"UNGROUNDED_NUMBER:{entry.field_name}")

    total_cits = len(audits)
    verified_cits = sum(
        1
        for a in audits
        if a.status in (CitationCheckStatus.VERIFIED_EXACT, CitationCheckStatus.VERIFIED_FUZZY)
        and a.numeric_grounded
    )
    ratio = (verified_cits / total_cits) if total_cits > 0 else 0.0

    has_rejection = (
        not spts
        or any(f.startswith("MISSING_CITATION") for f in flags)
        or any(a.status == CitationCheckStatus.HALLUCINATED_UNVERIFIED for a in audits)
        or any(not a.numeric_grounded for a in audits)
    )
    has_review = any(
        a.status in (CitationCheckStatus.PAGE_MISMATCH, CitationCheckStatus.VERIFIED_FUZZY)
        for a in audits
    )

    if has_rejection:
        status: Literal["PASSED", "NEEDS_REVIEW", "REJECTED"] = "REJECTED"
    elif has_review:
        status = "NEEDS_REVIEW"
    else:
        status = "PASSED"

    return ExtractionAuditReport(
        document_title=doc.document_title,
        total_pages=doc.total_pages,
        pages_scanned=pages_scanned,
        backend_name=backend_name,
        verification_status=status,
        verified_citations_ratio=round(ratio, 4),
        spts=spts,
        callable_detected=callable_detected,
        first_call_date=first_call_date,
        call_citations=call_cits,
        citation_audits=audits,
        audit_flags=flags,
    )
