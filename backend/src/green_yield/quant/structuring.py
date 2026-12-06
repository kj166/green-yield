"""Sell-side DCM SLB structuring sandbox and inverse credibility optimizer."""

import math
from datetime import date, timedelta

from dateutil.relativedelta import relativedelta
from pydantic import BaseModel, Field

from green_yield.quant.curves import ZeroCurve
from green_yield.quant.day_count import year_fraction
from green_yield.quant.forensics import ForensicsReport, evaluate_slb_forensics
from green_yield.quant.greenium import GreeniumResult
from green_yield.quant.slb_option import price_slb_option
from green_yield.quant.spt_simulator import PercentileBand
from green_yield.schemas.bonds import SLBBond
from green_yield.schemas.common import DayCountConvention, PayoutType
from green_yield.schemas.market import EmissionsObservation, IssuerProfile


class DCMSandboxParams(BaseModel):
    """Interactive Sell-Side DCM term-sheet and scenario override parameters."""

    step_up_bps: float | None = Field(default=None, gt=0.0, le=500.0)
    observation_year: int | None = Field(default=None, ge=2020, le=2060)
    target_value: float | None = None
    remove_call_before_step_up: bool = False
    drift_shift: float = Field(default=0.0, ge=-0.20, le=0.20)
    vol_multiplier: float = Field(default=1.0, ge=0.25, le=4.0)


class DCMStructureEvaluation(BaseModel):
    """Full pricing and credibility output for a candidate SLB term structure."""

    proposed_step_up_bps: float
    proposed_observation_date: date
    proposed_step_up_effective_date: date
    proposed_target_value: float
    call_protected: bool
    p_miss: float
    option_value_bps: float
    fair_issue_z_spread_bps: float
    conditional_penalty_pv_per_100: float
    conditional_penalty_pv_millions: float | None
    cfo_incentive_ratio: float | None
    original_tail_ratio: float
    credibility_score: float
    passes_icma_credibility: bool
    forensics: ForensicsReport
    fan_chart: list[PercentileBand]


class DCMOptimizationResult(BaseModel):
    """Side-by-side comparison of current SLB terms vs. recommended credible structure."""

    issuer_id: str
    slb_isin: str
    current: DCMStructureEvaluation
    recommended: DCMStructureEvaluation
    recommendations: list[str]


def _clamp_spt_dates(
    slb: SLBBond,
    obs_date: date,
    eff_date: date,
) -> tuple[date, date]:
    min_obs = slb.issue_date + timedelta(days=1)
    max_obs = slb.maturity_date - timedelta(days=1)
    clamped_obs = min(max(obs_date, min_obs), max_obs)
    clamped_eff = min(max(eff_date, clamped_obs), slb.maturity_date)
    return clamped_obs, clamped_eff


def simulate_dcm_structure(
    slb: SLBBond,
    issuer: IssuerProfile,
    greenium: GreeniumResult,
    emissions_history: list[EmissionsObservation],
    zero_curve: ZeroCurve,
    valuation_date: date,
    params: DCMSandboxParams,
    n_paths: int = 5_000,
    seed: int = 42,
) -> DCMStructureEvaluation:
    """Re-price and audit an SLB under proposed DCM structuring overrides."""
    primary = slb.spts[0]

    new_step_up = params.step_up_bps if params.step_up_bps is not None else primary.step_up_bps
    new_target = params.target_value if params.target_value is not None else primary.target_value

    if params.observation_year is not None:
        raw_obs = date(
            params.observation_year,
            primary.target_observation_date.month,
            min(28, primary.target_observation_date.day),
        )
        raw_eff = (
            raw_obs
            if primary.payout_type == PayoutType.REDEMPTION_PREMIUM
            else raw_obs + relativedelta(months=6)
        )
        new_obs, new_eff = _clamp_spt_dates(slb, raw_obs, raw_eff)
    else:
        new_obs = primary.target_observation_date
        new_eff = primary.step_up_effective_date

    updated_spt = primary.model_copy(
        update={
            "step_up_bps": new_step_up,
            "target_value": new_target,
            "target_observation_date": new_obs,
            "step_up_effective_date": new_eff,
        }
    )
    bond_updates: dict = {"spts": [updated_spt, *slb.spts[1:]]}
    if params.remove_call_before_step_up and slb.has_call_before_step_up_risk:
        bond_updates.update(
            {"callable": False, "first_call_date": None, "call_price": None}
        )

    modified_slb = SLBBond.model_validate({**slb.model_dump(), **bond_updates})
    valuation = price_slb_option(
        slb=modified_slb,
        greenium=greenium,
        emissions_history=emissions_history,
        zero_curve=zero_curve,
        valuation_date=valuation_date,
        n_paths=n_paths,
        seed=seed,
        drift_shift=params.drift_shift,
        vol_multiplier=params.vol_multiplier,
    )
    forensics = evaluate_slb_forensics(modified_slb, issuer, valuation)

    breakdown = valuation.spt_breakdowns[0]
    call_protected = not modified_slb.has_call_before_step_up_risk
    passes_icma = (
        forensics.credibility_score >= 70.0
        and call_protected
        and (
            updated_spt.payout_type == PayoutType.REDEMPTION_PREMIUM
            or forensics.original_tail_ratio >= 0.30
        )
    )

    return DCMStructureEvaluation(
        proposed_step_up_bps=new_step_up,
        proposed_observation_date=new_obs,
        proposed_step_up_effective_date=new_eff,
        proposed_target_value=new_target,
        call_protected=call_protected,
        p_miss=breakdown.p_miss,
        option_value_bps=valuation.option_value_bps,
        fair_issue_z_spread_bps=valuation.fair_slb_z_spread_bps,
        conditional_penalty_pv_per_100=breakdown.conditional_penalty_pv_per_100,
        conditional_penalty_pv_millions=forensics.total_conditional_penalty_pv_millions,
        cfo_incentive_ratio=forensics.cfo_incentive_ratio,
        original_tail_ratio=forensics.original_tail_ratio,
        credibility_score=forensics.credibility_score,
        passes_icma_credibility=passes_icma,
        forensics=forensics,
        fan_chart=valuation.simulations[0].fan_chart,
    )


