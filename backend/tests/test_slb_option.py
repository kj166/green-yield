"""Unit and out-of-sample backtest tests for SPT simulation and SLB option pricing."""

import math
from datetime import date

import pytest

from green_yield.data.universe_loader import load_universe_seed
from green_yield.quant import (
    SPTResolutionStatus,
    ZeroCurve,
    compute_issuer_greenium,
    price_from_ytm,
    price_slb_option,
    simulate_spt_trajectory,
    year_fraction,
    ytm_from_clean_price,
)
from green_yield.schemas import (
    Currency,
    DayCountConvention,
    YieldCurvePoint,
    YieldCurveSnapshot,
)


def _flat_zero_curve(currency: Currency, val_date: date, rate: float) -> ZeroCurve:
    return ZeroCurve.from_snapshot(
        YieldCurveSnapshot(
            currency=currency,
            as_of_date=val_date,
            source="FLAT_TEST",
            curve_type="zero",
            compounding="continuous",
            points=[
                YieldCurvePoint(tenor_years=0.5, rate=rate),
                YieldCurvePoint(tenor_years=30.0, rate=rate),
            ],
        )
    )


def test_spt_simulator_reproducibility_and_monotonicity() -> None:
    bundle = load_universe_seed()
    holcim = next(s for s in bundle.slb_bonds if s.issuer_id == "HOLCIM")
    hist = [e for e in bundle.emissions_history if e.issuer_id == "HOLCIM"]
    val_date = date(2026, 12, 3)

    sim_a = simulate_spt_trajectory(holcim.spts[0], hist, val_date, n_paths=4000, seed=7)
    sim_b = simulate_spt_trajectory(holcim.spts[0], hist, val_date, n_paths=4000, seed=7)
    assert sim_a.p_miss == sim_b.p_miss
    assert sim_a.fan_chart == sim_b.fan_chart

    # Slower decarbonization (+3% annual drift shift) strictly increases P(miss)
    sim_slower = simulate_spt_trajectory(
        holcim.spts[0], hist, val_date, n_paths=4000, seed=7, drift_shift=0.03
    )
    assert sim_slower.p_miss > sim_a.p_miss

    # Higher volatility widens the P90 - P10 cone at the target year
    sim_vol = simulate_spt_trajectory(
        holcim.spts[0], hist, val_date, n_paths=4000, seed=7, vol_multiplier=3.0
    )
    spread_base = sim_a.fan_chart[-1].p90 - sim_a.fan_chart[-1].p10
    spread_wide = sim_vol.fan_chart[-1].p90 - sim_vol.fan_chart[-1].p10
    assert spread_wide > spread_base


def test_bounded_percentage_kpi_respects_0_to_100_domain() -> None:
    bundle = load_universe_seed()
    nwd = next(s for s in bundle.slb_bonds if s.issuer_id == "NWD")
    hist = [e for e in bundle.emissions_history if e.issuer_id == "NWD"]
    val_date = date(2026, 12, 3)

    sim = simulate_spt_trajectory(
        nwd.spts[0], hist, val_date, n_paths=4000, seed=11, vol_multiplier=2.0
    )
    assert sim.process_type == "bounded_linear"
    for band in sim.fan_chart:
        assert 0.0 <= band.p10 <= band.p25 <= band.p50 <= band.p75 <= band.p90 <= 100.0


def test_historical_out_of_sample_backtests_enel_and_suzano() -> None:
    bundle = load_universe_seed()
    val_date = date(2026, 12, 3)

    # 1. Enel: out-of-sample as of 2022 (only 2017-2022 data before 2023 observation)
    enel = next(s for s in bundle.slb_bonds if s.issuer_id == "ENEL")
    enel_hist = [e for e in bundle.emissions_history if e.issuer_id == "ENEL"]
    enel_oos = simulate_spt_trajectory(
        enel.spts[0], enel_hist, val_date, n_paths=10_000, seed=42, as_of_year=2022
    )
    assert enel_oos.resolution_status == SPTResolutionStatus.PROJECTED
    assert enel_oos.last_observed_year == 2022
    assert enel_oos.p_miss > 0.25

    enel_resolved = simulate_spt_trajectory(
        enel.spts[0], enel_hist, val_date, n_paths=10_000, seed=42
    )
    assert enel_resolved.resolution_status == SPTResolutionStatus.RESOLVED_MISSED
    assert enel_resolved.p_miss == 1.0

    # 2. Suzano: out-of-sample as of 2024 (only 2019-2024 data before Dec 2025/Mar 2026 miss)
    suzano = next(s for s in bundle.slb_bonds if s.issuer_id == "SUZANO")
    suzano_hist = [e for e in bundle.emissions_history if e.issuer_id == "SUZANO"]
    suzano_oos = simulate_spt_trajectory(
        suzano.spts[0], suzano_hist, val_date, n_paths=10_000, seed=42, as_of_year=2024
    )
    assert suzano_oos.resolution_status == SPTResolutionStatus.PROJECTED
    assert suzano_oos.last_observed_year == 2024
    assert suzano_oos.p_miss > 0.50

    suzano_resolved = simulate_spt_trajectory(
        suzano.spts[0], suzano_hist, val_date, n_paths=10_000, seed=42
    )
    assert suzano_resolved.resolution_status == SPTResolutionStatus.RESOLVED_MISSED
    assert suzano_resolved.p_miss == 1.0


