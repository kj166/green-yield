"""Issuer-matched vanilla curve interpolation and raw Greenium measurement."""

from dataclasses import dataclass
from datetime import date
from enum import Enum

from green_yield.quant.bond_pricer import price_from_ytm, ytm_from_clean_price
from green_yield.quant.curves import ZeroCurve, z_spread
from green_yield.quant.day_count import year_fraction
from green_yield.schemas.bonds import SLBBond, VanillaBond
from green_yield.schemas.common import Currency, DayCountConvention
from green_yield.schemas.market import MarketQuote


class BracketStatus(str, Enum):
    """Describes how the SLB maturity maps onto the issuer's vanilla bond curve."""

    BRACKETED = "bracketed"
    EXTRAPOLATED_SHORT = "extrapolated_short"
    EXTRAPOLATED_LONG = "extrapolated_long"
    SINGLE_PAIR = "single_pair"


@dataclass(frozen=True)
class VanillaCurvePoint:
    """Single matched vanilla bond observation on an issuer's credit curve."""

    isin: str
    maturity_date: date
    years_to_maturity: float
    clean_price: float
    ytm: float
    z_spread: float
    modified_duration: float


@dataclass(frozen=True)
class GreeniumResult:
    """Issuer-matched raw Greenium decomposition for one SLB."""

    slb_isin: str
    issuer_id: str
    issuer_name: str
    currency: Currency
    valuation_date: date
    slb_years_to_maturity: float
    slb_clean_price: float
    slb_ytm: float
    slb_z_spread: float
    interp_vanilla_ytm: float
    interp_vanilla_z_spread: float
    raw_greenium_ytm_bps: float
    raw_greenium_z_spread_bps: float
    bracket_status: BracketStatus
    nearest_maturity_gap_years: float
    vanilla_points: list[VanillaCurvePoint]


def _linear_interp_or_extrap(
    t_target: float,
    left: VanillaCurvePoint,
    right: VanillaCurvePoint,
) -> tuple[float, float]:
    """Linearly interpolate or extrapolate YTM and Z-spread from two curve points."""
    dt = right.years_to_maturity - left.years_to_maturity
    if abs(dt) < 1e-12:
        return (
            0.5 * (left.ytm + right.ytm),
            0.5 * (left.z_spread + right.z_spread),
        )
    weight = (t_target - left.years_to_maturity) / dt
    ytm_val = left.ytm + weight * (right.ytm - left.ytm)
    z_val = left.z_spread + weight * (right.z_spread - left.z_spread)
    return ytm_val, z_val


