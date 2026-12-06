"""Application service layer orchestrating DuckDB reads and quant analytics."""

import json
from datetime import date
from pathlib import Path

from pydantic import BaseModel

from green_yield.data.db import (
    DEFAULT_DB_PATH,
    get_connection,
    load_emissions_history,
    load_issuers,
    load_latest_curve,
    load_latest_quotes,
    load_slb_bonds,
    load_vanilla_bonds,
)
from green_yield.quant.curves import ZeroCurve
from green_yield.quant.forensics import (
    ForensicsReport,
    QuadrantCategory,
    evaluate_slb_forensics,
)
from green_yield.quant.greenium import BracketStatus, GreeniumResult, compute_issuer_greenium
from green_yield.quant.slb_option import SLBValuationResult, price_slb_option
from green_yield.quant.spt_simulator import (
    SPTResolutionStatus,
    SPTSimulationResult,
    simulate_spt_trajectory,
)
from green_yield.quant.structuring import (
    DCMOptimizationResult,
    DCMSandboxParams,
    DCMStructureEvaluation,
    simulate_dcm_structure,
    solve_optimal_dcm_structure,
)
from green_yield.schemas.bonds import SLBBond
from green_yield.schemas.common import Currency
from green_yield.schemas.curves import YieldCurvePoint
from green_yield.schemas.market import EmissionsObservation, IssuerProfile, MarketQuote


class CurveResponse(BaseModel):
    """Sovereign risk-free yield curve payload with bootstrapped zero rates."""

    currency: Currency
    as_of_date: date
    source: str
    curve_type: str
    compounding: str
    raw_points: list[YieldCurvePoint]
    bootstrapped_zero_points: list[YieldCurvePoint]


class VanillaCurvePointModel(BaseModel):
    """Serializable matched vanilla bond curve observation."""

    isin: str
    maturity_date: date
    years_to_maturity: float
    clean_price: float
    ytm: float
    z_spread: float
    modified_duration: float


class GreeniumSummary(BaseModel):
    """Serializable issuer-matched Greenium decomposition."""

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
    vanilla_points: list[VanillaCurvePointModel]

    @classmethod
    def from_result(cls, res: GreeniumResult) -> "GreeniumSummary":
        return cls(
            slb_isin=res.slb_isin,
            issuer_id=res.issuer_id,
            issuer_name=res.issuer_name,
            currency=res.currency,
            valuation_date=res.valuation_date,
            slb_years_to_maturity=res.slb_years_to_maturity,
            slb_clean_price=res.slb_clean_price,
            slb_ytm=res.slb_ytm,
            slb_z_spread=res.slb_z_spread,
            interp_vanilla_ytm=res.interp_vanilla_ytm,
            interp_vanilla_z_spread=res.interp_vanilla_z_spread,
            raw_greenium_ytm_bps=res.raw_greenium_ytm_bps,
            raw_greenium_z_spread_bps=res.raw_greenium_z_spread_bps,
            bracket_status=res.bracket_status,
            nearest_maturity_gap_years=res.nearest_maturity_gap_years,
            vanilla_points=[
                VanillaCurvePointModel(**pt.__dict__) for pt in res.vanilla_points
            ],
        )


class UniverseIssuerSummary(BaseModel):
    """Single row/point for the Command Center Mispricing vs. Credibility Quadrant."""

    issuer_id: str
    issuer_name: str
    region: str
    country: str
    sector: str
    credit_rating: str
    slb_isin: str
    currency: Currency
    maturity_date: date
    coupon_rate: float
    step_up_bps: float
    p_miss: float
    resolution_status: SPTResolutionStatus
    raw_greenium_z_spread_bps: float
    option_value_bps: float
    option_adjusted_mispricing_bps: float
    relative_value_signal: str
    credibility_score: float
    quadrant: QuadrantCategory
    cfo_incentive_ratio: float | None
    red_flags: list[str]


class UniverseResponse(BaseModel):
    """Complete Command Center universe payload."""

    valuation_date: date
    total_issuers: int
    issuers: list[UniverseIssuerSummary]


class BacktestSummary(BaseModel):
    """Out-of-sample backtest proving pre-observation miss signal for resolved SLBs."""

    as_of_year: int
    target_year: int
    target_value: float
    actual_outcome_value: float
    actual_missed: bool
    out_of_sample_p_miss: float
    out_of_sample_median: float
    simulation: SPTSimulationResult


class IssuerDetailResponse(BaseModel):
    """Full Buy-Side + Sell-Side workbench payload for a single SLB issuer."""

    issuer: IssuerProfile
    slb: SLBBond
    quote: MarketQuote
    greenium: GreeniumSummary
    valuation: SLBValuationResult
    forensics: ForensicsReport
    emissions_history: list[EmissionsObservation]
    backtest: BacktestSummary | None = None


