"""Pluggable SLB clause extraction backends (Gemini LLM + Deterministic offline)."""

import json
import os
import re
from datetime import date, datetime
from pathlib import Path
from typing import Protocol

import httpx
from pydantic import BaseModel, Field

from green_yield.extraction.pdf_parser import (
    ParsedDocument,
    PDFPage,
    parse_pdf,
    parse_pdf_bytes,
    select_relevant_pages,
)
from green_yield.extraction.verifier import ExtractionAuditReport, audit_extraction
from green_yield.schemas.bonds import SPTClause
from green_yield.schemas.common import Citation, PayoutType

_MONTH_NAMES = (
    "January|February|March|April|May|June|July|August|September|October|November|December"
)
_DATE_PATTERN = (
    rf"(?:\d{{4}}-\d{{2}}-\d{{2}}|"
    rf"\d{{1,2}}\s+(?:{_MONTH_NAMES})\s+\d{{4}}|"
    rf"(?:{_MONTH_NAMES})\s+\d{{1,2}},\s+\d{{4}})"
)


class RawExtractionPayload(BaseModel):
    """Structured SLB terms returned by any extraction backend prior to audit."""

    spts: list[SPTClause] = Field(default_factory=list)
    callable_detected: bool = False
    first_call_date: date | None = None
    call_citations: list[Citation] = Field(default_factory=list)


class ClauseExtractorBackend(Protocol):
    """Protocol implemented by both LLM and deterministic PDF extraction backends."""

    name: str

    def extract(
        self,
        doc: ParsedDocument,
        selected_pages: list[PDFPage],
    ) -> RawExtractionPayload: ...


def _parse_flexible_date(raw: str) -> date:
    cleaned = re.sub(r"\s+", " ", raw.strip())
    for fmt in ("%Y-%m-%d", "%d %B %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Could not parse date string: {raw!r}")


