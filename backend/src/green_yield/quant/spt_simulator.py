"""Stochastic emissions and KPI trajectory simulator for SLB option pricing."""

import itertools
import math
from datetime import date
from enum import Enum
from typing import Literal

import numpy as np
from pydantic import BaseModel, Field

from green_yield.schemas.bonds import SPTClause
from green_yield.schemas.market import EmissionsObservation


class SPTResolutionStatus(str, Enum):
    """Lifecycle status of an SPT observation relative to valuation_date."""

    PROJECTED = "projected"
    PENDING_VERIFICATION = "pending_verification"
    RESOLVED_MISSED = "resolved_missed"
    RESOLVED_ACHIEVED = "resolved_achieved"


class PercentileBand(BaseModel):
    """Annual Monte Carlo percentile cone node for fan-chart visualization."""

    year: int
    p10: float
    p25: float
    p50: float
    p75: float
    p90: float


class SPTSimulationResult(BaseModel):
    """Calibrated stochastic KPI forecast and miss-probability result."""

    kpi_name: str
    kpi_unit: str
    direction: Literal["decrease", "increase"]
    target_value: float
    target_year: int
    resolution_status: SPTResolutionStatus
    last_observed_year: int
    last_observed_value: float
    calibrated_drift: float
    calibrated_volatility: float
    process_type: Literal["gbm", "bounded_linear"]
    n_paths: int
    p_miss: float = Field(..., ge=0.0, le=1.0)
    median_at_target: float
    bau_achievable: bool
    fan_chart: list[PercentileBand]


def _filter_and_sort_history(
    spt: SPTClause,
    history: list[EmissionsObservation],
    as_of_year: int | None,
) -> list[EmissionsObservation]:
    """Select chronological observations matching the SPT KPI up to ``as_of_year``."""
    matching = [obs for obs in history if obs.kpi_name.lower() == spt.kpi_name.lower()]
    if not matching:
        matching = list(history)
    if as_of_year is not None:
        matching = [obs for obs in matching if obs.year <= as_of_year]
    matching.sort(key=lambda obs: obs.year)

    if len(matching) == 1 and spt.baseline_year < matching[0].year:
        matching.insert(
            0,
            EmissionsObservation(
                issuer_id=matching[0].issuer_id,
                year=spt.baseline_year,
                kpi_name=spt.kpi_name,
                kpi_unit=spt.kpi_unit,
                value=spt.baseline_value,
                verified=True,
                source="SPT Baseline",
            ),
        )
    elif not matching:
        matching = [
            EmissionsObservation(
                issuer_id="UNKNOWN",
                year=spt.baseline_year,
                kpi_name=spt.kpi_name,
                kpi_unit=spt.kpi_unit,
                value=spt.baseline_value,
                verified=True,
                source="SPT Baseline",
            )
        ]
    return matching


def _calibrate_process(
    obs: list[EmissionsObservation],
    process_type: Literal["gbm", "bounded_linear"],
    drift_shift: float,
    vol_multiplier: float,
    min_sigma: float,
) -> tuple[float, float]:
    """Estimate annualized drift and volatility from historical KPI observations."""
    if len(obs) < 2:
        floor = 3.0 if process_type == "bounded_linear" else min_sigma
        return drift_shift, floor * vol_multiplier

    changes: list[float] = []
    for prev, curr in itertools.pairwise(obs):
        dt = max(1, curr.year - prev.year)
        if process_type == "bounded_linear":
            changes.append((curr.value - prev.value) / dt)
        else:
            p_val = max(prev.value, 1e-9)
            c_val = max(curr.value, 1e-9)
            changes.append(math.log(c_val / p_val) / dt)

    arr = np.asarray(changes, dtype=float)
    drift = float(np.mean(arr)) + drift_shift
    raw_sigma = float(np.std(arr, ddof=1)) if len(arr) >= 2 else 0.0
    floor = 3.0 if process_type == "bounded_linear" else min_sigma
    sigma = max(raw_sigma, floor) * vol_multiplier
    return drift, sigma


def _collapsed_band(year: int, value: float) -> PercentileBand:
    return PercentileBand(
        year=year, p10=value, p25=value, p50=value, p75=value, p90=value
    )


