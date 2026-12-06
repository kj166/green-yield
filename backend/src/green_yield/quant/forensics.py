"""4-Factor SLB Greenwashing Forensics & Economic Credibility Engine."""

from enum import Enum

from pydantic import BaseModel, Field

from green_yield.quant.day_count import year_fraction
from green_yield.quant.slb_option import SLBValuationResult
from green_yield.schemas.bonds import SLBBond
from green_yield.schemas.common import DayCountConvention, PayoutType
from green_yield.schemas.market import IssuerProfile


class ForensicStatus(str, Enum):
    """Traffic-light verdict for an individual structural credibility pillar."""

    PASS = "pass"
    WARN = "warn"
    FAIL = "fail"


class QuadrantCategory(str, Enum):
    """2x2 Market Quadrant combining Economic Credibility (X) and Mispricing (Y)."""

    CREDIBLE_ALPHA = "credible_alpha"
    CHEAP_WITH_LOOPHOLES = "cheap_with_loopholes"
    CREDIBLE_RICH = "credible_rich"
    OVERPRICED_GREENWASH = "overpriced_greenwash"


class ForensicCheck(BaseModel):
    """Single structural greenwashing diagnostic pillar (0 to 25 points)."""

    code: str
    title: str
    status: ForensicStatus
    score: float = Field(..., ge=0.0, le=25.0)
    max_score: float = 25.0
    metric_value: str
    explanation: str


class ForensicsReport(BaseModel):
    """Complete 4-pillar greenwashing audit and quadrant placement for one SLB."""

    slb_isin: str
    issuer_id: str
    credibility_score: float = Field(..., ge=0.0, le=100.0)
    quadrant: QuadrantCategory
    cfo_incentive_ratio: float | None = None
    total_conditional_penalty_pv_millions: float | None = None
    estimated_abatement_capex_millions: float | None = None
    original_tail_ratio: float
    has_call_before_step_up_risk: bool
    scope3_material_excluded: bool
    bau_achievable: bool
    checks: list[ForensicCheck]
    red_flags: list[str]


