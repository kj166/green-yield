"""Zero-curve bootstrapping, Z-spread, and G-spread verification tests."""

import math
from datetime import date

import pytest
import QuantLib as ql

from green_yield.quant.bond_pricer import price_from_ytm
from green_yield.quant.curves import ZeroCurve, g_spread, z_spread
from green_yield.schemas import (
    CouponFrequency,
    Currency,
    DayCountConvention,
    VanillaBond,
    YieldCurvePoint,
    YieldCurveSnapshot,
)


def to_ql_date(d: date) -> ql.Date:
    return ql.Date(d.day, d.month, d.year)


def _sample_usd_par_snapshot(as_of: date = date(2026, 12, 3)) -> YieldCurveSnapshot:
    return YieldCurveSnapshot(
        currency=Currency.USD,
        as_of_date=as_of,
        source="TEST_UST_PAR",
        curve_type="par",
        compounding="semi_annual",
        points=[
            YieldCurvePoint(tenor_years=0.25, rate=0.0420),
            YieldCurvePoint(tenor_years=0.5, rate=0.0425),
            YieldCurvePoint(tenor_years=1.0, rate=0.0430),
            YieldCurvePoint(tenor_years=2.0, rate=0.0445),
            YieldCurvePoint(tenor_years=3.0, rate=0.0460),
            YieldCurvePoint(tenor_years=5.0, rate=0.0485),
            YieldCurvePoint(tenor_years=7.0, rate=0.0500),
            YieldCurvePoint(tenor_years=10.0, rate=0.0520),
        ],
    )


@pytest.mark.parametrize("maturity_years", [1.0, 2.0, 5.0, 10.0])
def test_bootstrapped_zero_curve_reprices_par_bonds_to_100(maturity_years: float) -> None:
    snap = _sample_usd_par_snapshot()
    zc = ZeroCurve.from_snapshot(snap)
    par_coupon = zc.par_yield(maturity_years)

    n_periods = round(maturity_years * 2)
    pv = 0.0
    for k in range(1, n_periods + 1):
        t = 0.5 * k
        cf = 100.0 * (par_coupon / 2.0) + (100.0 if k == n_periods else 0.0)
        pv += cf * zc.discount_factor(t)

    assert pv == pytest.approx(100.0, abs=1e-4)


def test_z_spread_matches_quantlib_on_flat_and_sloped_curves() -> None:
    settlement = date(2026, 6, 15)
    bond = VanillaBond(
        isin="US29278GAL23",
        issuer_id="USD_ZTEST",
        issuer_name="Z-Spread Verification Corp",
        sector="Utilities",
        currency=Currency.USD,
        issue_date=date(2023, 6, 15),
        maturity_date=date(2031, 6, 15),
        coupon_rate=0.055,
        frequency=CouponFrequency.SEMI_ANNUAL,
        day_count=DayCountConvention.THIRTY_360_BOND,
    )
    clean_price = 98.45

    # 1. Flat continuous zero curve -> exact analytical match with QuantLib
    flat_rate = 0.042
    flat_snap = YieldCurveSnapshot(
        currency=Currency.USD,
        as_of_date=settlement,
        source="FLAT_ZERO",
        curve_type="zero",
        compounding="continuous",
        points=[
            YieldCurvePoint(tenor_years=0.5, rate=flat_rate),
            YieldCurvePoint(tenor_years=10.0, rate=flat_rate),
        ],
    )
    flat_zc = ZeroCurve.from_snapshot(flat_snap)
    custom_z_flat = z_spread(bond, settlement, clean_price, flat_zc)

    ql.Settings.instance().evaluationDate = to_ql_date(settlement)
    ql_dc_act = ql.ActualActual(ql.ActualActual.ISDA)
    ql_flat_curve = ql.FlatForward(
        to_ql_date(settlement), flat_rate, ql_dc_act, ql.Continuous
    )
    ql_schedule = ql.Schedule(
        to_ql_date(bond.issue_date),
        to_ql_date(bond.maturity_date),
        ql.Period(ql.Semiannual),
        ql.NullCalendar(),
        ql.Unadjusted,
        ql.Unadjusted,
        ql.DateGeneration.Backward,
        False,
    )
    ql_bond = ql.FixedRateBond(
        0,
        bond.face_value,
        ql_schedule,
        [bond.coupon_rate],
        ql.Thirty360(ql.Thirty360.BondBasis),
        ql.Unadjusted,
    )
    ql_z_flat = ql.BondFunctions.zSpread(
        ql_bond,
        ql.BondPrice(clean_price, ql.BondPrice.Clean),
        ql_flat_curve,
        ql_dc_act,
        ql.Continuous,
        ql.NoFrequency,
        to_ql_date(settlement),
    )
    assert custom_z_flat == pytest.approx(ql_z_flat, abs=1e-6)

    # 2. Sloped continuous zero curve defined on exact coupon payment dates
    node_dates = [
        settlement,
        date(2026, 12, 15),
        date(2027, 6, 15),
        date(2028, 6, 15),
        date(2029, 6, 15),
        date(2030, 6, 15),
        date(2031, 6, 15),
    ]
    node_rates = [0.036, 0.038, 0.040, 0.043, 0.046, 0.048, 0.050]
    sloped_points = [
        YieldCurvePoint(
            tenor_years=(d - settlement).days / 365.0,
            rate=r,
        )
        for d, r in zip(node_dates[1:], node_rates[1:], strict=True)
    ]
    sloped_zc = ZeroCurve.from_snapshot(
        YieldCurveSnapshot(
            currency=Currency.USD,
            as_of_date=settlement,
            source="SLOPED_ZERO",
            curve_type="zero",
            compounding="continuous",
            points=sloped_points,
        )
    )
    custom_z_sloped = z_spread(bond, settlement, clean_price, sloped_zc)

    ql_sloped_curve = ql.ZeroCurve(
        [to_ql_date(d) for d in node_dates],
        node_rates,
        ql_dc_act,
    )
    ql_z_sloped = ql.BondFunctions.zSpread(
        ql_bond,
        ql.BondPrice(clean_price, ql.BondPrice.Clean),
        ql_sloped_curve,
        ql_dc_act,
        ql.Continuous,
        ql.NoFrequency,
        to_ql_date(settlement),
    )
    # Small interpolation difference (linear vs PCHIP between annual nodes) < 0.1 bp
    assert custom_z_sloped == pytest.approx(ql_z_sloped, abs=1e-5)


