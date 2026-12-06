"use client";

import { useEffect, useMemo, useState } from "react";
import {
  CheckCircle2,
  Loader2,
  RotateCcw,
  Sliders,
  Sparkles,
  XCircle,
} from "lucide-react";
import {
  type DataMode,
  optimizeDCMStructure,
  runDCMSandbox,
} from "@/lib/api";
import { formatBps, formatRatioPct } from "@/lib/format";
import type {
  DCMOptimizationResult,
  DCMSandboxParams,
  DCMStructureEvaluation,
  IssuerDetailResponse,
} from "@/types/greenYield";

interface DCMSandboxPanelProps {
  detail: IssuerDetailResponse;
  dataMode: DataMode;
  onEvaluationChange?: (ev: DCMStructureEvaluation | null) => void;
  onOptimizationResult?: (opt: DCMOptimizationResult | null) => void;
}

function buildBaselineEval(detail: IssuerDetailResponse): DCMStructureEvaluation {
  const spt = detail.slb.spts[0];
  const brk = detail.valuation.spt_breakdowns[0];
  return {
    proposed_step_up_bps: spt.step_up_bps,
    proposed_observation_date: spt.target_observation_date,
    proposed_step_up_effective_date: spt.step_up_effective_date,
    proposed_target_value: spt.target_value,
    call_protected: !detail.forensics.has_call_before_step_up_risk,
    p_miss: brk.p_miss,
    option_value_bps: detail.valuation.option_value_bps,
    fair_issue_z_spread_bps: detail.valuation.fair_slb_z_spread_bps,
    conditional_penalty_pv_per_100: brk.conditional_penalty_pv_per_100,
    conditional_penalty_pv_millions:
      detail.forensics.total_conditional_penalty_pv_millions,
    cfo_incentive_ratio: detail.forensics.cfo_incentive_ratio,
    original_tail_ratio: detail.forensics.original_tail_ratio,
    credibility_score: detail.forensics.credibility_score,
    passes_icma_credibility:
      detail.forensics.credibility_score >= 70 &&
      !detail.forensics.has_call_before_step_up_risk &&
      (spt.payout_type === "redemption_premium" ||
        detail.forensics.original_tail_ratio >= 0.3),
    forensics: detail.forensics,
    fan_chart: detail.valuation.simulations[0].fan_chart,
  };
}

