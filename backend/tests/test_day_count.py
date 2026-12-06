"""Day-count convention tests cross-checked against QuantLib."""

from datetime import date

import pytest
import QuantLib as ql

from green_yield.quant.day_count import year_fraction
from green_yield.schemas.common import DayCountConvention


def to_ql_date(d: date) -> ql.Date:
    """Convert Python date to QuantLib Date (QuantLib takes day, month, year)."""
    return ql.Date(d.day, d.month, d.year)


DATE_PAIRS = [
    (date(2025, 1, 31), date(2025, 3, 31)),  # Month-end 31st -> 31st
    (date(2025, 1, 30), date(2025, 3, 31)),  # 30th -> 31st (BondBasis nuance)
    (date(2025, 2, 28), date(2025, 3, 31)),  # Feb non-leap end -> Mar 31
    (date(2023, 7, 1), date(2024, 7, 1)),    # Spans into leap year 2024
    (date(2024, 1, 1), date(2025, 1, 1)),    # Full leap year (366 days)
    (date(2024, 2, 29), date(2027, 8, 15)),  # Leap day start across multi-year span
    (date(2026, 5, 15), date(2026, 5, 15)),  # Zero-length interval
]


@pytest.mark.parametrize(
    ("convention", "ql_dc"),
    [
        (DayCountConvention.THIRTY_360_BOND, ql.Thirty360(ql.Thirty360.BondBasis)),
        (DayCountConvention.ACT_360, ql.Actual360()),
        (DayCountConvention.ACT_365, ql.Actual365Fixed()),
        (DayCountConvention.ACT_ACT_ISDA, ql.ActualActual(ql.ActualActual.ISDA)),
    ],
)
@pytest.mark.parametrize(("start", "end"), DATE_PAIRS)
def test_day_count_matches_quantlib(
    convention: DayCountConvention,
    ql_dc: ql.DayCounter,
    start: date,
    end: date,
) -> None:
    custom_val = year_fraction(start, end, convention)
    ql_val = ql_dc.yearFraction(to_ql_date(start), to_ql_date(end))
    assert custom_val == pytest.approx(ql_val, abs=1e-10)


def test_act_act_icma_single_period_matches_quantlib() -> None:
    ql_dc = ql.ActualActual(ql.ActualActual.ISMA)
    # Semi-annual coupon period in a leap year (2024-01-15 to 2024-07-15)
    ref_start = date(2024, 1, 15)
    ref_end = date(2024, 7, 15)
    accrual_end = date(2024, 4, 20)

    custom_val = year_fraction(
        ref_start,
        accrual_end,
        DayCountConvention.ACT_ACT_ICMA,
        ref_start=ref_start,
        ref_end=ref_end,
        frequency=2,
    )
    ql_val = ql_dc.yearFraction(
        to_ql_date(ref_start),
        to_ql_date(accrual_end),
        to_ql_date(ref_start),
        to_ql_date(ref_end),
    )
    assert custom_val == pytest.approx(ql_val, abs=1e-10)


def test_day_count_validation_errors() -> None:
    with pytest.raises(ValueError, match="cannot precede"):
        year_fraction(
            date(2025, 5, 1),
            date(2025, 4, 1),
            DayCountConvention.ACT_365,
        )

    with pytest.raises(ValueError, match="requires both ref_start and ref_end"):
        year_fraction(
            date(2025, 1, 15),
            date(2025, 4, 15),
            DayCountConvention.ACT_ACT_ICMA,
        )
