"""Unit tests for Pydantic v2 financial data contracts."""

from datetime import date

import pytest
from pydantic import ValidationError

from green_yield.schemas import (
    Citation,
    CouponFrequency,
    Currency,
    DayCountConvention,
    PayoutType,
    SLBBond,
    SPTClause,
    VanillaBond,
    YieldCurvePoint,
    YieldCurveSnapshot,
)


def _sample_citation() -> Citation:
    return Citation(
        document_title="Example Utility SLB Final Terms (Test Fixture)",
        document_url="https://example.com/slb-terms.pdf",
        page_number=14,
        verbatim_quote=(
            "If the Issuer fails to achieve the Scope 1 GHG intensity target by "
            "31 December 2023, the Rate of Interest shall increase by 0.25% per annum."
        ),
    )


def _sample_spt(
    observation_date: date = date(2023, 12, 31),
    effective_date: date = date(2024, 6, 17),
) -> SPTClause:
    return SPTClause(
        kpi_name="Scope 1 GHG Emissions Intensity",
        kpi_unit="gCO2eq/kWh",
        baseline_year=2017,
        baseline_value=411.0,
        target_value=148.0,
        direction="decrease",
        target_observation_date=observation_date,
        step_up_bps=25.0,
        step_up_effective_date=effective_date,
        payout_type=PayoutType.COUPON_STEP_UP,
        citations=[_sample_citation()],
    )


def test_valid_vanilla_bond() -> None:
    bond = VanillaBond(
        isin="XS2066706818",
        issuer_id="ENEL_TEST",
        issuer_name="Enel Finance International (Test Fixture)",
        sector="Utilities",
        currency=Currency.EUR,
        issue_date=date(2019, 10, 17),
        maturity_date=date(2027, 6, 17),
        coupon_rate=0.00375,
        frequency=CouponFrequency.ANNUAL,
        day_count=DayCountConvention.ACT_ACT_ICMA,
    )
    assert bond.face_value == 100.0
    assert bond.callable is False


def test_valid_slb_bond_and_call_before_step_up_flag() -> None:
    # Callable BEFORE step-up effective date -> loophole risk flag should trigger
    risky_slb = SLBBond(
        isin="XS2066706818",
        issuer_id="ENEL_TEST",
        issuer_name="Enel Finance International (Test Fixture)",
        sector="Utilities",
        currency=Currency.EUR,
        issue_date=date(2019, 10, 17),
        maturity_date=date(2027, 6, 17),
        coupon_rate=0.00375,
        frequency=CouponFrequency.ANNUAL,
        day_count=DayCountConvention.ACT_ACT_ICMA,
        callable=True,
        first_call_date=date(2024, 3, 17),
        call_price=100.0,
        spts=[_sample_spt()],
    )
    assert risky_slb.has_call_before_step_up_risk is True

    # Callable AFTER step-up effective date -> no pre-step-up escape hatch
    safe_slb = risky_slb.model_copy(update={"first_call_date": date(2027, 3, 17)})
    assert safe_slb.has_call_before_step_up_risk is False


def test_reject_percentage_coupon_unit_error() -> None:
    with pytest.raises(ValidationError, match="decimal form"):
        VanillaBond(
            isin="US29278GAL23",
            issuer_id="ENEL_TEST",
            issuer_name="Enel Finance International (Test Fixture)",
            sector="Utilities",
            currency=Currency.USD,
            issue_date=date(2021, 7, 12),
            maturity_date=date(2028, 7, 12),
            coupon_rate=5.0,  # Bug: passed 5.0 (%) instead of 0.05
            frequency=CouponFrequency.SEMI_ANNUAL,
            day_count=DayCountConvention.THIRTY_360_BOND,
        )


def test_reject_malformed_isin_and_bad_dates() -> None:
    with pytest.raises(ValidationError):
        VanillaBond(
            isin="INVALID",
            issuer_id="ISS1",
            issuer_name="Test Corp",
            sector="Industrials",
            currency=Currency.USD,
            issue_date=date(2022, 1, 15),
            maturity_date=date(2029, 1, 15),
            coupon_rate=0.045,
            frequency=CouponFrequency.SEMI_ANNUAL,
            day_count=DayCountConvention.THIRTY_360_BOND,
        )

    with pytest.raises(ValidationError, match="maturity_date must be strictly after"):
        VanillaBond(
            isin="US1234567890",
            issuer_id="ISS1",
            issuer_name="Test Corp",
            sector="Industrials",
            currency=Currency.USD,
            issue_date=date(2025, 1, 15),
            maturity_date=date(2025, 1, 15),
            coupon_rate=0.045,
            frequency=CouponFrequency.SEMI_ANNUAL,
            day_count=DayCountConvention.THIRTY_360_BOND,
        )

    with pytest.raises(ValidationError, match="first_call_date"):
        VanillaBond(
            isin="US1234567890",
            issuer_id="ISS1",
            issuer_name="Test Corp",
            sector="Industrials",
            currency=Currency.USD,
            issue_date=date(2022, 1, 15),
            maturity_date=date(2029, 1, 15),
            coupon_rate=0.045,
            frequency=CouponFrequency.SEMI_ANNUAL,
            day_count=DayCountConvention.THIRTY_360_BOND,
            callable=True,
        )


def test_reject_spt_observation_outside_bond_life() -> None:
    with pytest.raises(ValidationError, match="target_observation_date"):
        SLBBond(
            isin="XS2066706818",
            issuer_id="ENEL_TEST",
            issuer_name="Enel Finance International (Test Fixture)",
            sector="Utilities",
            currency=Currency.EUR,
            issue_date=date(2019, 10, 17),
            maturity_date=date(2027, 6, 17),
            coupon_rate=0.00375,
            frequency=CouponFrequency.ANNUAL,
            day_count=DayCountConvention.ACT_ACT_ICMA,
            spts=[
                _sample_spt(
                    observation_date=date(2027, 12, 31),
                    effective_date=date(2028, 6, 17),
                )
            ],
        )


def test_yield_curve_snapshot_sorts_and_allows_negative_eur_rates() -> None:
    curve = YieldCurveSnapshot(
        currency=Currency.EUR,
        as_of_date=date(2021, 6, 15),
        source="ECB AAA Spot",
        curve_type="zero",
        points=[
            YieldCurvePoint(tenor_years=10.0, rate=0.0025),
            YieldCurvePoint(tenor_years=1.0, rate=-0.0062),
            YieldCurvePoint(tenor_years=5.0, rate=-0.0031),
        ],
    )
    assert [pt.tenor_years for pt in curve.points] == [1.0, 5.0, 10.0]
    assert curve.points[0].rate == -0.0062

    with pytest.raises(ValidationError, match="unique tenor_years"):
        YieldCurveSnapshot(
            currency=Currency.USD,
            as_of_date=date(2026, 12, 1),
            source="FRED",
            points=[
                YieldCurvePoint(tenor_years=2.0, rate=0.041),
                YieldCurvePoint(tenor_years=2.0, rate=0.042),
            ],
        )
