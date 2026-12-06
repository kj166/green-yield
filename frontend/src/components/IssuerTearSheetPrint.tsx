"use client";

import { formatBps, formatPct, formatRatioPct, formatSignedBps } from "@/lib/format";
import type { DCMOptimizationResult, IssuerDetailResponse } from "@/types/greenYield";

interface IssuerTearSheetPrintProps {
  detail: IssuerDetailResponse;
  optimization?: DCMOptimizationResult | null;
}

export function IssuerTearSheetPrint({
  detail,
  optimization,
}: IssuerTearSheetPrintProps) {
  const { issuer, slb, greenium, valuation, forensics, backtest } = detail;
  const spt = slb.spts[0];

  return (
    <div className="hidden print:block bg-white text-slate-900 p-6 text-xs leading-normal">
      {/* Header */}
      <div className="flex items-start justify-between border-b-2 border-slate-900 pb-3">
        <div>
          <div className="text-[10px] font-bold uppercase tracking-widest text-slate-500">
            Green-Yield | Institutional Sustainable Debt &amp; DCM Credit Memo
          </div>
          <h1 className="mt-0.5 text-xl font-bold text-slate-900">
            {issuer.issuer_name} ({slb.isin})
          </h1>
          <div className="mt-0.5 text-[11px] text-slate-600">
            {issuer.region} ({issuer.country}) · {issuer.sector} · Rating:{" "}
            {issuer.credit_rating} · {slb.currency}{" "}
            {slb.amount_issued_millions ? `${slb.amount_issued_millions}M` : ""} ·{" "}
            {(slb.coupon_rate * 100).toFixed(3)}% Due {slb.maturity_date}
          </div>
        </div>
        <div className="text-right">
          <div className="text-[10px] uppercase text-slate-500">Valuation Date</div>
          <div className="font-mono font-bold">{valuation.valuation_date}</div>
          <div className="mt-1 inline-block border border-slate-900 px-2 py-0.5 font-bold uppercase">
            {valuation.relative_value_signal.replace(/_/g, " ")}
          </div>
        </div>
      </div>

      {/* Pricing & Option Decomposition */}
      <div className="mt-4 grid grid-cols-4 gap-3 border-b border-slate-300 pb-3">
        <div className="border border-slate-300 p-2">
          <div className="text-[10px] uppercase text-slate-500">SLB Market Z-Spd</div>
          <div className="font-mono text-sm font-bold">
            {formatBps(valuation.market_slb_z_spread_bps)}
          </div>
          <div className="text-[10px] text-slate-600">
            Vanilla Curve: {formatBps(valuation.vanilla_interp_z_spread_bps)}
          </div>
        </div>
        <div className="border border-slate-300 p-2">
          <div className="text-[10px] uppercase text-slate-500">Raw Greenium</div>
          <div className="font-mono text-sm font-bold">
            {formatSignedBps(valuation.raw_greenium_z_spread_bps)}
          </div>
          <div className="text-[10px] text-slate-600">
            Method: {greenium.bracket_status}
          </div>
        </div>
        <div className="border border-slate-300 p-2">
          <div className="text-[10px] uppercase text-slate-500">Embedded Option</div>
          <div className="font-mono text-sm font-bold">
            {formatBps(valuation.option_value_bps, 2)}
          </div>
          <div className="text-[10px] text-slate-600">
            P(Miss): {formatPct(valuation.spt_breakdowns[0].p_miss, 1)} · +
            {spt.step_up_bps.toFixed(0)} bps
          </div>
        </div>
        <div className="border border-slate-300 p-2">
          <div className="text-[10px] uppercase text-slate-500">OA Mispricing</div>
          <div className="font-mono text-sm font-bold">
            {formatSignedBps(valuation.option_adjusted_mispricing_bps, 2)}
          </div>
          <div className="text-[10px] text-slate-600">
            Credibility: {forensics.credibility_score.toFixed(1)} / 100
          </div>
        </div>
      </div>

      {/* SPT Contract & Backtest */}
      <div className="mt-3 grid grid-cols-2 gap-4">
        <div>
          <h2 className="font-bold uppercase tracking-wider text-slate-700">
            SPT Structure &amp; Economic Bite
          </h2>
          <p className="mt-1">
            <strong>KPI:</strong> {spt.kpi_name} ({spt.kpi_unit})
            <br />
            <strong>Baseline ({spt.baseline_year}):</strong> {spt.baseline_value} &rarr;{" "}
            <strong>Target ({spt.target_observation_date}):</strong> {spt.target_value}
            <br />
            <strong>Payout:</strong> +{spt.step_up_bps} bps ({spt.payout_type}) effective{" "}
            {spt.step_up_effective_date}
            <br />
            <strong>CFO Incentive Ratio:</strong>{" "}
            {formatRatioPct(forensics.cfo_incentive_ratio)} (PV Penalty{" "}
            {slb.currency}{" "}
            {(forensics.total_conditional_penalty_pv_millions ?? 0).toFixed(2)}M vs. CapEx{" "}
            {slb.currency}{" "}
            {(forensics.estimated_abatement_capex_millions ?? 0).toFixed(0)}M)
          </p>
        </div>

        <div>
          <h2 className="font-bold uppercase tracking-wider text-slate-700">
            {backtest ? "Out-of-Sample Model Validation" : "Issuer Transition Profile"}
          </h2>
          {backtest ? (
            <p className="mt-1">
              <strong>Cutoff Year:</strong> {backtest.as_of_year} (prior to{" "}
              {backtest.target_year} observation)
              <br />
              <strong>Out-of-Sample P(Miss):</strong>{" "}
              {formatPct(backtest.out_of_sample_p_miss, 1)} (Median{" "}
              {backtest.out_of_sample_median.toFixed(2)})
              <br />
              <strong>Realized Outcome:</strong> {backtest.actual_outcome_value} vs.{" "}
              {backtest.target_value} target (
              {backtest.actual_missed ? "MISSED -> STEP-UP" : "ACHIEVED"})
            </p>
          ) : (
            <p className="mt-1 text-slate-700">{issuer.notes}</p>
          )}
        </div>
      </div>

      {/* 4-Factor Greenwashing Forensics */}
      <div className="mt-3">
        <h2 className="font-bold uppercase tracking-wider text-slate-700">
          4-Factor Structural Forensics ({forensics.credibility_score.toFixed(1)}/100)
        </h2>
        <table className="mt-1 w-full border-collapse border border-slate-300 text-[11px]">
          <thead>
            <tr className="bg-slate-100 text-left">
              <th className="border border-slate-300 px-2 py-1">Pillar</th>
              <th className="border border-slate-300 px-2 py-1">Status</th>
              <th className="border border-slate-300 px-2 py-1">Score</th>
              <th className="border border-slate-300 px-2 py-1">Observed Metric</th>
            </tr>
          </thead>
          <tbody>
            {forensics.checks.map((c) => (
              <tr key={c.code}>
                <td className="border border-slate-300 px-2 py-1 font-semibold">
                  {c.title}
                </td>
                <td className="border border-slate-300 px-2 py-1 uppercase">
                  {c.status}
                </td>
                <td className="border border-slate-300 px-2 py-1 font-mono">
                  {c.score}/{c.max_score}
                </td>
                <td className="border border-slate-300 px-2 py-1">
                  {c.metric_value}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Optional DCM Optimization Summary */}
      {optimization && (
        <div className="mt-3 border border-slate-400 bg-slate-50 p-2.5">
          <div className="font-bold uppercase text-slate-800">
            Sell-Side DCM Recommended Restructuring (Credibility{" "}
            {optimization.current.credibility_score.toFixed(1)} &rarr;{" "}
            {optimization.recommended.credibility_score.toFixed(1)})
          </div>
          <ul className="mt-1 list-disc pl-4">
            {optimization.recommendations.map((rec, i) => (
              <li key={i}>{rec}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Source Provenance Footer */}
      <div className="mt-3 border-t border-slate-300 pt-2 text-[10px] text-slate-500">
        {spt.citations[0] && (
          <div>
            Source: {spt.citations[0].document_title} (p.{" "}
            {spt.citations[0].page_number}) — &ldquo;
            {spt.citations[0].verbatim_quote}&rdquo;
          </div>
        )}
        <div className="mt-0.5">
          Quote Source: {detail.quote.source} (indicative={String(detail.quote.is_indicative)}) ·
          Curves: FRED UST / ECB AAA Spot.
        </div>
      </div>
    </div>
  );
}
