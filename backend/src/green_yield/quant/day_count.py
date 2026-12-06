"""Fixed-income day-count convention math implemented from first principles."""

import calendar
from datetime import date

from green_yield.schemas.common import DayCountConvention


def year_fraction(
    start_date: date,
    end_date: date,
    convention: DayCountConvention,
    ref_start: date | None = None,
    ref_end: date | None = None,
    frequency: int | None = None,
) -> float:
    """Compute the year fraction between two dates under a fixed-income convention.

    Parameters
    ----------
    start_date:
        Accrual or discounting start date (inclusive).
    end_date:
        Accrual or discounting end date (exclusive).
    convention:
        Market day-count standard (30/360, ACT/360, ACT/365, ACT/ACT ISDA, or ACT/ACT ICMA).
    ref_start, ref_end:
        Reference coupon period boundaries required for ``ACT/ACT (ICMA)``.
    frequency:
        Optional annual coupon frequency (1, 2, 4) for ``ACT/ACT (ICMA)``. If omitted,
        the period length is inferred from ``ref_start`` and ``ref_end`` in whole months.
    """
    if end_date < start_date:
        raise ValueError(f"end_date ({end_date}) cannot precede start_date ({start_date}).")
    if start_date == end_date:
        return 0.0

    if convention == DayCountConvention.THIRTY_360_BOND:
        return _thirty_360_bond_basis(start_date, end_date)
    if convention == DayCountConvention.ACT_360:
        return (end_date - start_date).days / 360.0
    if convention == DayCountConvention.ACT_365:
        return (end_date - start_date).days / 365.0
    if convention == DayCountConvention.ACT_ACT_ISDA:
        return _act_act_isda(start_date, end_date)
    if convention == DayCountConvention.ACT_ACT_ICMA:
        return _act_act_icma(
            start_date=start_date,
            end_date=end_date,
            ref_start=ref_start,
            ref_end=ref_end,
            frequency=frequency,
        )

    raise ValueError(f"Unsupported day-count convention: {convention}")


def _thirty_360_bond_basis(start_date: date, end_date: date) -> float:
    """30/360 US Bond Basis (matches QuantLib Thirty360.BondBasis).

    Standard for USD investment-grade and high-yield corporate bonds.
    """
    d1 = min(start_date.day, 30)
    d2 = 30 if (end_date.day == 31 and d1 == 30) else end_date.day
    numerator = (
        360 * (end_date.year - start_date.year)
        + 30 * (end_date.month - start_date.month)
        + (d2 - d1)
    )
    return numerator / 360.0


def _act_act_isda(start_date: date, end_date: date) -> float:
    """ACT/ACT (ISDA) splits intervals at Jan 1 boundaries using 366 for leap years."""
    total = 0.0
    for year in range(start_date.year, end_date.year + 1):
        seg_start = max(start_date, date(year, 1, 1))
        seg_end = min(end_date, date(year + 1, 1, 1))
        if seg_end > seg_start:
            days_in_year = 366.0 if calendar.isleap(year) else 365.0
            total += (seg_end - seg_start).days / days_in_year
    return total


def _act_act_icma(
    start_date: date,
    end_date: date,
    ref_start: date | None,
    ref_end: date | None,
    frequency: int | None,
) -> float:
    """ACT/ACT (ICMA), standard for EUR corporate bonds and US Treasuries."""
    if ref_start is None or ref_end is None:
        raise ValueError("ACT/ACT (ICMA) requires both ref_start and ref_end.")
    if ref_end <= ref_start:
        raise ValueError("ref_end must be strictly after ref_start.")
    if start_date < ref_start or end_date > ref_end:
        raise ValueError(
            "Single-period ACT/ACT (ICMA) requires start_date >= ref_start and end_date <= ref_end."
        )

    if frequency is not None:
        if frequency <= 0:
            raise ValueError("frequency must be positive.")
        period_years = 1.0 / frequency
    else:
        months = round(12.0 * (ref_end - ref_start).days / 365.0)
        if months <= 0:
            raise ValueError("Reference period is too short to infer a valid coupon frequency.")
        period_years = months / 12.0

    return period_years * ((end_date - start_date).days / (ref_end - ref_start).days)
