import type {
  ForensicStatus,
  QuadrantCategory,
  SPTResolutionStatus,
} from "@/types/greenYield";

export function formatBps(value: number, decimals = 1): string {
  return `${value.toFixed(decimals)} bps`;
}

export function formatSignedBps(value: number, decimals = 1): string {
  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toFixed(decimals)} bps`;
}

export function formatPct(decimalValue: number, decimals = 2): string {
  return `${(decimalValue * 100).toFixed(decimals)}%`;
}

export function formatRatioPct(
  ratio: number | null,
  decimals = 2,
): string {
  if (ratio === null || ratio === undefined) return "N/A";
  return `${(ratio * 100).toFixed(decimals)}%`;
}

export const QUADRANT_META: Record<
  QuadrantCategory,
  {
    label: string;
    shortLabel: string;
    color: string;
    bgClass: string;
    textClass: string;
    borderClass: string;
    description: string;
  }
> = {
  credible_alpha: {
    label: "Credible Alpha",
    shortLabel: "Credible Alpha",
    color: "#059669",
    bgClass: "bg-emerald-50",
    textClass: "text-emerald-800",
    borderClass: "border-emerald-200",
    description:
      "Structurally credible SLB trading cheap vs. option-adjusted fair spread.",
  },
  cheap_with_loopholes: {
    label: "Cheap w/ Loopholes",
    shortLabel: "Loophole Value",
    color: "#d97706",
    bgClass: "bg-amber-50",
    textClass: "text-amber-800",
    borderClass: "border-amber-200",
    description:
      "Positive option value, but weak governance or call-escape risk lowers credibility.",
  },
  credible_rich: {
    label: "Credible Fair/Rich",
    shortLabel: "Credible Rich",
    color: "#2563eb",
    bgClass: "bg-blue-50",
    textClass: "text-blue-800",
    borderClass: "border-blue-200",
    description:
      "Reasonable structure, but market greenium overpays relative to step-up odds.",
  },
  overpriced_greenwash: {
    label: "Overpriced Greenwash",
    shortLabel: "Greenwash Risk",
    color: "#e11d48",
    bgClass: "bg-rose-50",
    textClass: "text-rose-800",
    borderClass: "border-rose-200",
    description:
      "Trades tighter than vanilla curve despite weak incentives and structural flaws.",
  },
};

export const SIGNAL_META: Record<
  "CHEAP_BUY_SLB" | "FAIR_VALUE" | "RICH_AVOID_SLB",
  { label: string; className: string }
> = {
  CHEAP_BUY_SLB: {
    label: "BUY SLB (CHEAP)",
    className: "bg-emerald-50 text-emerald-800 border-emerald-200",
  },
  FAIR_VALUE: {
    label: "FAIR VALUE",
    className: "bg-slate-100 text-slate-700 border-slate-300",
  },
  RICH_AVOID_SLB: {
    label: "AVOID (RICH)",
    className: "bg-rose-50 text-rose-800 border-rose-200",
  },
};

export const RESOLUTION_LABELS: Record<SPTResolutionStatus, string> = {
  projected: "Projected",
  pending_verification: "Pending Verif.",
  resolved_missed: "Missed (Step-Up)",
  resolved_achieved: "Achieved",
};

export const FORENSIC_STATUS_STYLE: Record<
  ForensicStatus,
  { label: string; badgeClass: string; barClass: string }
> = {
  pass: {
    label: "PASS",
    badgeClass: "bg-emerald-50 text-emerald-800 border-emerald-200",
    barClass: "bg-emerald-600",
  },
  warn: {
    label: "WARN",
    badgeClass: "bg-amber-50 text-amber-800 border-amber-200",
    barClass: "bg-amber-500",
  },
  fail: {
    label: "FAIL",
    badgeClass: "bg-rose-50 text-rose-800 border-rose-200",
    barClass: "bg-rose-600",
  },
};
