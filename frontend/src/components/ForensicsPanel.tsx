"use client";

import { AlertTriangle, CheckCircle2, Scale, ShieldAlert } from "lucide-react";
import { FORENSIC_STATUS_STYLE, formatRatioPct } from "@/lib/format";
import type { Currency, ForensicsReport } from "@/types/greenYield";

interface ForensicsPanelProps {
  forensics: ForensicsReport;
  currency: Currency;
  amountIssuedMillions: number | null;
}

export function ForensicsPanel({
  forensics,
  currency,
  amountIssuedMillions,
}: ForensicsPanelProps) {
  const penaltyM = forensics.total_conditional_penalty_pv_millions ?? 0;
  const capexM = forensics.estimated_abatement_capex_millions ?? 0;
  const ratio = forensics.cfo_incentive_ratio;
  const meterPct = ratio !== null ? Math.min(100, (ratio / 0.03) * 100) : 0;

  return (
    <section className="space-y-4">
      {/* CFO Arbitrage Bar */}
      <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-[0_1px_3px_rgba(15,23,42,0.06)]">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-2xl">
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-[#13294b]">
              <Scale className="h-4 w-4 text-amber-600" />
              CFO Economic Arbitrage Test: Pay Penalty vs. Fund Transition
            </div>
            <p className="mt-1 text-xs leading-relaxed text-slate-600">
              Compares the present value of the maximum contractual SLB penalty against
              the issuer&apos;s estimated transition CapEx required to hit the target. Below{" "}
              <strong className="text-slate-900">0.5%</strong>, paying the penalty is
              economically rational greenwashing.
            </p>
          </div>
          <div className="text-right">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              Incentive Ratio
            </div>
            <div
              className={`font-mono-num text-2xl font-bold ${
                ratio !== null && ratio >= 0.02
                  ? "text-emerald-700"
                  : ratio !== null && ratio >= 0.005
                    ? "text-amber-700"
                    : "text-rose-700"
              }`}
            >
              {formatRatioPct(ratio)}
            </div>
          </div>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="text-[11px] font-medium text-slate-500">
              PV(Max Penalty on {amountIssuedMillions ? `${currency} ${amountIssuedMillions}M` : "Issue"})
            </div>
            <div className="mt-1 font-mono-num text-lg font-bold text-slate-900">
              {currency} {penaltyM.toFixed(2)}M
            </div>
          </div>

          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="text-[11px] font-medium text-slate-500">
              Est. Abatement Transition CapEx
            </div>
            <div className="mt-1 font-mono-num text-lg font-bold text-slate-800">
              {capexM > 0 ? `${currency} ${capexM.toFixed(0)}M` : "N/A"}
            </div>
          </div>

          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="flex items-center justify-between text-[11px] font-medium text-slate-600">
              <span>Institutional Target (&ge; 2.0%)</span>
              <span className="font-mono-num text-slate-800">
                {formatRatioPct(ratio)} / 2.00%
              </span>
            </div>
            <div className="mt-2.5 h-2.5 w-full overflow-hidden rounded-full bg-slate-200">
              <div
                className={`h-full rounded-full transition-all ${
                  ratio !== null && ratio >= 0.02
                    ? "bg-emerald-600"
                    : ratio !== null && ratio >= 0.005
                      ? "bg-amber-500"
                      : "bg-rose-600"
                }`}
                style={{ width: `${meterPct}%` }}
              />
            </div>
          </div>
        </div>
      </div>

      {/* 4-Factor Structural Scorecard */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {forensics.checks.map((chk) => {
          const style = FORENSIC_STATUS_STYLE[chk.status];
          const pct = Math.round((chk.score / chk.max_score) * 100);
          return (
            <div
              key={chk.code}
              className="rounded-lg border border-slate-200 bg-white p-4 shadow-[0_1px_3px_rgba(15,23,42,0.06)]"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  {chk.status === "pass" ? (
                    <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
                  ) : chk.status === "warn" ? (
                    <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
                  ) : (
                    <ShieldAlert className="h-4 w-4 shrink-0 text-rose-600" />
                  )}
                  <h4 className="text-sm font-semibold text-slate-900">
                    {chk.title}
                  </h4>
                </div>

                <div className="flex items-center gap-2">
                  <span className="font-mono-num text-xs font-semibold text-slate-700">
                    {chk.score.toFixed(0)}/{chk.max_score.toFixed(0)}
                  </span>
                  <span
                    className={`rounded border px-1.5 py-0.5 text-[10px] font-bold uppercase ${style.badgeClass}`}
                  >
                    {style.label}
                  </span>
                </div>
              </div>

              <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
                <div
                  className={`h-full rounded-full ${style.barClass}`}
                  style={{ width: `${pct}%` }}
                />
              </div>

              <div className="mt-2.5 font-mono-num text-xs font-semibold text-blue-700">
                {chk.metric_value}
              </div>
              <p className="mt-1 text-xs leading-relaxed text-slate-600">
                {chk.explanation}
              </p>
            </div>
          );
        })}
      </div>
    </section>
  );
}