class _LoadedContext:
    def __init__(
        self,
        curves: dict[Currency, ZeroCurve],
        snapshots: dict[Currency, object],
        issuers: dict[str, IssuerProfile],
        slbs: list[SLBBond],
        vanillas: list,
        quotes: dict[str, MarketQuote],
        valuation_date: date,
    ) -> None:
        self.curves = curves
        self.snapshots = snapshots
        self.issuers = issuers
        self.slbs = slbs
        self.vanillas = vanillas
        self.quotes = quotes
        self.valuation_date = valuation_date


class GreenYieldService:
    """Stateless-per-request service reading analytical state from DuckDB."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH

    def _load_context(self) -> tuple[_LoadedContext, dict[str, list[EmissionsObservation]]]:
        conn = get_connection(self.db_path)
        try:
            usd_snap = load_latest_curve(conn, Currency.USD)
            eur_snap = load_latest_curve(conn, Currency.EUR)
            curves = {
                Currency.USD: ZeroCurve.from_snapshot(usd_snap),
                Currency.EUR: ZeroCurve.from_snapshot(eur_snap),
            }
            issuers = load_issuers(conn)
            slbs = load_slb_bonds(conn)
            vanillas = load_vanilla_bonds(conn)
            quotes = load_latest_quotes(conn)
            histories = {
                iss_id: load_emissions_history(conn, iss_id) for iss_id in issuers
            }
        finally:
            conn.close()

        val_date = min(usd_snap.as_of_date, eur_snap.as_of_date)
        ctx = _LoadedContext(
            curves=curves,
            snapshots={Currency.USD: usd_snap, Currency.EUR: eur_snap},
            issuers=issuers,
            slbs=slbs,
            vanillas=vanillas,
            quotes=quotes,
            valuation_date=val_date,
        )
        return ctx, histories

    def _find_slb(self, ctx: _LoadedContext, issuer_id: str) -> tuple[IssuerProfile, SLBBond]:
        target = issuer_id.strip().upper()
        for slb in ctx.slbs:
            if slb.issuer_id.upper() == target:
                return ctx.issuers[slb.issuer_id], slb
        raise KeyError(f"Issuer '{issuer_id}' not found in Green-Yield universe.")

    def get_curves(self) -> list[CurveResponse]:
        ctx, _ = self._load_context()
        responses: list[CurveResponse] = []
        for ccy in (Currency.USD, Currency.EUR):
            snap = ctx.snapshots[ccy]
            zc = ctx.curves[ccy]
            boot_points = [
                YieldCurvePoint(tenor_years=float(t), rate=float(r))
                for t, r in zip(zc.tenors, zc.zero_rates, strict=True)
            ]
            responses.append(
                CurveResponse(
                    currency=snap.currency,
                    as_of_date=snap.as_of_date,
                    source=snap.source,
                    curve_type=snap.curve_type,
                    compounding=snap.compounding,
                    raw_points=snap.points,
                    bootstrapped_zero_points=boot_points,
                )
            )
        return responses

    def get_universe(self) -> UniverseResponse:
        ctx, histories = self._load_context()
        summaries: list[UniverseIssuerSummary] = []

        for slb in ctx.slbs:
            issuer = ctx.issuers[slb.issuer_id]
            zc = ctx.curves[slb.currency]
            greenium = compute_issuer_greenium(
                slb=slb,
                slb_quote=ctx.quotes[slb.isin],
                vanilla_bonds=ctx.vanillas,
                vanilla_quotes=ctx.quotes,
                zero_curve=zc,
                valuation_date=ctx.valuation_date,
            )
            valuation = price_slb_option(
                slb=slb,
                greenium=greenium,
                emissions_history=histories.get(slb.issuer_id, []),
                zero_curve=zc,
                valuation_date=ctx.valuation_date,
            )
            forensics = evaluate_slb_forensics(slb, issuer, valuation)
            primary_b = valuation.spt_breakdowns[0]

            summaries.append(
                UniverseIssuerSummary(
                    issuer_id=issuer.issuer_id,
                    issuer_name=issuer.issuer_name,
                    region=issuer.region,
                    country=issuer.country,
                    sector=issuer.sector,
                    credit_rating=issuer.credit_rating,
                    slb_isin=slb.isin,
                    currency=slb.currency,
                    maturity_date=slb.maturity_date,
                    coupon_rate=slb.coupon_rate,
                    step_up_bps=primary_b.step_up_bps,
                    p_miss=primary_b.p_miss,
                    resolution_status=primary_b.resolution_status,
                    raw_greenium_z_spread_bps=valuation.raw_greenium_z_spread_bps,
                    option_value_bps=valuation.option_value_bps,
                    option_adjusted_mispricing_bps=valuation.option_adjusted_mispricing_bps,
                    relative_value_signal=valuation.relative_value_signal,
                    credibility_score=forensics.credibility_score,
                    quadrant=forensics.quadrant,
                    cfo_incentive_ratio=forensics.cfo_incentive_ratio,
                    red_flags=forensics.red_flags,
                )
            )

        return UniverseResponse(
            valuation_date=ctx.valuation_date,
            total_issuers=len(summaries),
            issuers=summaries,
        )

    def get_issuer_detail(self, issuer_id: str) -> IssuerDetailResponse:
        ctx, histories = self._load_context()
        issuer, slb = self._find_slb(ctx, issuer_id)
        zc = ctx.curves[slb.currency]
        hist = histories.get(issuer.issuer_id, [])

        greenium = compute_issuer_greenium(
            slb=slb,
            slb_quote=ctx.quotes[slb.isin],
            vanilla_bonds=ctx.vanillas,
            vanilla_quotes=ctx.quotes,
            zero_curve=zc,
            valuation_date=ctx.valuation_date,
        )
        valuation = price_slb_option(
            slb=slb,
            greenium=greenium,
            emissions_history=hist,
            zero_curve=zc,
            valuation_date=ctx.valuation_date,
        )
        forensics = evaluate_slb_forensics(slb, issuer, valuation)

        backtest: BacktestSummary | None = None
        primary_sim = valuation.simulations[0]
        if primary_sim.resolution_status in (
            SPTResolutionStatus.RESOLVED_MISSED,
            SPTResolutionStatus.RESOLVED_ACHIEVED,
        ):
            oos_cutoff = min(
                primary_sim.target_year - 1, primary_sim.last_observed_year - 1
            )
            pre_points = [o for o in hist if o.year <= oos_cutoff]
            if len(pre_points) >= 2:
                oos_sim = simulate_spt_trajectory(
                    spt=slb.spts[0],
                    history=hist,
                    valuation_date=ctx.valuation_date,
                    as_of_year=oos_cutoff,
                )
                backtest = BacktestSummary(
                    as_of_year=oos_cutoff,
                    target_year=primary_sim.target_year,
                    target_value=primary_sim.target_value,
                    actual_outcome_value=primary_sim.last_observed_value,
                    actual_missed=(
                        primary_sim.resolution_status == SPTResolutionStatus.RESOLVED_MISSED
                    ),
                    out_of_sample_p_miss=oos_sim.p_miss,
                    out_of_sample_median=oos_sim.median_at_target,
                    simulation=oos_sim,
                )

        return IssuerDetailResponse(
            issuer=issuer,
            slb=slb,
            quote=ctx.quotes[slb.isin],
            greenium=GreeniumSummary.from_result(greenium),
            valuation=valuation,
            forensics=forensics,
            emissions_history=hist,
            backtest=backtest,
        )

    def run_sandbox(
        self,
        issuer_id: str,
        params: DCMSandboxParams,
    ) -> DCMStructureEvaluation:
        ctx, histories = self._load_context()
        issuer, slb = self._find_slb(ctx, issuer_id)
        zc = ctx.curves[slb.currency]
        greenium = compute_issuer_greenium(
            slb=slb,
            slb_quote=ctx.quotes[slb.isin],
            vanilla_bonds=ctx.vanillas,
            vanilla_quotes=ctx.quotes,
            zero_curve=zc,
            valuation_date=ctx.valuation_date,
        )
        return simulate_dcm_structure(
            slb=slb,
            issuer=issuer,
            greenium=greenium,
            emissions_history=histories.get(issuer.issuer_id, []),
            zero_curve=zc,
            valuation_date=ctx.valuation_date,
            params=params,
        )

    def optimize_structure(self, issuer_id: str) -> DCMOptimizationResult:
        ctx, histories = self._load_context()
        issuer, slb = self._find_slb(ctx, issuer_id)
        zc = ctx.curves[slb.currency]
        greenium = compute_issuer_greenium(
            slb=slb,
            slb_quote=ctx.quotes[slb.isin],
            vanilla_bonds=ctx.vanillas,
            vanilla_quotes=ctx.quotes,
            zero_curve=zc,
            valuation_date=ctx.valuation_date,
        )
        return solve_optimal_dcm_structure(
            slb=slb,
            issuer=issuer,
            greenium=greenium,
            emissions_history=histories.get(issuer.issuer_id, []),
            zero_curve=zc,
            valuation_date=ctx.valuation_date,
        )

    def export_static_snapshot(self, output_path: Path | str) -> Path:
        """Export curves, universe quadrant, and all issuer details for zero-lag frontend boot."""
        curves = self.get_curves()
        universe = self.get_universe()
        issuers = {
            item.issuer_id: self.get_issuer_detail(item.issuer_id).model_dump(mode="json")
            for item in universe.issuers
        }
        payload = {
            "curves": [c.model_dump(mode="json") for c in curves],
            "universe": universe.model_dump(mode="json"),
            "issuers": issuers,
        }
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return target