def test_g_spread_vs_z_spread_and_currency_mismatch_guard() -> None:
    settlement = date(2026, 12, 3)
    steep_snap = YieldCurveSnapshot(
        currency=Currency.USD,
        as_of_date=settlement,
        source="STEEP_PAR",
        curve_type="par",
        compounding="semi_annual",
        points=[
            YieldCurvePoint(tenor_years=0.5, rate=0.020),
            YieldCurvePoint(tenor_years=2.0, rate=0.030),
            YieldCurvePoint(tenor_years=5.0, rate=0.045),
            YieldCurvePoint(tenor_years=10.0, rate=0.060),
        ],
    )
    zc = ZeroCurve.from_snapshot(steep_snap)

    usd_bond = VanillaBond(
        isin="US1234567890",
        issuer_id="STEEP_TEST",
        issuer_name="Steep Curve Corp",
        sector="Industrials",
        currency=Currency.USD,
        issue_date=date(2024, 12, 3),
        maturity_date=date(2034, 12, 3),
        coupon_rate=0.070,
        frequency=CouponFrequency.SEMI_ANNUAL,
        day_count=DayCountConvention.THIRTY_360_BOND,
    )
    priced = price_from_ytm(usd_bond, settlement, ytm=0.072)
    g_spd = g_spread(usd_bond, settlement, priced.clean_price, zc)
    z_spd = z_spread(usd_bond, settlement, priced.clean_price, zc)

    # On a steeply upward-sloping curve, Z-spread exceeds G-spread because early
    # coupons are discounted at much lower short-end zero rates.
    assert g_spd > 0.0
    assert z_spd > g_spd

    # Verify strict currency mismatch protection
    eur_bond = usd_bond.model_copy(update={"currency": Currency.EUR, "isin": "XS1234567890"})
    with pytest.raises(ValueError, match="Currency mismatch"):
        z_spread(eur_bond, settlement, 100.0, zc)
    with pytest.raises(ValueError, match="Currency mismatch"):
        g_spread(eur_bond, settlement, 100.0, zc)


def test_ecb_continuous_zero_curve_to_par_yield_conversion() -> None:
    # Verify ZeroCurve handles continuously compounded EUR spot rates
    eur_snap = YieldCurveSnapshot(
        currency=Currency.EUR,
        as_of_date=date(2026, 12, 3),
        source="ECB_AAA_SPOT",
        curve_type="zero",
        compounding="continuous",
        points=[
            YieldCurvePoint(tenor_years=0.5, rate=0.028),
            YieldCurvePoint(tenor_years=2.0, rate=0.030),
            YieldCurvePoint(tenor_years=5.0, rate=0.031),
            YieldCurvePoint(tenor_years=10.0, rate=0.033),
        ],
    )
    zc = ZeroCurve.from_snapshot(eur_snap)
    assert zc.zero_rate(5.0) == pytest.approx(0.031, abs=1e-12)
    assert zc.discount_factor(5.0) == pytest.approx(math.exp(-0.031 * 5.0), abs=1e-12)
    # Implied semi-annual par yield should be slightly above continuous zero rate
    assert zc.par_yield(5.0) > 0.031