def test_option_value_bps_matches_dv01_and_special_payouts() -> None:
    bundle = load_universe_seed()
    val_date = date(2026, 12, 3)
    quotes = {q.isin: q for q in bundle.quotes}
    curves = {
        Currency.USD: _flat_zero_curve(Currency.USD, val_date, rate=0.048),
        Currency.EUR: _flat_zero_curve(Currency.EUR, val_date, rate=0.031),
    }

    # Standard coupon step-up: JBS
    jbs = next(s for s in bundle.slb_bonds if s.issuer_id == "JBS")
    jbs_hist = [e for e in bundle.emissions_history if e.issuer_id == "JBS"]
    jbs_greenium = compute_issuer_greenium(
        jbs, quotes[jbs.isin], bundle.vanilla_bonds, quotes, curves[Currency.USD], val_date
    )
    jbs_val = price_slb_option(jbs, jbs_greenium, jbs_hist, curves[Currency.USD], val_date)

    jbs_ytm = ytm_from_clean_price(jbs, val_date, quotes[jbs.isin].clean_price)
    jbs_dv01 = price_from_ytm(jbs, val_date, jbs_ytm).dv01
    approx_opt_bps = jbs_val.total_option_pv_per_100 / jbs_dv01
    assert jbs_val.option_value_bps == pytest.approx(approx_opt_bps, rel=0.06)
    assert jbs_val.option_adjusted_mispricing_bps == pytest.approx(
        jbs_val.raw_greenium_z_spread_bps + jbs_val.option_value_bps, abs=1e-5
    )

    # Redemption premium payout: Chanel
    chanel = next(s for s in bundle.slb_bonds if s.issuer_id == "CHANEL")
    chanel_hist = [e for e in bundle.emissions_history if e.issuer_id == "CHANEL"]
    chanel_greenium = compute_issuer_greenium(
        chanel,
        quotes[chanel.isin],
        bundle.vanilla_bonds,
        quotes,
        curves[Currency.EUR],
        val_date,
    )
    chanel_val = price_slb_option(
        chanel, chanel_greenium, chanel_hist, curves[Currency.EUR], val_date
    )
    t_mat = year_fraction(val_date, chanel.maturity_date, DayCountConvention.ACT_ACT_ISDA)
    expected_cond_pv = 0.75 * math.exp(
        -(0.031 + chanel_greenium.interp_vanilla_z_spread) * t_mat
    )
    assert chanel_val.spt_breakdowns[0].conditional_penalty_pv_per_100 == pytest.approx(
        expected_cond_pv, abs=1e-6
    )

    # Final-period maturity-date step-up: Holcim
    holcim = next(s for s in bundle.slb_bonds if s.issuer_id == "HOLCIM")
    holcim_hist = [e for e in bundle.emissions_history if e.issuer_id == "HOLCIM"]
    holcim_greenium = compute_issuer_greenium(
        holcim,
        quotes[holcim.isin],
        bundle.vanilla_bonds,
        quotes,
        curves[Currency.EUR],
        val_date,
    )
    holcim_val = price_slb_option(
        holcim, holcim_greenium, holcim_hist, curves[Currency.EUR], val_date
    )
    assert holcim_val.spt_breakdowns[0].conditional_penalty_pv_per_100 > 0.50
    assert holcim_val.spt_breakdowns[0].remaining_step_up_periods == 1


def test_full_10_issuer_universe_option_pricing() -> None:
    bundle = load_universe_seed()
    val_date = date(2026, 12, 3)
    quotes = {q.isin: q for q in bundle.quotes}
    curves = {
        Currency.USD: _flat_zero_curve(Currency.USD, val_date, rate=0.048),
        Currency.EUR: _flat_zero_curve(Currency.EUR, val_date, rate=0.031),
    }

    for slb in bundle.slb_bonds:
        hist = [e for e in bundle.emissions_history if e.issuer_id == slb.issuer_id]
        zc = curves[slb.currency]
        greenium = compute_issuer_greenium(
            slb, quotes[slb.isin], bundle.vanilla_bonds, quotes, zc, val_date
        )
        val = price_slb_option(slb, greenium, hist, zc, val_date, n_paths=5000)
        assert 0.0 <= val.spt_breakdowns[0].p_miss <= 1.0
        assert val.option_value_bps >= 0.0
        assert len(val.simulations[0].fan_chart) >= 5
