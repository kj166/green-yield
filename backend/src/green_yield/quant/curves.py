"""Sovereign zero-curve bootstrapping, PCHIP interpolation, and spread analytics."""

import math
from datetime import date

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.optimize import brentq

from green_yield.quant.bond_pricer import (
    accrued_interest,
    generate_cash_flows,
    ytm_from_clean_price,
)
from green_yield.quant.day_count import year_fraction
from green_yield.schemas.bonds import VanillaBond
from green_yield.schemas.common import Currency, DayCountConvention
from green_yield.schemas.curves import YieldCurveSnapshot


class ZeroCurve:
    """Continuously compounded zero-rate curve with shape-preserving PCHIP interpolation."""

    def __init__(
        self,
        currency: Currency,
        as_of_date: date,
        source: str,
        tenors: np.ndarray,
        zero_rates: np.ndarray,
        par_tenors: np.ndarray | None = None,
        par_rates: np.ndarray | None = None,
    ) -> None:
        self.currency = currency
        self.as_of_date = as_of_date
        self.source = source
        self.tenors = np.asarray(tenors, dtype=float)
        self.zero_rates = np.asarray(zero_rates, dtype=float)
        self._zero_interp = PchipInterpolator(self.tenors, self.zero_rates)

        if par_tenors is not None and par_rates is not None:
            self._par_tenors: np.ndarray | None = np.asarray(par_tenors, dtype=float)
            self._par_interp: PchipInterpolator | None = PchipInterpolator(
                self._par_tenors, np.asarray(par_rates, dtype=float)
            )
        else:
            self._par_tenors = None
            self._par_interp = None

    @classmethod
    def from_snapshot(cls, snapshot: YieldCurveSnapshot) -> "ZeroCurve":
        """Construct a continuous ``ZeroCurve`` from either a zero or par curve snapshot."""
        raw_tenors = np.array([pt.tenor_years for pt in snapshot.points], dtype=float)
        raw_rates = np.array([pt.rate for pt in snapshot.points], dtype=float)

        if snapshot.curve_type == "zero":
            zero_rates = _to_continuous_zero(raw_rates, snapshot.compounding)
            return cls(
                currency=snapshot.currency,
                as_of_date=snapshot.as_of_date,
                source=snapshot.source,
                tenors=raw_tenors,
                zero_rates=zero_rates,
            )

        # Par curve -> bootstrap semi-annual par bond identity onto a 0.5Y grid
        par_interp = PchipInterpolator(raw_tenors, raw_rates)
        min_tenor = float(raw_tenors[0])
        max_tenor = float(raw_tenors[-1])

        def eval_par(t: float) -> float:
            t_clamped = min(max(t, min_tenor), max_tenor)
            return float(par_interp(t_clamped))

        boot_tenors: list[float] = []
        boot_zeros: list[float] = []

        # Preserve sub-0.5Y money-market nodes (e.g., 3M T-bill) directly
        for t, y in zip(raw_tenors, raw_rates, strict=True):
            if t < 0.5 - 1e-9:
                df_short = 1.0 / (1.0 + float(y) * float(t))
                boot_tenors.append(float(t))
                boot_zeros.append(-math.log(df_short) / float(t))

        n_steps = max(1, round(max_tenor * 2))
        sum_prev_df = 0.0
        for step in range(1, n_steps + 1):
            t = 0.5 * step
            c_t = eval_par(t)
            df_t = (1.0 - (c_t / 2.0) * sum_prev_df) / (1.0 + c_t / 2.0)
            if df_t <= 0.0:
                raise ValueError(f"Non-positive discount factor encountered at tenor t={t}.")
            r_t = -math.log(df_t) / t
            sum_prev_df += df_t
            boot_tenors.append(t)
            boot_zeros.append(r_t)

        return cls(
            currency=snapshot.currency,
            as_of_date=snapshot.as_of_date,
            source=snapshot.source,
            tenors=np.array(boot_tenors, dtype=float),
            zero_rates=np.array(boot_zeros, dtype=float),
            par_tenors=raw_tenors,
            par_rates=raw_rates,
        )

    def zero_rate(self, t: float) -> float:
        """Evaluate continuously compounded zero rate at maturity ``t`` (flat outside bounds)."""
        if t <= 0.0:
            raise ValueError(f"Tenor t must be strictly positive, got {t}.")
        t_clamped = min(max(float(t), float(self.tenors[0])), float(self.tenors[-1]))
        return float(self._zero_interp(t_clamped))

    def discount_factor(self, t: float) -> float:
        """Compute risk-free present value factor exp(-r(t) * t)."""
        return math.exp(-self.zero_rate(t) * t)

    def par_yield(self, t: float) -> float:
        """Return sovereign par yield at maturity ``t`` (semi-annual bond equivalent)."""
        if t <= 0.0:
            raise ValueError(f"Tenor t must be strictly positive, got {t}.")
        if self._par_interp is not None and self._par_tenors is not None:
            t_clamped = min(max(float(t), float(self._par_tenors[0])), float(self._par_tenors[-1]))
            return float(self._par_interp(t_clamped))

        # Derive implied semi-annual par yield from the zero-rate discount curve
        times_desc: list[float] = []
        cursor = float(t)
        while cursor > 1e-9:
            times_desc.append(cursor)
            cursor -= 0.5
        times = list(reversed(times_desc))

        annuity = 0.0
        prev_t = 0.0
        for pay_t in times:
            dt = pay_t - prev_t
            annuity += dt * self.discount_factor(pay_t)
            prev_t = pay_t

        return (1.0 - self.discount_factor(t)) / annuity


