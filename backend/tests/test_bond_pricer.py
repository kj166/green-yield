"""Bond pricer tests cross-checked against QuantLib."""

from datetime import date

import pytest
import QuantLib as ql

from green_yield.quant.bond_pricer import (
    accrued_interest,
    price_from_ytm,
    ytm_from_clean_price,
)
from green_yield.schemas import (
    CouponFrequency,
    Currency,
    DayCountConvention,
    VanillaBond,
)


def to_ql_date(d: date) -> ql.Date:
    """Convert Python date to QuantLib Date (day, month, year)."""
    return ql.Date(d.day, d.month, d.year)


def to_ql_bond(bond: VanillaBond, settlement_date: date) -> tuple[ql.FixedRateBond, ql.DayCounter, int]:
    """Construct an equivalent QuantLib FixedRateBond with unadjusted calendar."""
    ql.Settings.instance().evaluationDate = to_ql_date(settlement_date)

    freq_map = {
        CouponFrequency.ANNUAL: ql.Annual,
        CouponFrequency.SEMI_ANNUAL: ql.Semiannual,
        CouponFrequency.QUARTERLY: ql.Quarterly,
    }
    dc_map = {
        DayCountConvention.THIRTY_360_BOND: ql.Thirty360(ql.Thirty360.BondBasis),
        DayCountConvention.ACT_ACT_ICMA: ql.ActualActual(ql.ActualActual.ISMA),
        DayCountConvention.ACT_ACT_ISDA: ql.ActualActual(ql.ActualActual.ISDA),
        DayCountConvention.ACT_360: ql.Actual360(),
        DayCountConvention.ACT_365: ql.Actual365Fixed(),
    }

    ql_freq = freq_map[bond.frequency]
    ql_dc = dc_map[bond.day_count]

    schedule = ql.Schedule(
        to_ql_date(bond.issue_date),
        to_ql_date(bond.maturity_date),
        ql.Period(ql_freq),
        ql.NullCalendar(),
        ql.Unadjusted,
        ql.Unadjusted,
        ql.DateGeneration.Backward,
        False,
    )
    ql_bond = ql.FixedRateBond(
        0,
        bond.face_value,
        schedule,
        [bond.coupon_rate],
        ql_dc,
        ql.Unadjusted,
    )
    return ql_bond, ql_dc, ql_freq