def compute_issuer_greenium(
    slb: SLBBond,
    slb_quote: MarketQuote,
    vanilla_bonds: list[VanillaBond],
    vanilla_quotes: dict[str, MarketQuote],
    zero_curve: ZeroCurve,
    valuation_date: date,
) -> GreeniumResult:
    """Isolate raw SLB Greenium (in bps) relative to the issuer's matched vanilla curve.

    Sign convention:
        Negative bps (< 0) means the SLB trades at a *tighter* spread / lower yield
        than the issuer's vanilla curve (a Greenium benefit for the issuer).
        Positive bps (> 0) means the SLB trades *wider* / cheaper than vanilla.
    """
    if slb.currency != zero_curve.currency:
        raise ValueError(
            f"Currency mismatch: SLB {slb.isin} is {slb.currency.value}, "
            f"zero_curve is {zero_curve.currency.value}."
        )
    if slb.maturity_date <= valuation_date:
        raise ValueError(f"SLB {slb.isin} already matured on {slb.maturity_date}.")

    matched_points: list[VanillaCurvePoint] = []
    for vb in vanilla_bonds:
        if vb.issuer_id != slb.issuer_id or vb.currency != slb.currency:
            continue
        if vb.maturity_date <= valuation_date or vb.isin not in vanilla_quotes:
            continue

        q = vanilla_quotes[vb.isin]
        t_mat = year_fraction(
            valuation_date, vb.maturity_date, DayCountConvention.ACT_ACT_ISDA
        )
        ytm_val = ytm_from_clean_price(vb, valuation_date, q.clean_price)
        priced = price_from_ytm(vb, valuation_date, ytm_val)
        z_val = z_spread(vb, valuation_date, q.clean_price, zero_curve)
        matched_points.append(
            VanillaCurvePoint(
                isin=vb.isin,
                maturity_date=vb.maturity_date,
                years_to_maturity=t_mat,
                clean_price=q.clean_price,
                ytm=ytm_val,
                z_spread=z_val,
                modified_duration=priced.modified_duration,
            )
        )

    if not matched_points:
        raise ValueError(
            f"No same-issuer, same-currency vanilla bonds with quotes found for "
            f"{slb.isin} (issuer={slb.issuer_id}, currency={slb.currency.value})."
        )

    matched_points.sort(key=lambda pt: pt.years_to_maturity)

    slb_t = year_fraction(
        valuation_date, slb.maturity_date, DayCountConvention.ACT_ACT_ISDA
    )
    slb_ytm = ytm_from_clean_price(slb, valuation_date, slb_quote.clean_price)
    slb_z = z_spread(slb, valuation_date, slb_quote.clean_price, zero_curve)

    if len(matched_points) == 1:
        status = BracketStatus.SINGLE_PAIR
        interp_ytm = matched_points[0].ytm
        interp_z = matched_points[0].z_spread
    elif slb_t < matched_points[0].years_to_maturity:
        status = BracketStatus.EXTRAPOLATED_SHORT
        interp_ytm, interp_z = _linear_interp_or_extrap(
            slb_t, matched_points[0], matched_points[1]
        )
    elif slb_t > matched_points[-1].years_to_maturity:
        status = BracketStatus.EXTRAPOLATED_LONG
        interp_ytm, interp_z = _linear_interp_or_extrap(
            slb_t, matched_points[-2], matched_points[-1]
        )
    else:
        status = BracketStatus.BRACKETED
        left, right = matched_points[0], matched_points[1]
        for idx in range(len(matched_points) - 1):
            if (
                matched_points[idx].years_to_maturity
                <= slb_t
                <= matched_points[idx + 1].years_to_maturity
            ):
                left, right = matched_points[idx], matched_points[idx + 1]
                break
        interp_ytm, interp_z = _linear_interp_or_extrap(slb_t, left, right)

    nearest_gap = min(abs(pt.years_to_maturity - slb_t) for pt in matched_points)

    return GreeniumResult(
        slb_isin=slb.isin,
        issuer_id=slb.issuer_id,
        issuer_name=slb.issuer_name,
        currency=slb.currency,
        valuation_date=valuation_date,
        slb_years_to_maturity=slb_t,
        slb_clean_price=slb_quote.clean_price,
        slb_ytm=slb_ytm,
        slb_z_spread=slb_z,
        interp_vanilla_ytm=interp_ytm,
        interp_vanilla_z_spread=interp_z,
        raw_greenium_ytm_bps=(slb_ytm - interp_ytm) * 10_000.0,
        raw_greenium_z_spread_bps=(slb_z - interp_z) * 10_000.0,
        bracket_status=status,
        nearest_maturity_gap_years=nearest_gap,
        vanilla_points=matched_points,
    )


def compute_universe_greenium(
    slb_bonds: list[SLBBond],
    vanilla_bonds: list[VanillaBond],
    quotes: dict[str, MarketQuote],
    curves_by_currency: dict[Currency, ZeroCurve],
    valuation_date: date,
) -> list[GreeniumResult]:
    """Compute issuer-matched Greenium results across an entire SLB universe."""
    results: list[GreeniumResult] = []
    for slb in slb_bonds:
        if slb.isin not in quotes:
            raise KeyError(f"Missing MarketQuote for SLB {slb.isin}.")
        if slb.currency not in curves_by_currency:
            raise KeyError(f"Missing ZeroCurve for currency {slb.currency.value}.")
        results.append(
            compute_issuer_greenium(
                slb=slb,
                slb_quote=quotes[slb.isin],
                vanilla_bonds=vanilla_bonds,
                vanilla_quotes=quotes,
                zero_curve=curves_by_currency[slb.currency],
                valuation_date=valuation_date,
            )
        )
    return results
