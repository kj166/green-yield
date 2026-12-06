"""Core fixed-rate bond pricing engine built from first principles."""

from dataclasses import dataclass
from datetime import date

from dateutil.relativedelta import relativedelta
from scipy.optimize import brentq

from green_yield.quant.day_count import year_fraction
from green_yield.schemas.bonds import VanillaBond


@dataclass(frozen=True)
class CashFlow:
    """Single scheduled coupon and/or principal cash flow."""

    payment_date: date
    accrual_start: date
    accrual_end: date
    coupon_amount: float
    principal_amount: float
    total_amount: float
    applied_coupon_rate: float


@dataclass(frozen=True)
class BondPricingResult:
    """Complete bond pricing and interest-rate sensitivity summary."""

    clean_price: float
    dirty_price: float
    accrued_interest: float
    ytm: float
    macaulay_duration: float
    modified_duration: float
    dv01: float
    convexity: float


def generate_coupon_schedule(bond: VanillaBond) -> list[tuple[date, date]]:
    """Generate ascending (accrual_start, payment_date) periods stepping backward from maturity.

    Stepping backward from ``maturity_date`` preserves the coupon day-of-month anchor
    (standard fixed-income market convention, matching QuantLib ``DateGeneration.Backward``).
    """
    step_months = 12 // bond.frequency.value
    dates_desc = [bond.maturity_date]
    step_idx = 1

    while True:
        prev_date = bond.maturity_date - relativedelta(months=step_idx * step_months)
        if prev_date <= bond.issue_date:
            break
        dates_desc.append(prev_date)
        step_idx += 1

    dates_desc.append(bond.issue_date)
    dates_asc = list(reversed(dates_desc))
    return [(dates_asc[i], dates_asc[i + 1]) for i in range(len(dates_asc) - 1)]


def generate_cash_flows(
    bond: VanillaBond,
    settlement_date: date,
    extra_step_up_bps: float = 0.0,
    step_up_effective_date: date | None = None,
) -> list[CashFlow]:
    """Generate all future cash flows strictly after ``settlement_date``.

    Includes an optional SLB step-up hook: periods whose ``accrual_start`` is on or
    after ``step_up_effective_date`` receive ``extra_step_up_bps / 10_000`` added to
    their annualized coupon rate.
    """
    if not (bond.issue_date <= settlement_date < bond.maturity_date):
        raise ValueError(
            f"settlement_date ({settlement_date}) must satisfy "
            f"issue_date ({bond.issue_date}) <= settlement_date < maturity_date ({bond.maturity_date})."
        )

    step_months = 12 // bond.frequency.value
    freq = bond.frequency.value
    schedule = generate_coupon_schedule(bond)
    cash_flows: list[CashFlow] = []

    for accrual_start, payment_date in schedule:
        if payment_date <= settlement_date:
            continue

        applied_rate = bond.coupon_rate
        if (
            extra_step_up_bps > 0.0
            and step_up_effective_date is not None
            and accrual_start >= step_up_effective_date
        ):
            applied_rate += extra_step_up_bps / 10_000.0

        regular_start = payment_date - relativedelta(months=step_months)
        if accrual_start == regular_start:
            coupon_amount = bond.face_value * (applied_rate / freq)
        else:
            yf = year_fraction(
                accrual_start,
                payment_date,
                bond.day_count,
                ref_start=regular_start,
                ref_end=payment_date,
                frequency=freq,
            )
            coupon_amount = bond.face_value * applied_rate * yf

        principal_amount = bond.face_value if payment_date == bond.maturity_date else 0.0
        cash_flows.append(
            CashFlow(
                payment_date=payment_date,
                accrual_start=accrual_start,
                accrual_end=payment_date,
                coupon_amount=coupon_amount,
                principal_amount=principal_amount,
                total_amount=coupon_amount + principal_amount,
                applied_coupon_rate=applied_rate,
            )
        )

    return cash_flows


def _current_coupon_period(bond: VanillaBond, settlement_date: date) -> tuple[date, date]:
    """Locate the (accrual_start, payment_date) period containing ``settlement_date``."""
    for accrual_start, payment_date in generate_coupon_schedule(bond):
        if accrual_start <= settlement_date < payment_date:
            return accrual_start, payment_date
    raise ValueError(f"Could not locate coupon period for settlement_date={settlement_date}.")


