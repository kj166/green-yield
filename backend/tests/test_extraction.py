"""Tests for page-indexed PDF extraction, Gemini mock backend, and citation auditing."""

import json
from datetime import date
from pathlib import Path

import httpx
import pymupdf

from green_yield.extraction import (
    CitationCheckStatus,
    DeterministicSLBExtractor,
    GeminiSLBExtractor,
    ParsedDocument,
    PDFPage,
    RawExtractionPayload,
    extract_and_audit_slb_pdf,
    parse_pdf,
    select_relevant_pages,
)
from green_yield.schemas import Citation, PayoutType, SPTClause

PAGE_4_TEXT = (
    "Section 4.2 Sustainability Performance Target and Step-Up Condition. "
    "KPI: Scope 1 GHG Emissions Intensity (gCO2eq/kWh). "
    "From a 2020 baseline of 400.0 gCO2eq/kWh, the Issuer commits to reduce Scope 1 "
    "GHG emissions intensity to a target of 180.0 gCO2eq/kWh by 31 December 2028. "
    "If the Issuer fails to satisfy this Sustainability Performance Target, the coupon "
    "shall be subject to a step-up of 25 bps (0.25%) per annum effective from 15 June 2029."
)

PAGE_6_TEXT = (
    "Section 7.1 Optional Redemption (Par Call). "
    "The Issuer may redeem the Notes in whole or in part at par plus accrued interest "
    "on or after 15 March 2029 upon giving not less than 15 days notice."
)


def _create_sample_slb_pdf(path: Path) -> Path:
    """Create a realistic 6-page synthetic SLB Offering Circular PDF for testing."""
    pages_content = [
        "OFFERING CIRCULAR - EXAMPLE ENERGY FINANCE B.V. EUR 750,000,000 NOTES DUE 2032.",
        "RISK FACTORS: General macroeconomic, regulatory, and liquidity considerations apply.",
        "TAXATION: Payments on the Notes are subject to customary withholding tax rules.",
        PAGE_4_TEXT,
        "SUBSCRIPTION AND SALE: Joint Bookrunners have agreed to customary selling restrictions.",
        PAGE_6_TEXT,
    ]
    doc = pymupdf.open()
    for content in pages_content:
        page = doc.new_page()
        page.insert_textbox(pymupdf.Rect(50, 50, 545, 750), content, fontsize=10)
    doc.save(path)
    doc.close()
    return path


def test_pdf_parsing_and_page_selection(tmp_path: Path) -> None:
    pdf_path = _create_sample_slb_pdf(tmp_path / "sample_slb.pdf")
    doc = parse_pdf(pdf_path, document_title="Sample Utility SLB OC")
    assert doc.total_pages == 6

    selected = select_relevant_pages(doc, max_pages=2)
    assert [p.page_number for p in selected] == [4, 6]


def test_end_to_end_deterministic_extraction_and_audit_pass(tmp_path: Path) -> None:
    pdf_path = _create_sample_slb_pdf(tmp_path / "sample_slb.pdf")
    report = extract_and_audit_slb_pdf(
        pdf_path,
        backend=DeterministicSLBExtractor(),
        document_title="Sample Utility SLB OC",
    )

    assert report.verification_status == "PASSED"
    assert report.verified_citations_ratio == 1.0
    assert report.audit_flags == []
    assert len(report.spts) == 1

    spt = report.spts[0]
    assert spt.kpi_name == "Scope 1 GHG Emissions Intensity"
    assert spt.kpi_unit == "gCO2eq/kWh"
    assert spt.baseline_year == 2020
    assert spt.baseline_value == 400.0
    assert spt.target_value == 180.0
    assert spt.target_observation_date == date(2028, 12, 31)
    assert spt.step_up_bps == 25.0
    assert spt.step_up_effective_date == date(2029, 6, 15)
    assert spt.payout_type == PayoutType.COUPON_STEP_UP

    assert report.callable_detected is True
    assert report.first_call_date == date(2029, 3, 15)
    assert all(a.status == CitationCheckStatus.VERIFIED_EXACT for a in report.citation_audits)


def test_verifier_rejects_hallucinated_quote(tmp_path: Path) -> None:
    pdf_path = _create_sample_slb_pdf(tmp_path / "sample_slb.pdf")

    class HallucinatingBackend:
        name = "mock_hallucinator"

        def extract(self, doc: ParsedDocument, selected_pages: list[PDFPage]) -> RawExtractionPayload:
            return RawExtractionPayload(
                spts=[
                    SPTClause(
                        kpi_name="Scope 1 GHG Emissions Intensity",
                        kpi_unit="gCO2eq/kWh",
                        baseline_year=2020,
                        baseline_value=400.0,
                        target_value=180.0,
                        target_observation_date=date(2028, 12, 31),
                        step_up_bps=25.0,
                        step_up_effective_date=date(2029, 6, 15),
                        citations=[
                            Citation(
                                document_title=doc.document_title,
                                page_number=4,
                                verbatim_quote="Completely fabricated clause promising 180 and 25 bps.",
                            )
                        ],
                    )
                ]
            )

    report = extract_and_audit_slb_pdf(pdf_path, backend=HallucinatingBackend())
    assert report.verification_status == "REJECTED"
    assert report.citation_audits[0].status == CitationCheckStatus.HALLUCINATED_UNVERIFIED
    assert any(f.startswith("HALLUCINATED_QUOTE") for f in report.audit_flags)


