"""FastAPI REST application serving the Green-Yield quant and extraction engine."""

import os
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from green_yield import __version__
from green_yield.api.service import (
    CurveResponse,
    GreenYieldService,
    IssuerDetailResponse,
    UniverseResponse,
)
from green_yield.extraction import ExtractionAuditReport, extract_and_audit_slb_pdf_bytes
from green_yield.quant.structuring import (
    DCMOptimizationResult,
    DCMSandboxParams,
    DCMStructureEvaluation,
)


def create_app(db_path: Path | str | None = None) -> FastAPI:
    """Create a configured FastAPI application bound to ``db_path``."""
    app = FastAPI(
        title="Green-Yield API",
        version=__version__,
        description=(
            "Quantitative SLB pricing, Monte Carlo SPT option valuation, "
            "4-factor greenwashing forensics, and Sell-Side DCM structuring API."
        ),
    )

    extra_origins = [
        o.strip()
        for o in os.environ.get("CORS_ORIGINS", "").split(",")
        if o.strip()
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", *extra_origins],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    service = GreenYieldService(db_path=db_path)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.get("/api/curves", response_model=list[CurveResponse])
    def get_curves() -> list[CurveResponse]:
        return service.get_curves()

    @app.get("/api/universe", response_model=UniverseResponse)
    def get_universe() -> UniverseResponse:
        return service.get_universe()

    @app.get("/api/issuers/{issuer_id}", response_model=IssuerDetailResponse)
    def get_issuer_detail(issuer_id: str) -> IssuerDetailResponse:
        try:
            return service.get_issuer_detail(issuer_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post(
        "/api/issuers/{issuer_id}/sandbox",
        response_model=DCMStructureEvaluation,
    )
    def run_dcm_sandbox(
        issuer_id: str,
        params: DCMSandboxParams,
    ) -> DCMStructureEvaluation:
        try:
            return service.run_sandbox(issuer_id, params)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post(
        "/api/issuers/{issuer_id}/optimize",
        response_model=DCMOptimizationResult,
    )
    def optimize_dcm_structure(issuer_id: str) -> DCMOptimizationResult:
        try:
            return service.optimize_structure(issuer_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post(
        "/api/extraction/audit-pdf",
        response_model=ExtractionAuditReport,
    )
    async def audit_slb_pdf(
        file: Annotated[UploadFile, File(...)],
    ) -> ExtractionAuditReport:
        filename = file.filename or "uploaded_slb.pdf"
        if not filename.lower().endswith(".pdf"):
            raise HTTPException(
                status_code=400,
                detail="Only PDF files are supported for SLB clause extraction.",
            )
        pdf_bytes = await file.read()
        if not pdf_bytes:
            raise HTTPException(status_code=400, detail="Uploaded PDF file is empty.")
        return extract_and_audit_slb_pdf_bytes(
            pdf_bytes=pdf_bytes,
            document_title=Path(filename).stem,
        )

    return app


app = create_app()