class DeterministicSLBExtractor:
    """Zero-API deterministic pattern extractor for standardized SLB term sheets."""

    name: str = "deterministic_regex"

    def extract(
        self,
        doc: ParsedDocument,
        selected_pages: list[PDFPage],
    ) -> RawExtractionPayload:
        spts: list[SPTClause] = []
        callable_detected = False
        first_call_date: date | None = None
        call_citations: list[Citation] = []

        for page in selected_pages:
            text = page.normalized_text
            lower = text.lower()

            if ("step-up" in lower or "step up" in lower or "redemption premium" in lower) and (
                "target" in lower or "spt" in lower or "emissions" in lower
            ):
                spt = self._parse_spt_from_page(doc, page)
                if spt is not None:
                    spts.append(spt)

            if not callable_detected and any(
                kw in lower for kw in ("optional redemption", "par call", "first call date")
            ):
                call_date = self._parse_call_date(text)
                if call_date is not None:
                    callable_detected = True
                    first_call_date = call_date
                    quote = self._extract_matching_snippet(
                        text,
                        ("optional redemption", "par call", "first call", "redeem"),
                    )
                    call_citations.append(
                        Citation(
                            document_title=doc.document_title,
                            document_url=doc.source_path,
                            page_number=page.page_number,
                            verbatim_quote=quote,
                        )
                    )

        return RawExtractionPayload(
            spts=spts,
            callable_detected=callable_detected,
            first_call_date=first_call_date,
            call_citations=call_citations,
        )

    def _extract_matching_snippet(
        self,
        normalized_page_text: str,
        keywords: tuple[str, ...],
        max_len: int = 380,
    ) -> str:
        """Pick sentences containing key phrases directly from normalized page text."""
        sentences = re.split(r"(?<=[.!?])\s+", normalized_page_text)
        matched = [
            s for s in sentences if any(kw in s.lower() for kw in keywords)
        ]
        snippet = " ".join(matched) if matched else normalized_page_text[:max_len]
        if len(snippet) > max_len:
            # Prefer a contiguous single-sentence or bounded slice from normalized_page_text
            for s in matched:
                if s in normalized_page_text and len(s) >= 20:
                    return s[:max_len]
            return normalized_page_text[:max_len]
        if snippet in normalized_page_text:
            return snippet
        return matched[0][:max_len] if matched else normalized_page_text[:max_len]

    def _parse_spt_from_page(
        self,
        doc: ParsedDocument,
        page: PDFPage,
    ) -> SPTClause | None:
        text = page.normalized_text

        kpi_match = re.search(
            r"(?:KPI|Key Performance Indicator)\s*[:\-]\s*([^.(;]+?)(?:\s*\(([^)]+)\))?(?:[.;]|$)",
            text,
            re.IGNORECASE,
        )
        if kpi_match:
            kpi_name = kpi_match.group(1).strip()
            kpi_unit = (kpi_match.group(2) or "unit").strip()
        else:
            kpi_name = "Scope 1 GHG Emissions Intensity"
            unit_m = re.search(
                r"(gCO2eq/kWh|kgCO2/t\.cem|tCO2e/t\.prod|tCO2e/MWh|ktCO2e|%)",
                text,
                re.IGNORECASE,
            )
            kpi_unit = unit_m.group(1) if unit_m else "unit"

        base_match = re.search(
            r"(?:(\d{4})\s+baseline(?:\s+of)?\s+|baseline\s*\(?(\d{4})\)?\s*[:\-]?\s*)([\d,]+(?:\.\d+)?)",
            text,
            re.IGNORECASE,
        )
        baseline_year = int(base_match.group(1) or base_match.group(2)) if base_match else 2020
        baseline_val = float(base_match.group(3).replace(",", "")) if base_match else 100.0

        target_match = re.search(
            rf"(?:targets?|SPT|reduce[^.]*?to|or lower|equal to or below)\s*(?:of\s+|:?\s*)?"
            rf"([\d,]+(?:\.\d+)?)\s*(?:[a-zA-Z0-9/%.]+)?\s*(?:by|on)\s+({_DATE_PATTERN})",
            text,
            re.IGNORECASE,
        )
        if not target_match:
            return None

        target_val = float(target_match.group(1).replace(",", ""))
        obs_date = _parse_flexible_date(target_match.group(2))

        bps_match = re.search(
            r"(?:increase|step[- ]up|premium)[^.]*?(\d+(?:\.\d+)?)\s*(?:bps|basis points)",
            text,
            re.IGNORECASE,
        )
        if bps_match:
            step_up_bps = float(bps_match.group(1))
        else:
            pct_match = re.search(
                r"(?:increase|step[- ]up|premium)[^.]*?(\d+(?:\.\d+)?)\s*%",
                text,
                re.IGNORECASE,
            )
            if not pct_match:
                return None
            step_up_bps = float(pct_match.group(1)) * 100.0

        eff_match = re.search(
            rf"(?:effective(?:\s+from|\s+on)?|commencing\s+on|interest payment date\s+on)\s+({_DATE_PATTERN})",
            text,
            re.IGNORECASE,
        )
        eff_date = _parse_flexible_date(eff_match.group(1)) if eff_match else obs_date

        direction = "increase" if "increase" in text.lower() and "renewable" in text.lower() else "decrease"
        payout = (
            PayoutType.REDEMPTION_PREMIUM
            if "redemption premium" in text.lower()
            else PayoutType.COUPON_STEP_UP
        )

        # Anchor citation verbatim on the exact sentences containing the target and step-up
        sentences = re.split(r"(?<=[.!?])\s+", text)
        relevant_sentences = [
            s
            for s in sentences
            if any(
                kw in s.lower()
                for kw in ("target", "spt", "step-up", "step up", "bps", "basis points", "baseline")
            )
        ]
        quote = " ".join(relevant_sentences)
        if quote not in text or len(quote) < 5:
            quote = text[:400]

        return SPTClause(
            kpi_name=kpi_name,
            kpi_unit=kpi_unit,
            baseline_year=baseline_year,
            baseline_value=baseline_val,
            target_value=target_val,
            direction=direction,
            target_observation_date=obs_date,
            step_up_bps=step_up_bps,
            step_up_effective_date=eff_date,
            payout_type=payout,
            citations=[
                Citation(
                    document_title=doc.document_title,
                    document_url=doc.source_path,
                    page_number=page.page_number,
                    verbatim_quote=quote,
                )
            ],
        )

    def _parse_call_date(self, text: str) -> date | None:
        m = re.search(
            rf"(?:on or after|first call date[:\s]+|par call(?:\s+date)?[:\s]+)\s*({_DATE_PATTERN})",
            text,
            re.IGNORECASE,
        )
        if not m:
            return None
        return _parse_flexible_date(m.group(1))