def test_verifier_flags_page_mismatch(tmp_path: Path) -> None:
    pdf_path = _create_sample_slb_pdf(tmp_path / "sample_slb.pdf")

    class WrongPageBackend:
        name = "mock_wrong_page"

        def extract(self, doc: ParsedDocument, selected_pages: list[PDFPage]) -> RawExtractionPayload:
            return RawExtractionPayload(
                spts=[
                    SPTClause(
                        kpi_name="Scope 1 GHG Emissions Intensity",
                        kpi_unit="gCO2eq/kWh",
                        baseline_year=2020,
                        baseline_value=400.0,
                        target_value=180.0,
                        target_observation_date=date(2028, 12, 31),
                        step_up_bps=25.0,
                        step_up_effective_date=date(2029, 6, 15),
                        citations=[
                            Citation(
                                document_title=doc.document_title,
                                page_number=2,  # Real quote actually lives on Page 4!
                                verbatim_quote=(
                                    "From a 2020 baseline of 400.0 gCO2eq/kWh, the Issuer commits "
                                    "to reduce Scope 1 GHG emissions intensity to a target of 180.0 "
                                    "gCO2eq/kWh by 31 December 2028. If the Issuer fails to satisfy "
                                    "this Sustainability Performance Target, the coupon shall be "
                                    "subject to a step-up of 25 bps (0.25%) per annum effective "
                                    "from 15 June 2029."
                                ),
                            )
                        ],
                    )
                ]
            )

    report = extract_and_audit_slb_pdf(pdf_path, backend=WrongPageBackend())
    assert report.verification_status == "NEEDS_REVIEW"
    assert report.citation_audits[0].status == CitationCheckStatus.PAGE_MISMATCH
    assert report.citation_audits[0].detected_page == 4
    assert any(f.startswith("PAGE_MISMATCH") for f in report.audit_flags)


def test_verifier_rejects_numeric_hallucination(tmp_path: Path) -> None:
    pdf_path = _create_sample_slb_pdf(tmp_path / "sample_slb.pdf")

    class NumericHallucinatorBackend:
        name = "mock_bad_number"

        def extract(self, doc: ParsedDocument, selected_pages: list[PDFPage]) -> RawExtractionPayload:
            return RawExtractionPayload(
                spts=[
                    SPTClause(
                        kpi_name="Scope 1 GHG Emissions Intensity",
                        kpi_unit="gCO2eq/kWh",
                        baseline_year=2020,
                        baseline_value=400.0,
                        target_value=180.0,
                        target_observation_date=date(2028, 12, 31),
                        step_up_bps=75.0,  # Wrong number: PDF says 25 bps!
                        step_up_effective_date=date(2029, 6, 15),
                        citations=[
                            Citation(
                                document_title=doc.document_title,
                                page_number=4,
                                verbatim_quote=PAGE_4_TEXT,
                            )
                        ],
                    )
                ]
            )

    report = extract_and_audit_slb_pdf(pdf_path, backend=NumericHallucinatorBackend())
    assert report.verification_status == "REJECTED"
    assert report.citation_audits[0].status == CitationCheckStatus.VERIFIED_EXACT
    assert report.citation_audits[0].numeric_grounded is False
    assert any(f.startswith("UNGROUNDED_NUMBER") for f in report.audit_flags)


def test_gemini_backend_with_mock_transport(tmp_path: Path) -> None:
    pdf_path = _create_sample_slb_pdf(tmp_path / "sample_slb.pdf")
    captured_prompt: dict[str, str] = {}

    mock_json = {
        "spts": [
            {
                "kpi_name": "Scope 1 GHG Emissions Intensity",
                "kpi_unit": "gCO2eq/kWh",
                "baseline_year": 2020,
                "baseline_value": 400.0,
                "target_value": 180.0,
                "direction": "decrease",
                "target_observation_date": "2028-12-31",
                "step_up_bps": 25.0,
                "step_up_effective_date": "2029-06-15",
                "payout_type": "coupon_step_up",
                "citations": [
                    {
                        "document_title": "Sample Utility SLB OC",
                        "page_number": 4,
                        "verbatim_quote": PAGE_4_TEXT,
                    }
                ],
            }
        ],
        "callable_detected": True,
        "first_call_date": "2029-03-15",
        "call_citations": [
            {
                "document_title": "Sample Utility SLB OC",
                "page_number": 6,
                "verbatim_quote": PAGE_6_TEXT,
            }
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        captured_prompt["text"] = body["contents"][0]["parts"][0]["text"]
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": json.dumps(mock_json)}]}}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    backend = GeminiSLBExtractor(api_key="test-key", http_client=client)

    report = extract_and_audit_slb_pdf(
        pdf_path,
        backend=backend,
        document_title="Sample Utility SLB OC",
    )

    assert "[PAGE 4]" in captured_prompt["text"]
    assert "[PAGE 6]" in captured_prompt["text"]
    assert report.backend_name == "gemini_structured_json"
    assert report.verification_status == "PASSED"
    assert report.verified_citations_ratio == 1.0
    assert report.first_call_date == date(2029, 3, 15)
