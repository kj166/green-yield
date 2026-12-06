"""Unit tests for issuer-matched vanilla curve Greenium engine and DuckDB universe."""

import math
from datetime import date
from pathlib import Path

import pytest

from green_yield.data import (
    get_connection,
    load_emissions_history,
    load_issuers,
    load_latest_quotes,
    load_slb_bonds,
    load_vanilla_bonds,
    save_universe_bundle,
)
from green_yield.data.universe_loader import load_universe_seed
from green_yield.quant import (
    BracketStatus,
    ZeroCurve,
    compute_issuer_greenium,
    compute_universe_greenium,
    year_fraction,
)
from green_yield.quant.bond_pricer import accrued_interest, generate_cash_flows
from green_yield.schemas import (
    CouponFrequency,
    Currency,
    DayCountConvention,
    MarketQuote,
    SLBBond,
    SPTClause,
    VanillaBond,
    YieldCurvePoint,
    YieldCurveSnapshot,
)


def _flat_zero_curve(currency: Currency, val_date: date, rate: float = 0.04) -> ZeroCurve:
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


def _price_from_z(
    bond: VanillaBond,
    val_date: date,
    zc: ZeroCurve,
    z_bps: float,
) -> float:
    z = z_bps / 10_000.0
    dirty = sum(
        cf.total_amount
        * math.exp(
            -(
                zc.zero_rate(
                    year_fraction(val_date, cf.payment_date, DayCountConvention.ACT_ACT_ISDA)
                )
                + z
            )
            * year_fraction(val_date, cf.payment_date, DayCountConvention.ACT_ACT_ISDA)
        )
        for cf in generate_cash_flows(bond, val_date)
    )
    return dirty - accrued_interest(bond, val_date)


def _make_vanilla(
    isin: str,
    issuer_id: str,
    currency: Currency,
    issue_date: date,
    maturity_date: date,
    coupon_rate: float = 0.05,
) -> VanillaBond:
    return VanillaBond(
        isin=isin,
        issuer_id=issuer_id,
        issuer_name="Synthetic Test Corp",
        sector="Utilities",
        currency=currency,
        issue_date=issue_date,
        maturity_date=maturity_date,
        coupon_rate=coupon_rate,
        frequency=CouponFrequency.SEMI_ANNUAL,
        day_count=DayCountConvention.THIRTY_360_BOND,
    )


def _make_slb(
    isin: str,
    issuer_id: str,
    currency: Currency,
    issue_date: date,
    maturity_date: date,
    coupon_rate: float = 0.05,
) -> SLBBond:
    return SLBBond(
        isin=isin,
        issuer_id=issuer_id,
        issuer_name="Synthetic Test Corp",
        sector="Utilities",
        currency=currency,
        issue_date=issue_date,
        maturity_date=maturity_date,
        coupon_rate=coupon_rate,
        frequency=CouponFrequency.SEMI_ANNUAL,
        day_count=DayCountConvention.THIRTY_360_BOND,
        spts=[
            SPTClause(
                kpi_name="Scope 1 Intensity",
                kpi_unit="gCO2/kWh",
                baseline_year=2020,
                baseline_value=300.0,
                target_value=150.0,
                direction="decrease",
                target_observation_date=date(2028, 12, 31),
                step_up_bps=25.0,
                step_up_effective_date=date(2029, 6, 15),
            )
        ],
    )


def test_bracketed_greenium_sign_conventions_and_isolation() -> None:
    val_date = date(2026, 12, 3)
    zc = _flat_zero_curve(Currency.USD, val_date, rate=0.04)

    v_3y = _make_vanilla("US0000000003", "TESTCORP", Currency.USD, date(2023, 12, 3), date(2029, 12, 3))
    v_7y = _make_vanilla("US0000000007", "TESTCORP", Currency.USD, date(2023, 12, 3), date(2033, 12, 3))
    # Distractors: different currency & different issuer must be ignored
    v_eur = _make_vanilla("XS0000000005", "TESTCORP", Currency.EUR, date(2023, 12, 3), date(2031, 12, 3))
    v_other = _make_vanilla("US9999999995", "OTHERCORP", Currency.USD, date(2023, 12, 3), date(2031, 12, 3))

    slb_5y = _make_slb("US0000000005", "TESTCORP", Currency.USD, date(2023, 12, 3), date(2031, 12, 3))

    quotes = {
        v_3y.isin: MarketQuote(isin=v_3y.isin, quote_date=val_date, clean_price=_price_from_z(v_3y, val_date, zc, 100.0), source="TEST"),
        v_7y.isin: MarketQuote(isin=v_7y.isin, quote_date=val_date, clean_price=_price_from_z(v_7y, val_date, zc, 140.0), source="TEST"),
        v_eur.isin: MarketQuote(isin=v_eur.isin, quote_date=val_date, clean_price=95.0, source="TEST"),
        v_other.isin: MarketQuote(isin=v_other.isin, quote_date=val_date, clean_price=80.0, source="TEST"),
    }

    # SLB at 112 bps vs interpolated 5Y vanilla at 120 bps -> -8.0 bps (tighter / greenium)
    slb_quote_tight = MarketQuote(
        isin=slb_5y.isin,
        quote_date=val_date,
        clean_price=_price_from_z(slb_5y, val_date, zc, 112.0),
        source="TEST",
    )
    res_tight = compute_issuer_greenium(
        slb_5y,
        slb_quote_tight,
        [v_3y, v_7y, v_eur, v_other],
        quotes,
        zc,
        val_date,
    )
    assert res_tight.bracket_status == BracketStatus.BRACKETED
    assert len(res_tight.vanilla_points) == 2
    assert res_tight.interp_vanilla_z_spread * 10_000.0 == pytest.approx(120.0, abs=0.05)
    assert res_tight.raw_greenium_z_spread_bps == pytest.approx(-8.0, abs=0.05)

    # SLB at 127 bps vs 120 bps vanilla -> +7.0 bps (wider / cheap SLB)
    slb_quote_wide = MarketQuote(
        isin=slb_5y.isin,
        quote_date=val_date,
        clean_price=_price_from_z(slb_5y, val_date, zc, 127.0),
        source="TEST",
    )
    res_wide = compute_issuer_greenium(
        slb_5y,
        slb_quote_wide,
        [v_3y, v_7y],
        quotes,
        zc,
        val_date,
    )
    assert res_wide.raw_greenium_z_spread_bps == pytest.approx(7.0, abs=0.05)


