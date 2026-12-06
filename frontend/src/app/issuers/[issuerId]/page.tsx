"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import {
  ArrowLeft,
  BookOpen,
  History,
  Printer,
  ShieldCheck,
  Sliders,
  TrendingUp,
} from "lucide-react";
import { CitationDrawer } from "@/components/CitationDrawer";
import { DCMSandboxPanel } from "@/components/DCMSandboxPanel";
import { ForensicsPanel } from "@/components/ForensicsPanel";
import { IssuerTearSheetPrint } from "@/components/IssuerTearSheetPrint";
import { MonteCarloFanChart } from "@/components/MonteCarloFanChart";
import { TopBar } from "@/components/TopBar";
import { VanillaCurveChart } from "@/components/VanillaCurveChart";
import { type DataMode, loadIssuerWorkbenchData } from "@/lib/api";
import {
  QUADRANT_META,
  SIGNAL_META,
  formatBps,
  formatSignedBps,
} from "@/lib/format";
import type {
  CurveResponse,
  DCMOptimizationResult,
  DCMStructureEvaluation,
  IssuerDetailResponse,
} from "@/types/greenYield";

const ISSUER_TICKERS = [
  "ENEL",
  "SKHYNIX",
  "NWD",
  "ULTRATECH",
  "SUZANO",
  "HOLCIM",
  "CHANEL",
  "TESCO",
  "JBS",
  "TEVA",
];