function approximateSandboxEval(
  detail: IssuerDetailResponse,
  params: DCMSandboxParams,
): DCMStructureEvaluation {
  const base = buildBaselineEval(detail);
  const spt = detail.slb.spts[0];
  const issueYear = Number(detail.slb.issue_date.slice(0, 4));
  const matYear = Number(detail.slb.maturity_date.slice(0, 4));
  const totalTenor = Math.max(1, matYear - issueYear);
  const origObsYear = Number(spt.target_observation_date.slice(0, 4));

  const stepUp = params.step_up_bps ?? spt.step_up_bps;
  const obsYear = params.observation_year ?? origObsYear;
  const targetVal = params.target_value ?? spt.target_value;
  const callProtected =
    params.remove_call_before_step_up || !detail.forensics.has_call_before_step_up_risk;

  const newTailYears = Math.max(0.25, matYear - obsYear - 0.5);
  const newTailRatio =
    spt.payout_type === "redemption_premium"
      ? 0
      : Math.min(0.9, newTailYears / totalTenor);
  const tailScale =
    spt.payout_type === "redemption_premium"
      ? 1
      : newTailRatio / Math.max(0.08, base.original_tail_ratio || 0.08);
  const bpsScale = stepUp / Math.max(1, spt.step_up_bps);

  const condPv100 = base.conditional_penalty_pv_per_100 * bpsScale * tailScale;
  const condPvM =
    detail.slb.amount_issued_millions !== null
      ? (condPv100 / 100) * detail.slb.amount_issued_millions
      : null;
  const capexM = detail.issuer.estimated_abatement_capex_millions;
  const cfoRatio =
    condPvM !== null && capexM !== null && capexM > 0 ? condPvM / capexM : null;

  const driftShift = params.drift_shift ?? 0;
  const targetDelta =
    spt.direction === "decrease"
      ? (spt.target_value - targetVal) / Math.max(1e-6, Math.abs(spt.target_value))
      : (targetVal - spt.target_value) / Math.max(1e-6, Math.abs(spt.target_value));
  const pMiss = Math.min(
    1,
    Math.max(0, base.p_miss + driftShift * 4 + targetDelta * 0.6),
  );
  const optBps = Math.max(
    0,
    base.option_value_bps *
      bpsScale *
      tailScale *
      (pMiss / Math.max(0.05, base.p_miss || 0.5)),
  );
  const fairZ = detail.valuation.vanilla_interp_z_spread_bps - optBps;

  const cfoPts =
    condPv100 < 0.5 || (cfoRatio !== null && cfoRatio < 0.005)
      ? 5
      : cfoRatio !== null && cfoRatio < 0.02
        ? 15
        : 25;
  const tailPts =
    spt.payout_type === "redemption_premium"
      ? stepUp >= 75
        ? 18
        : 8
      : newTailRatio < 0.15
        ? 5
        : newTailRatio < 0.3
          ? 15
          : 25;
  const callPts = callProtected ? 25 : 0;
  const matPts =
    detail.forensics.checks.find((c) => c.code === "MATERIALITY_AMBITION")
      ?.score ?? 15;
  const cred = Math.round((cfoPts + tailPts + callPts + matPts) * 10) / 10;

  return {
    ...base,
    proposed_step_up_bps: stepUp,
    proposed_observation_date: `${obsYear}${spt.target_observation_date.slice(4)}`,
    proposed_step_up_effective_date: `${Math.min(matYear, obsYear + 1)}${spt.step_up_effective_date.slice(4)}`,
    proposed_target_value: targetVal,
    call_protected: callProtected,
    p_miss: pMiss,
    option_value_bps: optBps,
    fair_issue_z_spread_bps: fairZ,
    conditional_penalty_pv_per_100: condPv100,
    conditional_penalty_pv_millions: condPvM,
    cfo_incentive_ratio: cfoRatio,
    original_tail_ratio: newTailRatio,
    credibility_score: cred,
    passes_icma_credibility:
      cred >= 70 &&
      callProtected &&
      (spt.payout_type === "redemption_premium" || newTailRatio >= 0.3),
  };
}