def test_single_pair_and_extrapolation_statuses() -> None:
    val_date = date(2026, 12, 3)
    zc = _flat_zero_curve(Currency.USD, val_date, rate=0.04)

    v_4y = _make_vanilla("US0000000004", "EXCORP", Currency.USD, date(2023, 12, 3), date(2030, 12, 3))
    v_6y = _make_vanilla("US0000000006", "EXCORP", Currency.USD, date(2023, 12, 3), date(2032, 12, 3))
    quotes = {
        v_4y.isin: MarketQuote(isin=v_4y.isin, quote_date=val_date, clean_price=_price_from_z(v_4y, val_date, zc, 100.0), source="TEST"),
        v_6y.isin: MarketQuote(isin=v_6y.isin, quote_date=val_date, clean_price=_price_from_z(v_6y, val_date, zc, 120.0), source="TEST"),
    }

    slb_3y = _make_slb("US0000000003", "EXCORP", Currency.USD, date(2023, 12, 3), date(2029, 12, 3))
    slb_8y = _make_slb("US0000000008", "EXCORP", Currency.USD, date(2023, 12, 3), date(2034, 12, 3))

    q_3y = MarketQuote(isin=slb_3y.isin, quote_date=val_date, clean_price=_price_from_z(slb_3y, val_date, zc, 90.0), source="TEST")
    q_8y = MarketQuote(isin=slb_8y.isin, quote_date=val_date, clean_price=_price_from_z(slb_8y, val_date, zc, 135.0), source="TEST")

    res_single = compute_issuer_greenium(slb_3y, q_3y, [v_4y], quotes, zc, val_date)
    assert res_single.bracket_status == BracketStatus.SINGLE_PAIR
    assert res_single.raw_greenium_z_spread_bps == pytest.approx(-10.0, abs=0.05)

    res_short = compute_issuer_greenium(slb_3y, q_3y, [v_4y, v_6y], quotes, zc, val_date)
    assert res_short.bracket_status == BracketStatus.EXTRAPOLATED_SHORT
    assert res_short.interp_vanilla_z_spread * 10_000.0 == pytest.approx(90.0, abs=0.2)

    res_long = compute_issuer_greenium(slb_8y, q_8y, [v_4y, v_6y], quotes, zc, val_date)
    assert res_long.bracket_status == BracketStatus.EXTRAPOLATED_LONG
    assert res_long.interp_vanilla_z_spread * 10_000.0 == pytest.approx(140.0, abs=0.2)


def test_seed_universe_duckdb_roundtrip_and_greenium_pipeline(tmp_path: Path) -> None:
    bundle = load_universe_seed()
    assert len(bundle.issuers) == 10
    assert len(bundle.slb_bonds) == 10
    assert len(bundle.vanilla_bonds) == 20

    db_file = tmp_path / "universe_test.duckdb"
    conn = get_connection(db_file)
    try:
        counts = save_universe_bundle(conn, bundle)
        assert counts["issuers"] == 10
        assert counts["slb_bonds"] == 10
        assert counts["vanilla_bonds"] == 20

        issuers = load_issuers(conn)
        slbs = load_slb_bonds(conn)
        vanillas = load_vanilla_bonds(conn)
        quotes = load_latest_quotes(conn)
        enel_hist = load_emissions_history(conn, "ENEL")

        assert len(issuers) == 10
        assert len(slbs) == 10
        assert len(vanillas) == 20
        assert len(quotes) == 30
        assert len(enel_hist) == 7

        teva = next(s for s in slbs if s.issuer_id == "TEVA")
        assert teva.has_call_before_step_up_risk is True
    finally:
        conn.close()

    val_date = date(2026, 12, 3)
    curves = {
        Currency.USD: _flat_zero_curve(Currency.USD, val_date, rate=0.048),
        Currency.EUR: _flat_zero_curve(Currency.EUR, val_date, rate=0.031),
    }
    results = compute_universe_greenium(
        slb_bonds=slbs,
        vanilla_bonds=vanillas,
        quotes=quotes,
        curves_by_currency=curves,
        valuation_date=val_date,
    )
    assert len(results) == 10
    assert all(r.bracket_status == BracketStatus.BRACKETED for r in results)
