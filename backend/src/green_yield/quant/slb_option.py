"""SLB embedded binary step-up option pricing and Option-Adjusted Greenium."""

import math
from datetime import date
from typing import Literal

from pydantic import BaseModel

from green_yield.quant.bond_pricer import accrued_interest, generate_cash_flows
from green_yield.quant.curves import ZeroCurve, z_spread
from green_yield.quant.day_count import year_fraction
from green_yield.quant.greenium import GreeniumResult
from green_yield.quant.spt_simulator import (
    SPTResolutionStatus,
    SPTSimulationResult,
    simulate_spt_trajectory,
)
from green_yield.schemas.bonds import SLBBond
from green_yield.schemas.common import Currency, DayCountConvention, PayoutType
from green_yield.schemas.market import EmissionsObservation


class SPTOptionBreakdown(BaseModel):
    """Per-SPT embedded option valuation and penalty-tail metrics."""

    kpi_name: str
    payout_type: PayoutType
    step_up_bps: float
    p_miss: float
    resolution_status: SPTResolutionStatus
    conditional_penalty_pv_per_100: float
    expected_option_pv_per_100: float
    conditional_penalty_pv_millions: float | None
    remaining_step_up_periods: int
    penalty_tail_years: float


class SLBValuationResult(BaseModel):
    """Complete option-adjusted SLB credit valuation and relative-value signal."""

    slb_isin: str
    issuer_id: str
    issuer_name: str
    currency: Currency
    valuation_date: date
    market_slb_z_spread_bps: float
    vanilla_interp_z_spread_bps: float
    raw_greenium_z_spread_bps: float
    total_option_pv_per_100: float
    option_value_bps: float
    fair_slb_z_spread_bps: float
    option_adjusted_mispricing_bps: float
    relative_value_signal: Literal["CHEAP_BUY_SLB", "FAIR_VALUE", "RICH_AVOID_SLB"]
    spt_breakdowns: list[SPTOptionBreakdown]
    simulations: list[SPTSimulationResult]