export default function IssuerWorkbenchPage() {
  const params = useParams<{ issuerId: string }>();
  const router = useRouter();
  const issuerId = (params?.issuerId ?? "ENEL").toUpperCase();

  const [curves, setCurves] = useState<CurveResponse[]>([]);
  const [detail, setDetail] = useState<IssuerDetailResponse | null>(null);
  const [dataMode, setDataMode] = useState<DataMode>("snapshot");
  const [error, setError] = useState<string | null>(null);

  const [lens, setLens] = useState<"buyside" | "sellside">("buyside");
  const [backtestMode, setBacktestMode] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [sandboxEval, setSandboxEval] =
    useState<DCMStructureEvaluation | null>(null);
  const [optResult, setOptResult] = useState<DCMOptimizationResult | null>(
    null,
  );

  useEffect(() => {
    let active = true;
    setError(null);
    setBacktestMode(false);
    setSandboxEval(null);
    setOptResult(null);
    loadIssuerWorkbenchData(issuerId)
      .then((res) => {
        if (!active) return;
        setCurves(res.curves);
        setDetail(res.detail);
        setDataMode(res.dataMode);
      })
      .catch((err: unknown) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load issuer.");
      });
    return () => {
      active = false;
    };
  }, [issuerId]);

  const citationCount =
    detail?.slb.spts.reduce((acc, s) => acc + s.citations.length, 0) ?? 0;

  return (
    <div className="min-h-screen bg-[#f3f5f9]">
      <TopBar
        curves={curves}
        dataMode={dataMode}
        activeIssuerId={detail?.issuer.issuer_id ?? issuerId}
      />

      <main className="no-print mx-auto max-w-[1440px] space-y-5 px-4 py-5 sm:px-6">
        {/* Breadcrumb + Quick Issuer Switcher */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#13294b] transition hover:text-blue-700"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Portfolio Summary
          </Link>

          <div className="flex flex-wrap items-center gap-1">
            {ISSUER_TICKERS.map((tk) => (
              <button
                key={tk}
                type="button"
                onClick={() => router.push(`/issuers/${tk}`)}
                className={`rounded-md px-2.5 py-1 font-mono-num text-[11px] font-semibold transition ${
                  tk === issuerId
                    ? "bg-[#13294b] text-white shadow-xs"
                    : "border border-slate-200 bg-white text-slate-700 hover:border-slate-300 hover:bg-slate-50"
                }`}
              >
                {tk}
              </button>
            ))}
          </div>
        </div>

        {error && (
          <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
            {error}
          </div>
        )}

        {detail && (
          <>
            {/* Issuer Header Banner */}
            <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-[0_1px_3px_rgba(15,23,42,0.06)]">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h1 className="text-xl font-bold text-slate-900 sm:text-2xl">
                      {detail.issuer.issuer_name}
                    </h1>
                    <span className="rounded border border-slate-200 bg-slate-100 px-2 py-0.5 font-mono-num text-xs font-semibold text-slate-800">
                      {detail.issuer.credit_rating}
                    </span>
                    <span
                      className={`rounded border px-2 py-0.5 text-[11px] font-semibold ${
                        SIGNAL_META[detail.valuation.relative_value_signal]
                          .className
                      }`}
                    >
                      {SIGNAL_META[detail.valuation.relative_value_signal].label}
                    </span>
                    {detail.issuer.sbti_aligned && (
                      <span className="rounded border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-800">
                        SBTi Validated
                      </span>
                    )}
                  </div>

                  <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 font-mono-num text-xs text-slate-500">
                    <span>{detail.slb.isin}</span>
                    <span>&bull;</span>
                    <span>
                      {detail.slb.currency}{" "}
                      {detail.slb.amount_issued_millions
                        ? `${detail.slb.amount_issued_millions}M`
                        : ""}
                    </span>
                    <span>&bull;</span>
                    <span>{(detail.slb.coupon_rate * 100).toFixed(3)}% Coupon</span>
                    <span>&bull;</span>
                    <span>Due {detail.slb.maturity_date}</span>
                    <span>&bull;</span>
                    <span>
                      {detail.issuer.region} ({detail.issuer.country}) ·{" "}
                      {detail.issuer.sector}
                    </span>
                  </div>
                  <p className="mt-2 max-w-3xl text-xs text-slate-600">
                    {detail.issuer.notes}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setDrawerOpen(true)}
                    className="inline-flex items-center gap-1.5 rounded-md border border-blue-200 bg-blue-50 px-3 py-2 text-xs font-semibold text-blue-800 transition hover:bg-blue-100"
                  >
                    <BookOpen className="h-3.5 w-3.5" />
                    Prospectus Citations ({citationCount})
                  </button>

                  <button
                    type="button"
                    onClick={() => window.print()}
                    className="inline-flex items-center gap-1.5 rounded-md bg-[#13294b] px-3 py-2 text-xs font-semibold text-white transition hover:bg-[#1b3a66]"
                  >
                    <Printer className="h-3.5 w-3.5" />
                    Export 1-Page IB Tear-Sheet
                  </button>
                </div>
              </div>

              {/* Dual-Lens Toggle */}
              <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 pt-4">
                <div className="inline-flex rounded-md border border-slate-200 bg-slate-100 p-1">
                  <button
                    type="button"
                    onClick={() => setLens("buyside")}
                    className={`inline-flex items-center gap-1.5 rounded px-3.5 py-1.5 text-xs font-semibold transition ${
                      lens === "buyside"
                        ? "bg-[#13294b] text-white shadow-xs"
                        : "text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    <TrendingUp className="h-3.5 w-3.5" />
                    Buy-Side Credit Lens
                  </button>
                  <button
                    type="button"
                    onClick={() => setLens("sellside")}
                    className={`inline-flex items-center gap-1.5 rounded px-3.5 py-1.5 text-xs font-semibold transition ${
                      lens === "sellside"
                        ? "bg-[#13294b] text-white shadow-xs"
                        : "text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    <Sliders className="h-3.5 w-3.5" />
                    Sell-Side DCM Structuring Sandbox
                  </button>
                </div>

                {detail.backtest && lens === "buyside" && (
                  <button
                    type="button"
                    onClick={() => setBacktestMode((prev) => !prev)}
                    className={`inline-flex items-center gap-1.5 rounded-md border px-3 py-1.5 text-xs font-semibold transition ${
                      backtestMode
                        ? "border-amber-300 bg-amber-50 text-amber-900"
                        : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                    }`}
                  >
                    <History className="h-3.5 w-3.5" />
                    {backtestMode
                      ? `Viewing Out-of-Sample Backtest (Cutoff ${detail.backtest.as_of_year})`
                      : `Run Out-of-Sample Backtest (as of ${detail.backtest.as_of_year})`}
                  </button>
                )}
              </div>
            </section>

            {/* BUY-SIDE CREDIT LENS */}
            {lens === "buyside" && (
              <>
                <section className="grid grid-cols-2 gap-3 lg:grid-cols-5">
                  <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-xs">
                    <div className="text-[11px] font-medium text-slate-500">
                      SLB Market Z-Spread
                    </div>
                    <div className="mt-1 font-mono-num text-xl font-bold text-slate-900">
                      {formatBps(detail.valuation.market_slb_z_spread_bps)}
                    </div>
                    <div className="mt-1 font-mono-num text-[11px] text-slate-500">
                      Clean {detail.quote.clean_price.toFixed(2)} · YTM{" "}
                      {(detail.greenium.slb_ytm * 100).toFixed(2)}%
                    </div>
                  </div>

                  <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-xs">
                    <div className="text-[11px] font-medium text-slate-500">
                      Issuer Vanilla Curve Z
                    </div>
                    <div className="mt-1 font-mono-num text-xl font-bold text-blue-700">
                      {formatBps(detail.valuation.vanilla_interp_z_spread_bps)}
                    </div>
                    <div className="mt-1 font-mono-num text-[11px] text-slate-500">
                      Raw Greenium{" "}
                      {formatSignedBps(detail.valuation.raw_greenium_z_spread_bps)}
                    </div>
                  </div>

                  <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-xs">
                    <div className="text-[11px] font-medium text-slate-500">
                      Embedded Option Value
                    </div>
                    <div className="mt-1 font-mono-num text-xl font-bold text-indigo-700">
                      {formatBps(detail.valuation.option_value_bps, 2)}
                    </div>
                    <div className="mt-1 font-mono-num text-[11px] text-slate-500">
                      Fair Base Z:{" "}
                      {formatBps(detail.valuation.fair_slb_z_spread_bps)}
                    </div>
                  </div>

                  <div className="rounded-lg border border-slate-200 bg-white p-3.5 shadow-xs">
                    <div className="text-[11px] font-medium text-slate-500">
                      Option-Adjusted Mispricing
                    </div>
                    <div
                      className={`mt-1 font-mono-num text-xl font-bold ${
                        detail.valuation.option_adjusted_mispricing_bps >= 3
                          ? "text-emerald-700"
                          : detail.valuation.option_adjusted_mispricing_bps <= -3
                            ? "text-rose-700"
                            : "text-slate-700"
                      }`}
                    >
                      {formatSignedBps(
                        detail.valuation.option_adjusted_mispricing_bps,
                        2,
                      )}
                    </div>
                    <div className="mt-1 text-[11px] text-slate-500">
                      Market Z &minus; Fair Z
                    </div>
                  </div>

                  <div className="col-span-2 rounded-lg border border-slate-200 bg-white p-3.5 shadow-xs lg:col-span-1">
                    <div className="flex items-center justify-between text-[11px] font-medium text-slate-500">
                      <span>Economic Credibility</span>
                      <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                    </div>
                    <div className="mt-1 font-mono-num text-xl font-bold text-slate-900">
                      {detail.forensics.credibility_score.toFixed(1)}{" "}
                      <span className="text-xs font-normal text-slate-500">
                        / 100
                      </span>
                    </div>
                    <div
                      className={`mt-1 text-[11px] font-semibold ${
                        QUADRANT_META[detail.forensics.quadrant].textClass
                      }`}
                    >
                      {QUADRANT_META[detail.forensics.quadrant].label}
                    </div>
                  </div>
                </section>

                {backtestMode && detail.backtest && (
                  <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <strong>
                        Out-of-Sample Validation (Model frozen at{" "}
                        {detail.backtest.as_of_year} — zero future look-ahead)
                      </strong>
                      <span className="font-mono-num font-bold">
                        Pre-Observation P(Miss):{" "}
                        {(detail.backtest.out_of_sample_p_miss * 100).toFixed(1)}%
                        {" · "}Realized {detail.backtest.target_year}:{" "}
                        {detail.backtest.actual_outcome_value} (
                        {detail.backtest.actual_missed
                          ? "MISSED -> STEP-UP TRIGGERED"
                          : "ACHIEVED"}
                        )
                      </span>
                    </div>
                  </div>
                )}

                <section className="grid grid-cols-1 gap-5 lg:grid-cols-2">
                  <VanillaCurveChart
                    greenium={detail.greenium}
                    valuation={detail.valuation}
                  />

                  {(() => {
                    const activeSim =
                      backtestMode && detail.backtest
                        ? detail.backtest.simulation
                        : detail.valuation.simulations[0];
                    return (
                      <MonteCarloFanChart
                        fanChart={activeSim.fan_chart}
                        targetValue={activeSim.target_value}
                        targetYear={activeSim.target_year}
                        kpiName={activeSim.kpi_name}
                        kpiUnit={activeSim.kpi_unit}
                        direction={activeSim.direction}
                        pMiss={activeSim.p_miss}
                        actualOutcome={
                          backtestMode && detail.backtest
                            ? {
                                year: detail.backtest.target_year,
                                value: detail.backtest.actual_outcome_value,
                                missed: detail.backtest.actual_missed,
                              }
                            : null
                        }
                        subtitle={
                          backtestMode && detail.backtest
                            ? `Out-of-Sample Cone from ${detail.backtest.as_of_year} vs. Realized ${detail.backtest.target_year} Outcome`
                            : undefined
                        }
                      />
                    );
                  })()}
                </section>

                <ForensicsPanel
                  forensics={detail.forensics}
                  currency={detail.slb.currency}
                  amountIssuedMillions={detail.slb.amount_issued_millions}
                />
              </>
            )}

            {/* SELL-SIDE DCM STRUCTURING SANDBOX */}
            {lens === "sellside" && (
              <section className="grid grid-cols-1 gap-5 lg:grid-cols-12">
                <div className="lg:col-span-7">
                  <DCMSandboxPanel
                    detail={detail}
                    dataMode={dataMode}
                    onEvaluationChange={setSandboxEval}
                    onOptimizationResult={setOptResult}
                  />
                </div>

                <div className="space-y-4 lg:col-span-5">
                  {(() => {
                    const activeFan =
                      sandboxEval?.fan_chart ??
                      detail.valuation.simulations[0].fan_chart;
                    const simMeta = detail.valuation.simulations[0];
                    const obsYear = sandboxEval
                      ? Number(sandboxEval.proposed_observation_date.slice(0, 4))
                      : simMeta.target_year;
                    const targetVal =
                      sandboxEval?.proposed_target_value ?? simMeta.target_value;
                    const pMiss = sandboxEval?.p_miss ?? simMeta.p_miss;

                    return (
                      <MonteCarloFanChart
                        fanChart={activeFan}
                        targetValue={targetVal}
                        targetYear={obsYear}
                        kpiName={simMeta.kpi_name}
                        kpiUnit={simMeta.kpi_unit}
                        direction={simMeta.direction}
                        pMiss={pMiss}
                        subtitle={`Live Sandbox Cone · Target ${targetVal} by ${obsYear}`}
                      />
                    );
                  })()}

                  <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-[0_1px_3px_rgba(15,23,42,0.06)]">
                    <h3 className="text-xs font-bold uppercase tracking-wider text-slate-600">
                      Live DCM Term-Sheet Impact
                    </h3>
                    <div className="mt-3 space-y-2 text-xs">
                      <div className="flex justify-between">
                        <span className="text-slate-600">Embedded Option Value</span>
                        <span className="font-mono-num font-bold text-indigo-700">
                          {formatBps(
                            sandboxEval?.option_value_bps ??
                              detail.valuation.option_value_bps,
                            2,
                          )}
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-600">Penalty Tail Ratio</span>
                        <span className="font-mono-num font-bold text-blue-700">
                          {(
                            (sandboxEval?.original_tail_ratio ??
                              detail.forensics.original_tail_ratio) * 100
                          ).toFixed(1)}
                          %
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-600">
                          Call-Before-Step-Up Protection
                        </span>
                        <span
                          className={`font-bold ${
                            (sandboxEval?.call_protected ??
                            !detail.forensics.has_call_before_step_up_risk)
                              ? "text-emerald-700"
                              : "text-rose-700"
                          }`}
                        >
                          {(sandboxEval?.call_protected ??
                          !detail.forensics.has_call_before_step_up_risk)
                            ? "Protected"
                            : "Vulnerable"}
                        </span>
                      </div>
                    </div>
                  </div>
                </div>
              </section>
            )}
          </>
        )}
      </main>

      {detail && (
        <>
          <CitationDrawer
            open={drawerOpen}
            onClose={() => setDrawerOpen(false)}
            issuerName={detail.issuer.issuer_name}
            slbIsin={detail.slb.isin}
            spts={detail.slb.spts}
          />
          <IssuerTearSheetPrint detail={detail} optimization={optResult} />
        </>
      )}
    </div>
  );
}