def solve_optimal_dcm_structure(
    slb: SLBBond,
    issuer: IssuerProfile,
    greenium: GreeniumResult,
    emissions_history: list[EmissionsObservation],
    zero_curve: ZeroCurve,
    valuation_date: date,
    target_min_tail_ratio: float = 0.35,
    target_min_incentive_ratio: float = 0.02,
    target_min_penalty_pv_per_100: float = 1.50,
    max_step_up_bps: float = 250.0,
) -> DCMOptimizationResult:
    """Solve for the minimum structural changes needed to pass institutional SLB standards."""
    current = simulate_dcm_structure(
        slb, issuer, greenium, emissions_history, zero_curve, valuation_date, DCMSandboxParams()
    )

    primary = slb.spts[0]
    recommendations: list[str] = []

    remove_call = False
    if slb.has_call_before_step_up_risk:
        remove_call = True
        recommendations.append(
            f"Eliminate pre-step-up call escape hatch (move/remove call at {slb.first_call_date})."
        )

    obs_year: int | None = None
    if (
        primary.payout_type == PayoutType.COUPON_STEP_UP
        and current.original_tail_ratio < target_min_tail_ratio
    ):
        total_tenor = year_fraction(
            slb.issue_date, slb.maturity_date, DayCountConvention.ACT_ACT_ISDA
        )
        desired_tail_years = target_min_tail_ratio * total_tenor
        min_year = max(valuation_date.year, slb.issue_date.year + 1)
        max_year = max(min_year, slb.maturity_date.year - 1)
        candidate_year = max(
            min_year,
            min(max_year, int(slb.maturity_date.year - math.ceil(desired_tail_years) - 1)),
        )
        # Step earlier if needed until tail ratio clears threshold (bounded by min_year)
        while candidate_year >= min_year:
            probe = simulate_dcm_structure(
                slb,
                issuer,
                greenium,
                emissions_history,
                zero_curve,
                valuation_date,
                DCMSandboxParams(
                    observation_year=candidate_year,
                    remove_call_before_step_up=remove_call,
                ),
            )
            if probe.original_tail_ratio >= target_min_tail_ratio or candidate_year == min_year:
                obs_year = candidate_year
                break
            candidate_year -= 1
        if obs_year is not None and obs_year < primary.target_observation_date.year:
            recommendations.append(
                f"Shift Target Observation Year earlier from {primary.target_observation_date.year} "
                f"to {obs_year} to lengthen coupon penalty tail."
            )

    # Evaluate baseline PV with structural tail & call fixes before sizing step-up bps
    base_eval = simulate_dcm_structure(
        slb,
        issuer,
        greenium,
        emissions_history,
        zero_curve,
        valuation_date,
        DCMSandboxParams(observation_year=obs_year, remove_call_before_step_up=remove_call),
    )

    scale_100 = target_min_penalty_pv_per_100 / max(base_eval.conditional_penalty_pv_per_100, 1e-6)
    scale_capex = 1.0
    if base_eval.cfo_incentive_ratio is not None and issuer.estimated_abatement_capex_millions:
        scale_capex = target_min_incentive_ratio / max(base_eval.cfo_incentive_ratio, 1e-6)

    required_scale = max(1.0, scale_100, scale_capex)
    raw_bps = primary.step_up_bps * required_scale
    recommended_bps = min(
        max_step_up_bps,
        max(primary.step_up_bps, math.ceil(raw_bps / 5.0) * 5.0),
    )

    if recommended_bps > primary.step_up_bps:
        recommendations.append(
            f"Increase coupon step-up from +{primary.step_up_bps:.0f} bps to "
            f"+{recommended_bps:.0f} bps so PV(Penalty) exceeds 2.0% of abatement CapEx."
        )

    if issuer.scope3_material_excluded:
        recommendations.append(
            "Add Scope 3 value-chain KPI tranche (currently excluded) to satisfy ICMA materiality."
        )

    if not recommendations:
        recommendations.append(
            "Existing SLB terms already satisfy institutional call, tail, and incentive thresholds."
        )

    recommended = simulate_dcm_structure(
        slb,
        issuer,
        greenium,
        emissions_history,
        zero_curve,
        valuation_date,
        DCMSandboxParams(
            step_up_bps=recommended_bps,
            observation_year=obs_year,
            remove_call_before_step_up=remove_call,
        ),
    )

    return DCMOptimizationResult(
        issuer_id=issuer.issuer_id,
        slb_isin=slb.isin,
        current=current,
        recommended=recommended,
        recommendations=recommendations,
    )
