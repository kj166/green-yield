"""Tests for 4-factor greenwashing forensics, DCM optimizer, and FastAPI endpoints."""

from datetime import date
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

from green_yield.api import GreenYieldService, create_app
from green_yield.data import get_connection, save_curve_snapshot, save_universe_bundle
from green_yield.data.universe_loader import load_universe_seed
from green_yield.quant import (
    DCMSandboxParams,
    ForensicStatus,
    ZeroCurve,
    compute_issuer_greenium,
    evaluate_slb_forensics,
    price_slb_option,
    simulate_dcm_structure,
)
from green_yield.schemas import Currency, YieldCurvePoint, YieldCurveSnapshot


def _seed_test_db(db_path: Path) -> Path:
    bundle = load_universe_seed()
    usd_snap = YieldCurveSnapshot(
        currency=Currency.USD,
        as_of_date=date(2026, 12, 3),
        source="TEST_UST",
        curve_type="par",
        compounding="semi_annual",
        points=[
            YieldCurvePoint(tenor_years=0.5, rate=0.045),
            YieldCurvePoint(tenor_years=2.0, rate=0.048),
            YieldCurvePoint(tenor_years=5.0, rate=0.049),
            YieldCurvePoint(tenor_years=10.0, rate=0.051),
            YieldCurvePoint(tenor_years=20.0, rate=0.054),
        ],
    )
    eur_snap = YieldCurveSnapshot(
        currency=Currency.EUR,
        as_of_date=date(2026, 12, 3),
        source="TEST_ECB",
        curve_type="zero",
        compounding="continuous",
        points=[
            YieldCurvePoint(tenor_years=0.5, rate=0.028),
            YieldCurvePoint(tenor_years=2.0, rate=0.030),
            YieldCurvePoint(tenor_years=5.0, rate=0.031),
            YieldCurvePoint(tenor_years=10.0, rate=0.033),
        ],
    )
    conn = get_connection(db_path)
    try:
        save_curve_snapshot(conn, usd_snap)
        save_curve_snapshot(conn, eur_snap)
        save_universe_bundle(conn, bundle)
    finally:
        conn.close()
    return db_path


def _sample_pdf_bytes() -> bytes:
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_textbox(
        pymupdf.Rect(50, 50, 545, 750),
        "OFFERING CIRCULAR SUMMARY.",
        fontsize=10,
    )
    p2 = doc.new_page()
    p2.insert_textbox(
        pymupdf.Rect(50, 50, 545, 750),
        (
            "KPI: Scope 1 GHG Emissions Intensity (gCO2eq/kWh). "
            "From a 2020 baseline of 400.0 gCO2eq/kWh, the Issuer targets 180.0 gCO2eq/kWh "
            "by 31 December 2028, failing which a step-up of 25 bps applies effective 15 June 2029."
        ),
        fontsize=10,
    )
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_forensics_flags_real_world_loopholes(tmp_path: Path) -> None:
    db_path = _seed_test_db(tmp_path / "forensics.duckdb")
    service = GreenYieldService(db_path=db_path)
    bundle = load_universe_seed()
    quotes = {q.isin: q for q in bundle.quotes}
    ctx, histories = service._load_context()

    reports = {}
    for slb in ctx.slbs:
        zc = ctx.curves[slb.currency]
        g = compute_issuer_greenium(
            slb, quotes[slb.isin], ctx.vanillas, quotes, zc, ctx.valuation_date
        )
        val = price_slb_option(
            slb, g, histories[slb.issuer_id], zc, ctx.valuation_date, n_paths=3000
        )
        reports[slb.issuer_id] = evaluate_slb_forensics(slb, ctx.issuers[slb.issuer_id], val)

    # Teva: call-before-step-up escape hatch must FAIL with 0 pts
    teva_checks = {c.code: c for c in reports["TEVA"].checks}
    assert reports["TEVA"].has_call_before_step_up_risk is True
    assert teva_checks["CALL_BEFORE_STEP_UP"].status == ForensicStatus.FAIL
    assert teva_checks["CALL_BEFORE_STEP_UP"].score == 0.0

    # JBS: material Scope 3 excluded + short tail must FAIL
    jbs_checks = {c.code: c for c in reports["JBS"].checks}
    assert reports["JBS"].scope3_material_excluded is True
    assert jbs_checks["MATERIALITY_AMBITION"].status == ForensicStatus.FAIL
    assert jbs_checks["PENALTY_TAIL"].status == ForensicStatus.FAIL

    # UltraTech & Holcim: late observation short tail must FAIL
    assert {c.code: c for c in reports["ULTRATECH"].checks}["PENALTY_TAIL"].status == ForensicStatus.FAIL
    assert {c.code: c for c in reports["HOLCIM"].checks}["PENALTY_TAIL"].status == ForensicStatus.FAIL

    # Enel has stronger tail + SBTi alignment than JBS or Teva
    assert reports["ENEL"].credibility_score > reports["JBS"].credibility_score
    assert reports["ENEL"].credibility_score > reports["TEVA"].credibility_score