export function DCMSandboxPanel({
  detail,
  dataMode,
  onEvaluationChange,
  onOptimizationResult,
}: DCMSandboxPanelProps) {
  const spt = detail.slb.spts[0];
  const issueYear = Number(detail.slb.issue_date.slice(0, 4));
  const matYear = Number(detail.slb.maturity_date.slice(0, 4));
  const origObsYear = Number(spt.target_observation_date.slice(0, 4));
  const minObsYear = Math.min(matYear - 1, Math.max(issueYear + 1, 2025));
  const maxObsYear = Math.max(minObsYear, matYear - 1);

  const [stepUpBps, setStepUpBps] = useState<number>(spt.step_up_bps);
  const [obsYear, setObsYear] = useState<number>(origObsYear);
  const [targetValue, setTargetValue] = useState<number>(spt.target_value);
  const [removeCall, setRemoveCall] = useState<boolean>(false);
  const [driftShift, setDriftShift] = useState<number>(0);
  const [volMultiplier, setVolMultiplier] = useState<number>(1.0);

  const [liveEval, setLiveEval] = useState<DCMStructureEvaluation | null>(null);
  const [optResult, setOptResult] = useState<DCMOptimizationResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [optimizing, setOptimizing] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const targetBounds = useMemo(() => {
    const lo = Math.min(spt.baseline_value, spt.target_value) * 0.65;
    const hi = Math.max(spt.baseline_value, spt.target_value) * 1.15;
    const clampedHi = spt.kpi_unit === "%" ? Math.min(100, hi) : hi;
    const step = clampedHi - lo < 2 ? 0.005 : clampedHi - lo < 50 ? 0.5 : 1;
    return { lo: Number(lo.toFixed(3)), hi: Number(clampedHi.toFixed(3)), step };
  }, [spt]);

  const currentParams: DCMSandboxParams = useMemo(
    () => ({
      step_up_bps: stepUpBps,
      observation_year: obsYear,
      target_value: targetValue,
      remove_call_before_step_up: removeCall,
      drift_shift: driftShift,
      vol_multiplier: volMultiplier,
    }),
    [stepUpBps, obsYear, targetValue, removeCall, driftShift, volMultiplier],
  );

  useEffect(() => {
    setStepUpBps(spt.step_up_bps);
    setObsYear(origObsYear);
    setTargetValue(spt.target_value);
    setRemoveCall(false);
    setDriftShift(0);
    setVolMultiplier(1.0);
    setLiveEval(null);
    setOptResult(null);
    setNotice(null);
    onEvaluationChange?.(null);
    onOptimizationResult?.(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [detail.slb.isin]);

  useEffect(() => {
    let active = true;
    const timer = setTimeout(async () => {
      if (dataMode === "live") {
        setLoading(true);
        try {
          const ev = await runDCMSandbox(detail.issuer.issuer_id, currentParams);
          if (!active) return;
          setLiveEval(ev);
          setNotice(null);
          onEvaluationChange?.(ev);
        } catch {
          if (!active) return;
          const approx = approximateSandboxEval(detail, currentParams);
          setLiveEval(approx);
          setNotice("Snapshot Approximation — Start FastAPI for exact 10k MC re-pricing.");
          onEvaluationChange?.(approx);
        } finally {
          if (active) setLoading(false);
        }
      } else {
        const approx = approximateSandboxEval(detail, currentParams);
        setLiveEval(approx);
        setNotice("Snapshot Approximation — Start FastAPI for exact 10k MC re-pricing.");
        onEvaluationChange?.(approx);
      }
    }, 200);

    return () => {
      active = false;
      clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [detail.issuer.issuer_id, dataMode, currentParams]);

  async function handleOptimize() {
    setOptimizing(true);
    try {
      if (dataMode === "live") {
        const res = await optimizeDCMStructure(detail.issuer.issuer_id);
        setOptResult(res);
        setStepUpBps(res.recommended.proposed_step_up_bps);
        setObsYear(Number(res.recommended.proposed_observation_date.slice(0, 4)));
        setTargetValue(res.recommended.proposed_target_value);
        setRemoveCall(res.recommended.call_protected);
        setLiveEval(res.recommended);
        onEvaluationChange?.(res.recommended);
        onOptimizationResult?.(res);
      } else {
        const optObsYear = Math.max(
          minObsYear,
          Math.min(origObsYear, matYear - Math.ceil((matYear - issueYear) * 0.35) - 1),
        );
        const recBps = Math.min(200, Math.max(90, spt.step_up_bps));
        const currentEval = buildBaselineEval(detail);
        const recEval = approximateSandboxEval(detail, {
          step_up_bps: recBps,
          observation_year:
            spt.payout_type === "redemption_premium" ? origObsYear : optObsYear,
          remove_call_before_step_up: true,
        });
        const recs: string[] = [];
        if (detail.forensics.has_call_before_step_up_risk) {
          recs.push("Eliminate pre-step-up call escape hatch.");
        }
        if (optObsYear < origObsYear && spt.payout_type !== "redemption_premium") {
          recs.push(`Shift Target Observation Year from ${origObsYear} to ${optObsYear}.`);
        }
        if (recBps > spt.step_up_bps) {
          recs.push(`Increase step-up from +${spt.step_up_bps} bps to +${recBps} bps.`);
        }
        const syntheticOpt: DCMOptimizationResult = {
          issuer_id: detail.issuer.issuer_id,
          slb_isin: detail.slb.isin,
          current: currentEval,
          recommended: recEval,
          recommendations: recs.length ? recs : ["Structure meets institutional standards."],
        };
        setOptResult(syntheticOpt);
        setStepUpBps(recBps);
        if (spt.payout_type !== "redemption_premium") setObsYear(optObsYear);
        setRemoveCall(true);
        onEvaluationChange?.(recEval);
        onOptimizationResult?.(syntheticOpt);
      }
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Optimization failed.");
    } finally {
      setOptimizing(false);
    }
  }

  function handleReset() {
    setStepUpBps(spt.step_up_bps);
    setObsYear(origObsYear);
    setTargetValue(spt.target_value);
    setRemoveCall(false);
    setDriftShift(0);
    setVolMultiplier(1.0);
    setOptResult(null);
    onOptimizationResult?.(null);
  }

  const ev = liveEval ?? buildBaselineEval(detail);

  return (
    <div className="space-y-4">
      <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-[0_1px_3px_rgba(15,23,42,0.06)]">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-[#13294b]">
              <Sliders className="h-4 w-4 text-blue-600" />
              Sell-Side DCM Structuring Sandbox
            </div>
            <p className="mt-1 text-xs text-slate-600">
              Test step-up sizing, observation timing, and call protection before pitching an issuer&apos;s CFO.
            </p>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleReset}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset
            </button>
            <button
              type="button"
              onClick={handleOptimize}
              disabled={optimizing}
              className="inline-flex items-center gap-1.5 rounded-md bg-[#13294b] px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-[#1b3a66] disabled:opacity-60"
            >
              {optimizing ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Sparkles className="h-3.5 w-3.5 text-emerald-300" />
              )}
              Solve Optimal ICMA Structure
            </button>
          </div>
        </div>

        {notice && (
          <div className="mt-3 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] font-medium text-amber-800">
            {notice}
          </div>
        )}

        {/* Interactive Sliders */}
        <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-slate-700">Coupon Step-Up</span>
              <span className="font-mono-num font-bold text-[#13294b]">
                +{stepUpBps.toFixed(0)} bps
              </span>
            </div>
            <input
              type="range"
              min={10}
              max={200}
              step={5}
              value={stepUpBps}
              onChange={(e) => setStepUpBps(Number(e.target.value))}
              className="mt-2.5 w-full accent-blue-600"
            />
            <div className="mt-1 flex justify-between text-[10px] text-slate-500">
              <span>+10 bps</span>
              <span>Current: +{spt.step_up_bps} bps</span>
              <span>+200 bps</span>
            </div>
          </div>

          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-slate-700">Target Observation Year</span>
              <span className="font-mono-num font-bold text-blue-700">
                {obsYear}
              </span>
            </div>
            <input
              type="range"
              min={minObsYear}
              max={maxObsYear}
              step={1}
              value={obsYear}
              onChange={(e) => setObsYear(Number(e.target.value))}
              className="mt-2.5 w-full accent-blue-600"
            />
            <div className="mt-1 flex justify-between text-[10px] text-slate-500">
              <span>{minObsYear}</span>
              <span>Current: {origObsYear}</span>
              <span>{maxObsYear}</span>
            </div>
          </div>

          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-slate-700">SPT Target ({spt.kpi_unit})</span>
              <span className="font-mono-num font-bold text-amber-700">
                {targetValue}
              </span>
            </div>
            <input
              type="range"
              min={targetBounds.lo}
              max={targetBounds.hi}
              step={targetBounds.step}
              value={targetValue}
              onChange={(e) => setTargetValue(Number(e.target.value))}
              className="mt-2.5 w-full accent-blue-600"
            />
            <div className="mt-1 flex justify-between text-[10px] text-slate-500">
              <span>{targetBounds.lo}</span>
              <span>Current: {spt.target_value}</span>
              <span>{targetBounds.hi}</span>
            </div>
          </div>

          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-slate-700">Annual Emissions Drift Shock</span>
              <span className="font-mono-num font-bold text-indigo-700">
                {driftShift > 0 ? "+" : ""}
                {(driftShift * 100).toFixed(1)}% / yr
              </span>
            </div>
            <input
              type="range"
              min={-0.08}
              max={0.08}
              step={0.005}
              value={driftShift}
              onChange={(e) => setDriftShift(Number(e.target.value))}
              className="mt-2.5 w-full accent-blue-600"
            />
            <div className="mt-1 flex justify-between text-[10px] text-slate-500">
              <span>Faster (-8%)</span>
              <span>Vol {volMultiplier.toFixed(1)}x</span>
              <span>Slower (+8%)</span>
            </div>
          </div>
        </div>

        {/* Call Protection & Volatility Row */}
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-md border border-slate-200 bg-slate-50 p-3">
          <label className="flex cursor-pointer items-center gap-2.5 text-xs font-medium text-slate-800">
            <input
              type="checkbox"
              checked={removeCall}
              onChange={(e) => setRemoveCall(e.target.checked)}
              className="h-4 w-4 rounded accent-[#13294b]"
            />
            <span>
              Eliminate Pre-Step-Up Call Escape Hatch{" "}
              {detail.forensics.has_call_before_step_up_risk && (
                <strong className="text-rose-700">(Currently Vulnerable!)</strong>
              )}
            </span>
          </label>

          <div className="flex items-center gap-2 text-xs">
            <span className="text-slate-600">Vol Multiplier:</span>
            <input
              type="range"
              min={0.5}
              max={2.5}
              step={0.1}
              value={volMultiplier}
              onChange={(e) => setVolMultiplier(Number(e.target.value))}
              className="w-24 accent-blue-600"
            />
            <span className="font-mono-num font-semibold text-slate-800">
              {volMultiplier.toFixed(1)}x
            </span>
          </div>
        </div>

        {/* Live Structuring Readout */}
        <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="text-[10px] font-semibold uppercase text-slate-500">
              Credibility Score
            </div>
            <div className="mt-1 flex items-center gap-2">
              <span className="font-mono-num text-lg font-bold text-slate-900">
                {ev.credibility_score.toFixed(1)}
              </span>
              {loading && <Loader2 className="h-3.5 w-3.5 animate-spin text-blue-600" />}
            </div>
          </div>

          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="text-[10px] font-semibold uppercase text-slate-500">
              ICMA Institutional Gate
            </div>
            <div className="mt-1 flex items-center gap-1.5 text-xs font-bold">
              {ev.passes_icma_credibility ? (
                <span className="inline-flex items-center gap-1 text-emerald-700">
                  <CheckCircle2 className="h-4 w-4" />
                  PASSES
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 text-rose-700">
                  <XCircle className="h-4 w-4" />
                  FAILS
                </span>
              )}
            </div>
          </div>

          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="text-[10px] font-semibold uppercase text-slate-500">
              Fair Issue Z-Spread
            </div>
            <div className="mt-1 font-mono-num text-lg font-bold text-indigo-700">
              {formatBps(ev.fair_issue_z_spread_bps)}
            </div>
          </div>

          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="text-[10px] font-semibold uppercase text-slate-500">
              CFO CapEx Bite
            </div>
            <div className="mt-1 font-mono-num text-lg font-bold text-amber-700">
              {formatRatioPct(ev.cfo_incentive_ratio)}
            </div>
          </div>
        </div>
      </div>

      {/* Optimization Recommendations Banner */}
      {optResult && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h4 className="text-xs font-bold uppercase tracking-wider text-emerald-900">
              DCM Pitchbook Restructuring Blueprint
            </h4>
            <span className="font-mono-num text-xs text-emerald-800">
              Credibility {optResult.current.credibility_score.toFixed(1)} &rarr;{" "}
              <strong>{optResult.recommended.credibility_score.toFixed(1)}</strong> ·
              Option {formatBps(optResult.current.option_value_bps)} &rarr;{" "}
              <strong>{formatBps(optResult.recommended.option_value_bps)}</strong>
            </span>
          </div>
          <ul className="mt-2 space-y-1 text-xs text-slate-800">
            {optResult.recommendations.map((rec, idx) => (
              <li key={idx} className="flex items-start gap-2">
                <span className="font-bold text-emerald-700">&bull;</span>
                <span>{rec}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