def _to_continuous_zero(rates: np.ndarray, compounding: str) -> np.ndarray:
    """Convert quoted zero rates to continuous compounding."""
    if compounding == "continuous":
        return rates.copy()
    if compounding == "annual":
        return np.log(1.0 + rates)
    if compounding == "semi_annual":
        return 2.0 * np.log(1.0 + rates / 2.0)
    raise ValueError(f"Unsupported compounding convention: {compounding}")


def z_spread(
    bond: VanillaBond,
    settlement_date: date,
    clean_price: float,
    zero_curve: ZeroCurve,
    extra_step_up_bps: float = 0.0,
    step_up_effective_date: date | None = None,
) -> float:
    """Solve for the constant Z-spread (decimal) over the risk-free zero curve."""
    if bond.currency != zero_curve.currency:
        raise ValueError(
            f"Currency mismatch: bond is {bond.currency.value} while zero_curve is "
            f"{zero_curve.currency.value}. Never discount cash flows with a foreign curve."
        )

    cash_flows = generate_cash_flows(
        bond,
        settlement_date,
        extra_step_up_bps=extra_step_up_bps,
        step_up_effective_date=step_up_effective_date,
    )
    target_dirty = clean_price + accrued_interest(bond, settlement_date)

    times = [
        year_fraction(settlement_date, cf.payment_date, DayCountConvention.ACT_ACT_ISDA)
        for cf in cash_flows
    ]
    base_zeros = [zero_curve.zero_rate(t) for t in times]
    amounts = [cf.total_amount for cf in cash_flows]

    def objective(z: float) -> float:
        pv = sum(
            amt * math.exp(-(r0 + z) * t)
            for amt, r0, t in zip(amounts, base_zeros, times, strict=True)
        )
        return pv - target_dirty

    return float(brentq(objective, -0.10, 1.00, xtol=1e-12))


def g_spread(
    bond: VanillaBond,
    settlement_date: date,
    clean_price: float,
    zero_curve: ZeroCurve,
) -> float:
    """Compute G-spread: bond YTM minus currency-matched sovereign par yield at maturity."""
    if bond.currency != zero_curve.currency:
        raise ValueError(
            f"Currency mismatch: bond is {bond.currency.value} while zero_curve is "
            f"{zero_curve.currency.value}."
        )

    bond_ytm = ytm_from_clean_price(bond, settlement_date, clean_price)
    t_mat = year_fraction(settlement_date, bond.maturity_date, DayCountConvention.ACT_ACT_ISDA)
    benchmark_par = zero_curve.par_yield(t_mat)
    return bond_ytm - benchmark_par