@pytest.mark.parametrize(
    ("bond", "settlement_date", "ytm"),
    [
        (
            VanillaBond(
                isin="US29278GAL23",
                issuer_id="USD_CORP",
                issuer_name="USD Semi-Annual 30/360 Corp",
                sector="Utilities",
                currency=Currency.USD,
                issue_date=date(2022, 1, 15),
                maturity_date=date(2029, 1, 15),
                coupon_rate=0.0475,
                frequency=CouponFrequency.SEMI_ANNUAL,
                day_count=DayCountConvention.THIRTY_360_BOND,
            ),
            date(2026, 4, 20),  # Mid-period settlement
            0.0535,
        ),
        (
            VanillaBond(
                isin="XS2066706818",
                issuer_id="EUR_CORP",
                issuer_name="EUR Annual ACT/ACT ICMA Corp",
                sector="Utilities",
                currency=Currency.EUR,
                issue_date=date(2020, 6, 17),
                maturity_date=date(2028, 6, 17),
                coupon_rate=0.005,
                frequency=CouponFrequency.ANNUAL,
                day_count=DayCountConvention.ACT_ACT_ICMA,
            ),
            date(2026, 9, 10),  # Mid-period settlement
            0.0315,
        ),
        (
            VanillaBond(
                isin="XS2066706818",
                issuer_id="EUR_LOW_YLD",
                issuer_name="EUR Negative Yield Edge Case",
                sector="Utilities",
                currency=Currency.EUR,
                issue_date=date(2020, 6, 17),
                maturity_date=date(2028, 6, 17),
                coupon_rate=0.005,
                frequency=CouponFrequency.ANNUAL,
                day_count=DayCountConvention.ACT_ACT_ICMA,
            ),
            date(2021, 8, 5),
            -0.0015,
        ),
        (
            VanillaBond(
                isin="US1234567890",
                issuer_id="ON_COUPON",
                issuer_name="Settlement On Coupon Date",
                sector="Industrials",
                currency=Currency.USD,
                issue_date=date(2023, 3, 15),
                maturity_date=date(2030, 3, 15),
                coupon_rate=0.0525,
                frequency=CouponFrequency.SEMI_ANNUAL,
                day_count=DayCountConvention.THIRTY_360_BOND,
            ),
            date(2026, 9, 15),  # Exact coupon date -> accrued interest = 0
            0.049,
        ),
    ],
)
def test_bond_pricer_matches_quantlib(
    bond: VanillaBond,
    settlement_date: date,
    ytm: float,
) -> None:
    ql_bond, ql_dc, ql_freq = to_ql_bond(bond, settlement_date)
    ql_settle = to_ql_date(settlement_date)

    res = price_from_ytm(bond, settlement_date, ytm)

    ql_clean = ql_bond.cleanPrice(ytm, ql_dc, ql.Compounded, ql_freq, ql_settle)
    ql_dirty = ql_bond.dirtyPrice(ytm, ql_dc, ql.Compounded, ql_freq, ql_settle)
    ql_ai = ql.BondFunctions.accruedAmount(ql_bond, ql_settle)
    ql_mac = ql.BondFunctions.duration(
        ql_bond, ytm, ql_dc, ql.Compounded, ql_freq, ql.Duration.Macaulay, ql_settle
    )
    ql_mod = ql.BondFunctions.duration(
        ql_bond, ytm, ql_dc, ql.Compounded, ql_freq, ql.Duration.Modified, ql_settle
    )
    ql_dv01 = (
        ql_bond.dirtyPrice(ytm - 1e-4, ql_dc, ql.Compounded, ql_freq, ql_settle)
        - ql_bond.dirtyPrice(ytm + 1e-4, ql_dc, ql.Compounded, ql_freq, ql_settle)
    ) / 2.0
    ql_conv = ql.BondFunctions.convexity(
        ql_bond, ytm, ql_dc, ql.Compounded, ql_freq, ql_settle
    )
    ql_ytm = ql_bond.bondYield(
        ql.BondPrice(res.clean_price, ql.BondPrice.Clean),
        ql_dc,
        ql.Compounded,
        ql_freq,
        ql_settle,
    )

    assert res.accrued_interest == pytest.approx(ql_ai, abs=1e-6)
    assert res.clean_price == pytest.approx(ql_clean, abs=1e-6)
    assert res.dirty_price == pytest.approx(ql_dirty, abs=1e-6)
    assert res.macaulay_duration == pytest.approx(ql_mac, abs=1e-6)
    assert res.modified_duration == pytest.approx(ql_mod, abs=1e-6)
    assert res.dv01 == pytest.approx(ql_dv01, abs=1e-5)
    assert res.convexity == pytest.approx(ql_conv, abs=1e-3)

    solved_ytm = ytm_from_clean_price(bond, settlement_date, res.clean_price)
    assert solved_ytm == pytest.approx(ql_ytm, abs=1e-8)
    assert solved_ytm == pytest.approx(ytm, abs=1e-10)


def test_step_up_coupon_hook_increases_price_by_pv_of_step_up() -> None:
    bond = VanillaBond(
        isin="US29278GAL23",
        issuer_id="SLB_STEP",
        issuer_name="SLB Step-Up Test",
        sector="Utilities",
        currency=Currency.USD,
        issue_date=date(2022, 1, 15),
        maturity_date=date(2030, 1, 15),
        coupon_rate=0.045,
        frequency=CouponFrequency.SEMI_ANNUAL,
        day_count=DayCountConvention.THIRTY_360_BOND,
    )
    settlement = date(2026, 1, 15)
    ytm = 0.05
    step_date = date(2028, 1, 15)

    base = price_from_ytm(bond, settlement, ytm)
    stepped = price_from_ytm(
        bond,
        settlement,
        ytm,
        extra_step_up_bps=25.0,
        step_up_effective_date=step_date,
    )

    # Last 4 semi-annual periods (2028-07-15 through 2030-01-15) receive +0.125 per 100 face
    extra_per_period = 100.0 * (0.0025 / 2.0)
    expected_pv_delta = sum(
        extra_per_period * ((1.0 + ytm / 2.0) ** -k) for k in (5, 6, 7, 8)
    )

    assert accrued_interest(bond, settlement) == 0.0
    assert stepped.dirty_price > base.dirty_price
    assert (stepped.clean_price - base.clean_price) == pytest.approx(expected_pv_delta, abs=1e-8)