def accrued_interest(bond: VanillaBond, settlement_date: date) -> float:
    """Compute accrued coupon interest from the last coupon date to ``settlement_date``."""
    if not (bond.issue_date <= settlement_date < bond.maturity_date):
        raise ValueError(
            f"settlement_date ({settlement_date}) must satisfy "
            f"issue_date ({bond.issue_date}) <= settlement_date < maturity_date ({bond.maturity_date})."
        )

    prev_dt, next_dt = _current_coupon_period(bond, settlement_date)
    if settlement_date == prev_dt:
        return 0.0

    step_months = 12 // bond.frequency.value
    ref_start = next_dt - relativedelta(months=step_months)
    yf = year_fraction(
        prev_dt,
        settlement_date,
        bond.day_count,
        ref_start=ref_start,
        ref_end=next_dt,
        frequency=bond.frequency.value,
    )
    return bond.face_value * bond.coupon_rate * yf


def _dirty_price_and_mac_dur(
    bond: VanillaBond,
    settlement_date: date,
    ytm: float,
    extra_step_up_bps: float = 0.0,
    step_up_effective_date: date | None = None,
) -> tuple[float, float]:
    """Internal helper returning (dirty_price, macaulay_duration) under periodic compounding."""
    freq = bond.frequency.value
    if ytm <= -float(freq):
        raise ValueError(f"ytm ({ytm}) yields non-positive compounding base (1 + ytm/f <= 0).")

    cash_flows = generate_cash_flows(
        bond,
        settlement_date,
        extra_step_up_bps=extra_step_up_bps,
        step_up_effective_date=step_up_effective_date,
    )
    prev_dt, next_dt = _current_coupon_period(bond, settlement_date)
    step_months = 12 // freq
    ref_start = next_dt - relativedelta(months=step_months)

    if settlement_date == prev_dt:
        w = 1.0
    else:
        w = (
            year_fraction(
                settlement_date,
                next_dt,
                bond.day_count,
                ref_start=ref_start,
                ref_end=next_dt,
                frequency=freq,
            )
            * freq
        )

    base = 1.0 + ytm / freq
    dirty_price = 0.0
    weighted_time_pv = 0.0
    for k, cf in enumerate(cash_flows):
        periods = w + k
        pv_k = cf.total_amount * (base ** (-periods))
        dirty_price += pv_k
        weighted_time_pv += (periods / freq) * pv_k

    macaulay_duration = weighted_time_pv / dirty_price
    return dirty_price, macaulay_duration


def price_from_ytm(
    bond: VanillaBond,
    settlement_date: date,
    ytm: float,
    extra_step_up_bps: float = 0.0,
    step_up_effective_date: date | None = None,
) -> BondPricingResult:
    """Price a bond and compute risk sensitivities from its periodic Yield to Maturity."""
    freq = bond.frequency.value
    dirty_price, mac_dur = _dirty_price_and_mac_dur(
        bond,
        settlement_date,
        ytm,
        extra_step_up_bps=extra_step_up_bps,
        step_up_effective_date=step_up_effective_date,
    )
    ai = accrued_interest(bond, settlement_date)
    clean_price = dirty_price - ai
    mod_dur = mac_dur / (1.0 + ytm / freq)

    dy = 1e-4  # 1 basis point central finite difference
    dirty_up, _ = _dirty_price_and_mac_dur(
        bond,
        settlement_date,
        ytm + dy,
        extra_step_up_bps=extra_step_up_bps,
        step_up_effective_date=step_up_effective_date,
    )
    dirty_down, _ = _dirty_price_and_mac_dur(
        bond,
        settlement_date,
        ytm - dy,
        extra_step_up_bps=extra_step_up_bps,
        step_up_effective_date=step_up_effective_date,
    )
    dv01 = (dirty_down - dirty_up) / 2.0
    convexity = (dirty_up + dirty_down - 2.0 * dirty_price) / (dirty_price * (dy**2))

    return BondPricingResult(
        clean_price=clean_price,
        dirty_price=dirty_price,
        accrued_interest=ai,
        ytm=ytm,
        macaulay_duration=mac_dur,
        modified_duration=mod_dur,
        dv01=dv01,
        convexity=convexity,
    )


def ytm_from_clean_price(
    bond: VanillaBond,
    settlement_date: date,
    clean_price: float,
    extra_step_up_bps: float = 0.0,
    step_up_effective_date: date | None = None,
) -> float:
    """Solve for periodic Yield to Maturity given a quoted clean price."""
    target_dirty = clean_price + accrued_interest(bond, settlement_date)

    def objective(y: float) -> float:
        dirty, _ = _dirty_price_and_mac_dur(
            bond,
            settlement_date,
            y,
            extra_step_up_bps=extra_step_up_bps,
            step_up_effective_date=step_up_effective_date,
        )
        return dirty - target_dirty

    return float(brentq(objective, -0.10, 1.00, xtol=1e-12))