class GeminiSLBExtractor:
    """Production Gemini structured-JSON extractor with strict verbatim citation prompts."""

    name: str = "gemini_structured_json"

    def __init__(
        self,
        api_key: str | None = None,
        model: str = "gemini-2.5-flash",
        http_client: httpx.Client | None = None,
        timeout_seconds: float = 45.0,
    ) -> None:
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY", "")
        self.model = model
        self._http_client = http_client
        self.timeout_seconds = timeout_seconds

    def extract(
        self,
        doc: ParsedDocument,
        selected_pages: list[PDFPage],
    ) -> RawExtractionPayload:
        if not self.api_key:
            raise RuntimeError("GEMINI_API_KEY is required for GeminiSLBExtractor.")

        pages_block = "\n\n".join(
            f"[PAGE {p.page_number}]\n{p.normalized_text}" for p in selected_pages
        )
        prompt = (
            "You are a Sustainable Debt Capital Markets analyst extracting Sustainability-Linked "
            "Bond (SLB) contract terms from an offering document.\n"
            f"Document title: {doc.document_title}\n\n"
            "Return ONLY valid JSON matching this schema:\n"
            "{\n"
            '  "spts": [{\n'
            '    "kpi_name": str, "kpi_unit": str, "baseline_year": int,\n'
            '    "baseline_value": float, "target_value": float,\n'
            '    "direction": "decrease" | "increase",\n'
            '    "target_observation_date": "YYYY-MM-DD",\n'
            '    "step_up_bps": float, "step_up_effective_date": "YYYY-MM-DD",\n'
            '    "payout_type": "coupon_step_up" | "redemption_premium",\n'
            '    "citations": [{"document_title": str, "page_number": int, "verbatim_quote": str}]\n'
            "  }],\n"
            '  "callable_detected": bool,\n'
            '  "first_call_date": "YYYY-MM-DD" | null,\n'
            '  "call_citations": [{"document_title": str, "page_number": int, "verbatim_quote": str}]\n'
            "}\n\n"
            "CRITICAL AUDIT RULE: Every verbatim_quote MUST be copied character-for-character from "
            "the [PAGE N] block where page_number == N, and must contain the exact target_value and "
            "step_up_bps (or % equivalent).\n\n"
            f"DOCUMENT EXCERPTS:\n{pages_block}"
        )

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={self.api_key}"
        )
        body = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.0,
                "responseMimeType": "application/json",
            },
        }

        if self._http_client is not None:
            resp = self._http_client.post(url, json=body)
            resp.raise_for_status()
            data = resp.json()
        else:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.post(url, json=body)
                resp.raise_for_status()
                data = resp.json()

        raw_text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
        if raw_text.startswith("```"):
            raw_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text, flags=re.DOTALL)
        return RawExtractionPayload.model_validate(json.loads(raw_text))


def _run_extraction_and_audit(
    doc: ParsedDocument,
    backend: ClauseExtractorBackend | None = None,
    max_pages: int = 10,
) -> ExtractionAuditReport:
    selected = select_relevant_pages(doc, max_pages=max_pages)
    if backend is None:
        if os.environ.get("GEMINI_API_KEY"):
            backend = GeminiSLBExtractor()
        else:
            backend = DeterministicSLBExtractor()

    payload = backend.extract(doc, selected)
    return audit_extraction(
        doc=doc,
        pages_scanned=[p.page_number for p in selected],
        backend_name=backend.name,
        spts=payload.spts,
        callable_detected=payload.callable_detected,
        first_call_date=payload.first_call_date,
        call_citations=payload.call_citations,
    )


def extract_and_audit_slb_pdf(
    pdf_path: Path | str,
    backend: ClauseExtractorBackend | None = None,
    document_title: str | None = None,
    max_pages: int = 10,
) -> ExtractionAuditReport:
    """Parse an SLB PDF on disk, extract structured terms, and verify every citation."""
    doc = parse_pdf(pdf_path, document_title=document_title)
    return _run_extraction_and_audit(doc, backend=backend, max_pages=max_pages)


def extract_and_audit_slb_pdf_bytes(
    pdf_bytes: bytes,
    document_title: str,
    backend: ClauseExtractorBackend | None = None,
    max_pages: int = 10,
) -> ExtractionAuditReport:
    """Parse an in-memory SLB PDF upload, extract terms, and verify every citation."""
    doc = parse_pdf_bytes(pdf_bytes, document_title=document_title)
    return _run_extraction_and_audit(doc, backend=backend, max_pages=max_pages)
