"""Quantitative fixed-income and stochastic modeling modules."""

from green_yield.quant.bond_pricer import (
    BondPricingResult,
    CashFlow,
    accrued_interest,
    generate_cash_flows,
    generate_coupon_schedule,
    price_from_ytm,
    ytm_from_clean_price,
)
from green_yield.quant.curves import ZeroCurve, g_spread, z_spread
from green_yield.quant.day_count import year_fraction
from green_yield.quant.forensics import (
    ForensicCheck,
    ForensicsReport,
    ForensicStatus,
    QuadrantCategory,
    evaluate_slb_forensics,
)
from green_yield.quant.greenium import (
    BracketStatus,
    GreeniumResult,
    VanillaCurvePoint,
    compute_issuer_greenium,
    compute_universe_greenium,
)
from green_yield.quant.slb_option import (
    SLBValuationResult,
    SPTOptionBreakdown,
    price_slb_option,
)
from green_yield.quant.spt_simulator import (
    PercentileBand,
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

__all__ = [
    "BondPricingResult",
    "BracketStatus",
    "CashFlow",
    "DCMOptimizationResult",
    "DCMSandboxParams",
    "DCMStructureEvaluation",
    "ForensicCheck",
    "ForensicStatus",
    "ForensicsReport",
    "GreeniumResult",
    "PercentileBand",
    "QuadrantCategory",
    "SLBValuationResult",
    "SPTOptionBreakdown",
    "SPTResolutionStatus",
    "SPTSimulationResult",
    "VanillaCurvePoint",
    "ZeroCurve",
    "accrued_interest",
    "compute_issuer_greenium",
    "compute_universe_greenium",
    "evaluate_slb_forensics",
    "g_spread",
    "generate_cash_flows",
    "generate_coupon_schedule",
    "price_from_ytm",
    "price_slb_option",
    "simulate_dcm_structure",
    "simulate_spt_trajectory",
    "solve_optimal_dcm_structure",
    "year_fraction",
    "ytm_from_clean_price",
    "z_spread",
]