def evaluate_slb_forensics(
    slb: SLBBond,
    issuer: IssuerProfile,
    valuation: SLBValuationResult,
) -> ForensicsReport:
    """Audit an SLB across four contractual and economic greenwashing vectors."""
    primary_spt = slb.spts[0]
    primary_sim = valuation.simulations[0]

    # 1. CFO Arbitrage: PV(Conditional Penalty) vs Estimated Abatement CapEx
    cond_pv_100 = sum(b.conditional_penalty_pv_per_100 for b in valuation.spt_breakdowns)
    cond_pv_m_parts = [
        b.conditional_penalty_pv_millions
        for b in valuation.spt_breakdowns
        if b.conditional_penalty_pv_millions is not None
    ]
    total_cond_pv_m = sum(cond_pv_m_parts) if cond_pv_m_parts else None
    capex_m = issuer.estimated_abatement_capex_millions
    incentive_ratio = (
        (total_cond_pv_m / capex_m)
        if (total_cond_pv_m is not None and capex_m is not None and capex_m > 0.0)
        else None
    )

    if cond_pv_100 < 0.50 or (incentive_ratio is not None and incentive_ratio < 0.005):
        cfo_status = ForensicStatus.FAIL
        cfo_score = 5.0
        cfo_msg = (
            "Penalty bite is negligible relative to transition CapEx; a rational CFO "
            "absorbs the penalty rather than accelerating decarbonization."
        )
    elif incentive_ratio is not None and incentive_ratio < 0.02:
        cfo_status = ForensicStatus.WARN
        cfo_score = 15.0
        cfo_msg = (
            "Moderate penalty bite (0.5%-2.0% of estimated CapEx); provides partial "
            "incentive but falls below institutional 2.0% threshold."
        )
    else:
        cfo_status = ForensicStatus.PASS
        cfo_score = 25.0
        cfo_msg = (
            "Material financial bite relative to issue size and transition CapEx; "
            "step-up penalty carries real economic deterrence."
        )

    cfo_metric = (
        f"{incentive_ratio * 100:.2f}% of CapEx (${total_cond_pv_m:.1f}M vs ${capex_m:.0f}M)"
        if (incentive_ratio is not None and total_cond_pv_m is not None and capex_m is not None)
        else f"{cond_pv_100:.2f} pts / 100 face"
    )
    cfo_check = ForensicCheck(
        code="CFO_ARBITRAGE",
        title="CFO Penalty vs. Abatement CapEx",
        status=cfo_status,
        score=cfo_score,
        metric_value=cfo_metric,
        explanation=cfo_msg,
    )

    # 2. Penalty Tail Structure (Original effective penalty window / total bond tenor)
    total_tenor = max(
        1e-6,
        year_fraction(slb.issue_date, slb.maturity_date, DayCountConvention.ACT_ACT_ISDA),
    )
    if primary_spt.payout_type == PayoutType.REDEMPTION_PREMIUM:
        original_tail_ratio = 0.0
        if primary_spt.step_up_bps >= 75.0:
            tail_status = ForensicStatus.WARN
            tail_score = 18.0
            tail_msg = (
                "Bullet redemption premium at maturity avoids ongoing coupon dilution "
                "but compresses all accountability to final redemption."
            )
        else:
            tail_status = ForensicStatus.FAIL
            tail_score = 8.0
            tail_msg = "Small maturity-only redemption premium provides weak ongoing accountability."
        tail_metric = f"Bullet maturity ({primary_spt.step_up_bps:.0f} bps)"
    else:
        orig_start = (
            primary_spt.step_up_effective_date
            if primary_spt.step_up_effective_date < slb.maturity_date
            else primary_spt.target_observation_date
        )
        orig_tail_years = max(
            0.0,
            year_fraction(orig_start, slb.maturity_date, DayCountConvention.ACT_ACT_ISDA),
        )
        original_tail_ratio = orig_tail_years / total_tenor
        if original_tail_ratio < 0.15:
            tail_status = ForensicStatus.FAIL
            tail_score = 5.0
            tail_msg = (
                "Late target observation date leaves <15% of bond life exposed to "
                "the coupon step-up, severely diluting annualized penalty impact."
            )
        elif original_tail_ratio < 0.30:
            tail_status = ForensicStatus.WARN
            tail_score = 15.0
            tail_msg = (
                "Penalty tail covers 15%-30% of bond tenor; earlier target testing "
                "would strengthen investor protection."
            )
        else:
            tail_status = ForensicStatus.PASS
            tail_score = 25.0
            tail_msg = (
                "Healthy penalty tail (>=30% of original tenor) ensures missed targets "
                "carry multi-year coupon consequences."
            )
        tail_metric = f"{original_tail_ratio * 100:.1f}% ({orig_tail_years:.1f}y / {total_tenor:.1f}y)"

    tail_check = ForensicCheck(
        code="PENALTY_TAIL",
        title="Penalty Tail Coverage",
        status=tail_status,
        score=tail_score,
        metric_value=tail_metric,
        explanation=tail_msg,
    )

    # 3. Call-Before-Step-Up Escape Hatch
    call_risk = slb.has_call_before_step_up_risk
    if call_risk:
        call_check = ForensicCheck(
            code="CALL_BEFORE_STEP_UP",
            title="Call-Before-Step-Up Protection",
            status=ForensicStatus.FAIL,
            score=0.0,
            metric_value=f"Callable {slb.first_call_date} <= {primary_spt.step_up_effective_date}",
            explanation=(
                "Issuer holds an optional redemption date on or before the step-up "
                "effective date, allowing cheap refinancing to escape the penalty."
            ),
        )
    else:
        call_check = ForensicCheck(
            code="CALL_BEFORE_STEP_UP",
            title="Call-Before-Step-Up Protection",
            status=ForensicStatus.PASS,
            score=25.0,
            metric_value="Protected" if not slb.callable else f"Call {slb.first_call_date} > step-up",
            explanation="No pre-step-up call escape hatch detected in bond structure.",
        )

    # 4. Materiality & Target Ambition (Scope 3 coverage, BAU achievability, SBTi)
    mat_score = 25.0
    mat_notes: list[str] = []
    if issuer.scope3_material_excluded:
        mat_score -= 15.0
        mat_notes.append("material Scope 3 excluded")
    if primary_sim.bau_achievable and primary_sim.p_miss < 0.15:
        mat_score -= 8.0
        mat_notes.append("target appears achievable under BAU trajectory")
    if not issuer.sbti_aligned:
        mat_score -= 5.0
        mat_notes.append("not SBTi-validated")
    mat_score = max(0.0, mat_score)

    if issuer.scope3_material_excluded or mat_score < 12.0:
        mat_status = ForensicStatus.FAIL
    elif mat_score < 20.0:
        mat_status = ForensicStatus.WARN
    else:
        mat_status = ForensicStatus.PASS

    mat_metric = (
        "; ".join(mat_notes) if mat_notes else "SBTi-aligned, material KPIs, non-BAU ambition"
    )
    mat_check = ForensicCheck(
        code="MATERIALITY_AMBITION",
        title="KPI Materiality & SBTi Ambition",
        status=mat_status,
        score=mat_score,
        metric_value=mat_metric,
        explanation=(
            "Evaluates whether the KPI captures the issuer's core value-chain emissions "
            "(including Scope 3 where material) and stretches beyond business-as-usual."
        ),
    )

    checks = [cfo_check, tail_check, call_check, mat_check]
    credibility_score = round(sum(c.score for c in checks), 1)
    red_flags = [f"{c.title}: {c.metric_value}" for c in checks if c.status == ForensicStatus.FAIL]

    credible = credibility_score >= 55.0
    cheap = valuation.option_adjusted_mispricing_bps >= 0.0
    if credible and cheap:
        quadrant = QuadrantCategory.CREDIBLE_ALPHA
    elif not credible and cheap:
        quadrant = QuadrantCategory.CHEAP_WITH_LOOPHOLES
    elif credible and not cheap:
        quadrant = QuadrantCategory.CREDIBLE_RICH
    else:
        quadrant = QuadrantCategory.OVERPRICED_GREENWASH

    return ForensicsReport(
        slb_isin=slb.isin,
        issuer_id=issuer.issuer_id,
        credibility_score=credibility_score,
        quadrant=quadrant,
        cfo_incentive_ratio=incentive_ratio,
        total_conditional_penalty_pv_millions=total_cond_pv_m,
        estimated_abatement_capex_millions=capex_m,
        original_tail_ratio=original_tail_ratio,
        has_call_before_step_up_risk=call_risk,
        scope3_material_excluded=issuer.scope3_material_excluded,
        bau_achievable=primary_sim.bau_achievable,
        checks=checks,
        red_flags=red_flags,
    )