def simulate_spt_trajectory(
    spt: SPTClause,
    history: list[EmissionsObservation],
    valuation_date: date,
    n_paths: int = 10_000,
    seed: int = 42,
    as_of_year: int | None = None,
    drift_shift: float = 0.0,
    vol_multiplier: float = 1.0,
    min_sigma: float = 0.03,
) -> SPTSimulationResult:
    """Simulate KPI trajectories to ``target_observation_date`` using antithetic Monte Carlo.

    Uses Geometric Brownian Motion (``gbm``) for strictly positive emissions/intensity
    metrics, and ``bounded_linear`` clamped to ``[0, 100]`` for percentage KPIs.
    Supports out-of-sample backtesting via ``as_of_year``.
    """
    obs = _filter_and_sort_history(spt, history, as_of_year=as_of_year)
    target_year = spt.target_observation_date.year
    process_type: Literal["gbm", "bounded_linear"] = (
        "bounded_linear"
        if (spt.direction == "increase" and "%" in spt.kpi_unit)
        else "gbm"
    )

    last_obs = obs[-1]
    is_fy_early_resolved = (
        spt.target_observation_date.month <= 3 and last_obs.year >= target_year - 1
    )
    can_resolve_historically = (
        as_of_year is None
        and spt.target_observation_date <= valuation_date
        and (last_obs.year >= target_year or is_fy_early_resolved)
    )

    if can_resolve_historically:
        target_candidates = [o for o in obs if o.year == target_year]
        resolved_obs = target_candidates[-1] if target_candidates else last_obs
        pre_obs = [o for o in obs if o.year <= resolved_obs.year]
        drift, sigma = _calibrate_process(
            pre_obs, process_type, drift_shift, vol_multiplier, min_sigma
        )
        missed = (
            resolved_obs.value > spt.target_value
            if spt.direction == "decrease"
            else resolved_obs.value < spt.target_value
        )
        status = (
            SPTResolutionStatus.RESOLVED_MISSED
            if missed
            else SPTResolutionStatus.RESOLVED_ACHIEVED
        )
        fan_chart = [_collapsed_band(o.year, o.value) for o in pre_obs]
        return SPTSimulationResult(
            kpi_name=spt.kpi_name,
            kpi_unit=spt.kpi_unit,
            direction=spt.direction,
            target_value=spt.target_value,
            target_year=target_year,
            resolution_status=status,
            last_observed_year=resolved_obs.year,
            last_observed_value=resolved_obs.value,
            calibrated_drift=drift,
            calibrated_volatility=sigma,
            process_type=process_type,
            n_paths=0,
            p_miss=1.0 if missed else 0.0,
            median_at_target=resolved_obs.value,
            bau_achievable=not missed,
            fan_chart=fan_chart,
        )

    drift, sigma = _calibrate_process(
        obs, process_type, drift_shift, vol_multiplier, min_sigma
    )

    # Determine forward simulation horizon
    n_steps = max(0, target_year - last_obs.year)
    fan_chart = [_collapsed_band(o.year, o.value) for o in obs]

    if n_steps == 0:
        terminal_val = last_obs.value
        missed = (
            terminal_val > spt.target_value
            if spt.direction == "decrease"
            else terminal_val < spt.target_value
        )
        status = (
            SPTResolutionStatus.PENDING_VERIFICATION
            if (as_of_year is None and spt.target_observation_date <= valuation_date)
            else SPTResolutionStatus.PROJECTED
        )
        return SPTSimulationResult(
            kpi_name=spt.kpi_name,
            kpi_unit=spt.kpi_unit,
            direction=spt.direction,
            target_value=spt.target_value,
            target_year=target_year,
            resolution_status=status,
            last_observed_year=last_obs.year,
            last_observed_value=last_obs.value,
            calibrated_drift=drift,
            calibrated_volatility=sigma,
            process_type=process_type,
            n_paths=0,
            p_miss=1.0 if missed else 0.0,
            median_at_target=terminal_val,
            bau_achievable=not missed,
            fan_chart=fan_chart,
        )

    half = max(1, n_paths // 2)
    actual_paths = half * 2
    rng = np.random.default_rng(seed)
    paths = np.full(actual_paths, last_obs.value, dtype=float)

    for step in range(1, n_steps + 1):
        z_half = rng.standard_normal(half)
        z = np.concatenate([z_half, -z_half])
        if process_type == "bounded_linear":
            paths = np.clip(paths + drift + sigma * z, 0.0, 100.0)
        else:
            paths = paths * np.exp(drift + sigma * z)

        q10, q25, q50, q75, q90 = np.percentile(paths, [10, 25, 50, 75, 90])
        fan_chart.append(
            PercentileBand(
                year=last_obs.year + step,
                p10=float(q10),
                p25=float(q25),
                p50=float(q50),
                p75=float(q75),
                p90=float(q90),
            )
        )

    if spt.direction == "decrease":
        p_miss = float(np.mean(paths > spt.target_value))
        median_val = float(np.median(paths))
        bau_achievable = median_val <= spt.target_value
    else:
        p_miss = float(np.mean(paths < spt.target_value))
        median_val = float(np.median(paths))
        bau_achievable = median_val >= spt.target_value

    status = (
        SPTResolutionStatus.PENDING_VERIFICATION
        if (as_of_year is None and spt.target_observation_date <= valuation_date)
        else SPTResolutionStatus.PROJECTED
    )

    return SPTSimulationResult(
        kpi_name=spt.kpi_name,
        kpi_unit=spt.kpi_unit,
        direction=spt.direction,
        target_value=spt.target_value,
        target_year=target_year,
        resolution_status=status,
        last_observed_year=last_obs.year,
        last_observed_value=last_obs.value,
        calibrated_drift=drift,
        calibrated_volatility=sigma,
        process_type=process_type,
        n_paths=actual_paths,
        p_miss=p_miss,
        median_at_target=median_val,
        bau_achievable=bau_achievable,
        fan_chart=fan_chart,
    )