def test_dcm_structuring_optimizer_improves_credibility(tmp_path: Path) -> None:
    db_path = _seed_test_db(tmp_path / "opt.duckdb")
    service = GreenYieldService(db_path=db_path)

    for iss_id in ("TEVA", "JBS"):
        opt = service.optimize_structure(iss_id)
        assert opt.recommended.credibility_score > opt.current.credibility_score
        assert opt.recommended.call_protected is True
        assert opt.recommended.proposed_step_up_bps >= opt.current.proposed_step_up_bps
        assert len(opt.recommendations) >= 2

    # Sandbox monotonicity: higher step-up bps strictly raises conditional PV & option bps
    ctx, histories = service._load_context()
    issuer, slb = service._find_slb(ctx, "ULTRATECH")
    zc: ZeroCurve = ctx.curves[slb.currency]
    greenium = compute_issuer_greenium(
        slb, ctx.quotes[slb.isin], ctx.vanillas, ctx.quotes, zc, ctx.valuation_date
    )
    low = simulate_dcm_structure(
        slb,
        issuer,
        greenium,
        histories["ULTRATECH"],
        zc,
        ctx.valuation_date,
        DCMSandboxParams(step_up_bps=25.0, observation_year=2027),
    )
    high = simulate_dcm_structure(
        slb,
        issuer,
        greenium,
        histories["ULTRATECH"],
        zc,
        ctx.valuation_date,
        DCMSandboxParams(step_up_bps=125.0, observation_year=2027),
    )
    assert high.conditional_penalty_pv_per_100 == pytest.approx(
        low.conditional_penalty_pv_per_100 * 5.0, rel=1e-6
    )
    assert high.option_value_bps > low.option_value_bps


def test_fastapi_endpoints_end_to_end(tmp_path: Path) -> None:
    db_path = _seed_test_db(tmp_path / "api.duckdb")
    app = create_app(db_path=db_path)
    client = TestClient(app)

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    curves = client.get("/api/curves")
    assert curves.status_code == 200
    assert {c["currency"] for c in curves.json()} == {"USD", "EUR"}

    universe = client.get("/api/universe")
    assert universe.status_code == 200
    uni_data = universe.json()
    assert uni_data["total_issuers"] == 10
    assert len(uni_data["issuers"]) == 10

    enel = client.get("/api/issuers/enel")
    assert enel.status_code == 200
    enel_data = enel.json()
    assert enel_data["issuer"]["issuer_id"] == "ENEL"
    assert enel_data["backtest"] is not None
    assert enel_data["backtest"]["as_of_year"] == 2022
    assert enel_data["backtest"]["actual_missed"] is True
    assert len(enel_data["greenium"]["vanilla_points"]) == 2

    missing = client.get("/api/issuers/UNKNOWN")
    assert missing.status_code == 404

    sandbox = client.post(
        "/api/issuers/TEVA/sandbox",
        json={"step_up_bps": 75.0, "remove_call_before_step_up": True},
    )
    assert sandbox.status_code == 200
    assert sandbox.json()["call_protected"] is True
    assert sandbox.json()["proposed_step_up_bps"] == 75.0

    opt = client.post("/api/issuers/JBS/optimize")
    assert opt.status_code == 200
    opt_data = opt.json()
    assert opt_data["recommended"]["credibility_score"] > opt_data["current"]["credibility_score"]

    pdf_resp = client.post(
        "/api/extraction/audit-pdf",
        files={"file": ("sample_slb.pdf", _sample_pdf_bytes(), "application/pdf")},
    )
    assert pdf_resp.status_code == 200
    pdf_data = pdf_resp.json()
    assert pdf_data["verification_status"] == "PASSED"
    assert pdf_data["spts"][0]["step_up_bps"] == 25.0