def price_slb_option(
    slb: SLBBond,
    greenium: GreeniumResult,
    emissions_history: list[EmissionsObservation],
    zero_curve: ZeroCurve,
    valuation_date: date,
    n_paths: int = 10_000,
    seed: int = 42,
    drift_shift: float = 0.0,
    vol_multiplier: float = 1.0,
) -> SLBValuationResult:
    """Price an SLB's embedded digital step-up option(s) over the issuer's vanilla curve.

    Discounting uses ``zero_curve.zero_rate(t) + interp_vanilla_z_spread`` because
    step-up payouts are credit-contingent on the issuer surviving to each payment date.
    """
    if slb.currency != zero_curve.currency:
        raise ValueError(
            f"Currency mismatch: SLB {slb.isin} is {slb.currency.value}, "
            f"zero_curve is {zero_curve.currency.value}."
        )

    z_van = greenium.interp_vanilla_z_spread
    base_cfs = generate_cash_flows(slb, valuation_date)
    cf_times = [
        year_fraction(valuation_date, cf.payment_date, DayCountConvention.ACT_ACT_ISDA)
        for cf in base_cfs
    ]
    cf_dfs = [
        math.exp(-(zero_curve.zero_rate(t) + z_van) * t) for t in cf_times
    ]
    fair_vanilla_dirty = sum(
        cf.total_amount * df for cf, df in zip(base_cfs, cf_dfs, strict=True)
    )

    breakdowns: list[SPTOptionBreakdown] = []
    simulations: list[SPTSimulationResult] = []
    df_mat = cf_dfs[-1]

    for idx, spt in enumerate(slb.spts):
        sim = simulate_spt_trajectory(
            spt=spt,
            history=emissions_history,
            valuation_date=valuation_date,
            n_paths=n_paths,
            seed=seed + idx,
            drift_shift=drift_shift,
            vol_multiplier=vol_multiplier,
        )
        simulations.append(sim)

        if spt.payout_type == PayoutType.REDEMPTION_PREMIUM:
            lump_sum = slb.face_value * (spt.step_up_bps / 10_000.0)
            conditional_pv = lump_sum * df_mat
            remaining_periods = 1
            tail_years = 0.0
        else:
            stepped_cfs = generate_cash_flows(
                slb,
                valuation_date,
                extra_step_up_bps=spt.step_up_bps,
                step_up_effective_date=spt.step_up_effective_date,
            )
            conditional_pv = 0.0
            remaining_periods = 0
            for b_cf, s_cf, df in zip(base_cfs, stepped_cfs, cf_dfs, strict=True):
                delta = s_cf.total_amount - b_cf.total_amount
                if delta > 0.0:
                    conditional_pv += delta * df
                    remaining_periods += 1

            # Handle final-period maturity-date step-ups (e.g., Holcim final-period coupon)
            if remaining_periods == 0 and spt.step_up_effective_date >= slb.maturity_date:
                final_period_delta = (
                    slb.face_value * (spt.step_up_bps / 10_000.0) / slb.frequency.value
                )
                conditional_pv = final_period_delta * df_mat
                remaining_periods = 1
                tail_start = max(valuation_date, spt.target_observation_date)
                tail_years = max(
                    0.0,
                    year_fraction(
                        tail_start, slb.maturity_date, DayCountConvention.ACT_ACT_ISDA
                    ),
                )
            else:
                tail_start = max(valuation_date, spt.step_up_effective_date)
                tail_years = max(
                    0.0,
                    year_fraction(
                        tail_start, slb.maturity_date, DayCountConvention.ACT_ACT_ISDA
                    ),
                )

        expected_pv = sim.p_miss * conditional_pv
        cond_pv_millions = (
            (conditional_pv / slb.face_value) * slb.amount_issued_millions
            if slb.amount_issued_millions is not None
            else None
        )

        breakdowns.append(
            SPTOptionBreakdown(
                kpi_name=spt.kpi_name,
                payout_type=spt.payout_type,
                step_up_bps=spt.step_up_bps,
                p_miss=sim.p_miss,
                resolution_status=sim.resolution_status,
                conditional_penalty_pv_per_100=conditional_pv,
                expected_option_pv_per_100=expected_pv,
                conditional_penalty_pv_millions=cond_pv_millions,
                remaining_step_up_periods=remaining_periods,
                penalty_tail_years=tail_years,
            )
        )

    total_option_pv = sum(b.expected_option_pv_per_100 for b in breakdowns)
    if total_option_pv <= 0.0:
        fair_slb_z = z_van
    else:
        fair_slb_clean = (fair_vanilla_dirty + total_option_pv) - accrued_interest(
            slb, valuation_date
        )
        fair_slb_z = z_spread(slb, valuation_date, fair_slb_clean, zero_curve)

    option_value_bps = max(0.0, (z_van - fair_slb_z) * 10_000.0)
    oa_mispricing_bps = (greenium.slb_z_spread - fair_slb_z) * 10_000.0

    if oa_mispricing_bps > 3.0:
        signal: Literal["CHEAP_BUY_SLB", "FAIR_VALUE", "RICH_AVOID_SLB"] = "CHEAP_BUY_SLB"
    elif oa_mispricing_bps < -3.0:
        signal = "RICH_AVOID_SLB"
    else:
        signal = "FAIR_VALUE"

    return SLBValuationResult(
        slb_isin=slb.isin,
        issuer_id=slb.issuer_id,
        issuer_name=slb.issuer_name,
        currency=slb.currency,
        valuation_date=valuation_date,
        market_slb_z_spread_bps=greenium.slb_z_spread * 10_000.0,
        vanilla_interp_z_spread_bps=z_van * 10_000.0,
        raw_greenium_z_spread_bps=greenium.raw_greenium_z_spread_bps,
        total_option_pv_per_100=total_option_pv,
        option_value_bps=option_value_bps,
        fair_slb_z_spread_bps=fair_slb_z * 10_000.0,
        option_adjusted_mispricing_bps=oa_mispricing_bps,
        relative_value_signal=signal,
        spt_breakdowns=breakdowns,
        simulations=simulations,
    )
