"""Auditable PDF and IFRS S2 document extraction pipeline."""

from green_yield.extraction.pdf_parser import (
    DEFAULT_SLB_KEYWORDS,
    ParsedDocument,
    PDFPage,
    normalize_text,
    parse_pdf,
    parse_pdf_bytes,
    select_relevant_pages,
)
from green_yield.extraction.slb_extractor import (
    ClauseExtractorBackend,
    DeterministicSLBExtractor,
    GeminiSLBExtractor,
    RawExtractionPayload,
    extract_and_audit_slb_pdf,
    extract_and_audit_slb_pdf_bytes,
)
from green_yield.extraction.verifier import (
    CitationAuditEntry,
    CitationCheckStatus,
    ExtractionAuditReport,
    audit_extraction,
    verify_citation,
)

__all__ = [
    "DEFAULT_SLB_KEYWORDS",
    "CitationAuditEntry",
    "CitationCheckStatus",
    "ClauseExtractorBackend",
    "DeterministicSLBExtractor",
    "ExtractionAuditReport",
    "GeminiSLBExtractor",
    "PDFPage",
    "ParsedDocument",
    "RawExtractionPayload",
    "audit_extraction",
    "extract_and_audit_slb_pdf",
    "extract_and_audit_slb_pdf_bytes",
    "normalize_text",
    "parse_pdf",
    "parse_pdf_bytes",
    "select_relevant_pages",
    "verify_citation",
]
