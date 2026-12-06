"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertOctagon,
  ArrowUpRight,
  RotateCcw,
  Search,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import { PortfolioSummaryWidgets } from "@/components/PortfolioSummaryWidgets";
import { QuadrantChart } from "@/components/QuadrantChart";
import { TopBar } from "@/components/TopBar";
import { UniverseTable } from "@/components/UniverseTable";
import { type DataMode, loadCommandCenterData } from "@/lib/api";
import { QUADRANT_META, formatBps, formatSignedBps } from "@/lib/format";
import type {
  CurveResponse,
  QuadrantCategory,
  UniverseResponse,
} from "@/types/greenYield";

const REGION_OPTIONS = ["All", "APAC", "Europe", "Americas"] as const;
const CURRENCY_OPTIONS = ["All", "USD", "EUR"] as const;
const QUADRANT_FILTERS: Array<"All" | QuadrantCategory> = [
  "All",
  "credible_alpha",
  "cheap_with_loopholes",
  "credible_rich",
  "overpriced_greenwash",
];

export default function CommandCenterPage() {
  const router = useRouter();
  const [curves, setCurves] = useState<CurveResponse[]>([]);
  const [universe, setUniverse] = useState<UniverseResponse | null>(null);
  const [dataMode, setDataMode] = useState<DataMode>("snapshot");
  const [error, setError] = useState<string | null>(null);

  const [region, setRegion] = useState<(typeof REGION_OPTIONS)[number]>("All");
  const [currency, setCurrency] =
    useState<(typeof CURRENCY_OPTIONS)[number]>("All");
  const [sector, setSector] = useState<string>("All");
  const [quadrant, setQuadrant] = useState<"All" | QuadrantCategory>("All");
  const [minCredibility, setMinCredibility] = useState<number>(0);
  const [minStepUp, setMinStepUp] = useState<number>(0);
  const [onlyFlagged, setOnlyFlagged] = useState<boolean>(false);
  const [search, setSearch] = useState("");

  useEffect(() => {
    let active = true;
    loadCommandCenterData()
      .then((res) => {
        if (!active) return;
        setCurves(res.curves);
        setUniverse(res.universe);
        setDataMode(res.dataMode);
      })
      .catch((err: unknown) => {
        if (!active) return;
        setError(
          err instanceof Error ? err.message : "Failed to load universe data.",
        );
      });
    return () => {
      active = false;
    };
  }, []);

  const sectorOptions = useMemo(() => {
    const set = new Set((universe?.issuers ?? []).map((i) => i.sector));
    return ["All", ...Array.from(set).sort()];
  }, [universe]);

  const filteredIssuers = useMemo(() => {
    if (!universe) return [];
    const q = search.trim().toLowerCase();
    return universe.issuers.filter((item) => {
      if (region !== "All" && item.region !== region) return false;
      if (currency !== "All" && item.currency !== currency) return false;
      if (sector !== "All" && item.sector !== sector) return false;
      if (quadrant !== "All" && item.quadrant !== quadrant) return false;
      if (item.credibility_score < minCredibility) return false;
      if (item.step_up_bps < minStepUp) return false;
      if (onlyFlagged && item.red_flags.length === 0) return false;
      if (
        q &&
        !item.issuer_id.toLowerCase().includes(q) &&
        !item.issuer_name.toLowerCase().includes(q) &&
        !item.slb_isin.toLowerCase().includes(q) &&
        !item.sector.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [
    universe,
    region,
    currency,
    sector,
    quadrant,
    minCredibility,
    minStepUp,
    onlyFlagged,
    search,
  ]);

  const kpis = useMemo(() => {
    const list = filteredIssuers;
    const alpha = list
      .filter((i) => i.quadrant === "credible_alpha")
      .sort(
        (a, b) =>
          b.option_adjusted_mispricing_bps - a.option_adjusted_mispricing_bps,
      );
    const flagged = list.filter((i) => i.red_flags.length > 0);
    const avgOpt =
      list.length > 0
        ? list.reduce((acc, i) => acc + i.option_value_bps, 0) / list.length
        : 0;
    const avgRawGrn =
      list.length > 0
        ? list.reduce((acc, i) => acc + i.raw_greenium_z_spread_bps, 0) /
          list.length
        : 0;
    return {
      total: list.length,
      universeTotal: universe?.total_issuers ?? 0,
      alphaCount: alpha.length,
      topAlpha: alpha[0] ?? null,
      flaggedCount: flagged.length,
      avgOpt,
      avgRawGrn,
    };
  }, [filteredIssuers, universe]);

  function openIssuer(issuerId: string) {
    router.push(`/issuers/${issuerId}`);
  }

  function resetFilters() {
    setRegion("All");
    setCurrency("All");
    setSector("All");
    setQuadrant("All");
    setMinCredibility(0);
    setMinStepUp(0);
    setOnlyFlagged(false);
    setSearch("");
  }

  return (
    <div className="min-h-screen bg-[#f3f5f9]">
      <TopBar curves={curves} dataMode={dataMode} />

      <main className="mx-auto max-w-[1440px] space-y-4 px-4 py-5 sm:px-6">
        {error && (
          <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
            {error}
          </div>
        )}

        {/* Row 1: Corporate BI Multi-Filter & Range Ribbon */}
        <section className="rounded-lg border border-slate-200 bg-white p-4 shadow-[0_1px_3px_rgba(15,23,42,0.06)]">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            <div>
              <label className="block text-[11px] font-semibold text-slate-600">
                Region
              </label>
              <select
                value={region}
                onChange={(e) =>
                  setRegion(e.target.value as (typeof REGION_OPTIONS)[number])
                }
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800 outline-none focus:border-blue-600"
              >
                {REGION_OPTIONS.map((opt) => (
                  <option key={opt} value={opt}>
                    {opt}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-600">
                Currency
              </label>
              <select
                value={currency}
                onChange={(e) =>
                  setCurrency(
                    e.target.value as (typeof CURRENCY_OPTIONS)[number],
                  )
                }
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800 outline-none focus:border-blue-600"
              >
                {CURRENCY_OPTIONS.map((opt) => (
                  <option key={opt} value={opt}>
                    {opt}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-600">
                Sector
              </label>
              <select
                value={sector}
                onChange={(e) => setSector(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800 outline-none focus:border-blue-600"
              >
                {sectorOptions.map((opt) => (
                  <option key={opt} value={opt}>
                    {opt}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-600">
                Quadrant
              </label>
              <select
                value={quadrant}
                onChange={(e) =>
                  setQuadrant(e.target.value as "All" | QuadrantCategory)
                }
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800 outline-none focus:border-blue-600"
              >
                {QUADRANT_FILTERS.map((q) => (
                  <option key={q} value={q}>
                    {q === "All" ? "All Quadrants" : QUADRANT_META[q].label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-600">
                Flag Filter
              </label>
              <select
                value={onlyFlagged ? "flagged" : "all"}
                onChange={(e) => setOnlyFlagged(e.target.value === "flagged")}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800 outline-none focus:border-blue-600"
              >
                <option value="all">All Issuers</option>
                <option value="flagged">Red Flags Only</option>
              </select>
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-600">
                Quick Search
              </label>
              <div className="relative mt-1">
                <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
                <input
                  type="text"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Ticker, ISIN..."
                  className="w-full rounded-md border border-slate-300 bg-white py-1.5 pl-8 pr-2.5 text-xs text-slate-800 placeholder:text-slate-400 outline-none focus:border-blue-600"
                />
              </div>
            </div>
          </div>

          {/* Mini Range Filter Cards (Corporate BI Style) */}
          <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3 lg:grid-cols-12">
            <div className="overflow-hidden rounded-md border border-slate-200 bg-slate-50 lg:col-span-4">
              <div className="flex items-center justify-between bg-[#13294b] px-3 py-1 text-[11px] font-semibold text-white">
                <span>Min Credibility Score</span>
                <span className="font-mono-num">{minCredibility} – 100</span>
              </div>
              <div className="px-3 py-2">
                <input
                  type="range"
                  min={0}
                  max={90}
                  step={5}
                  value={minCredibility}
                  onChange={(e) => setMinCredibility(Number(e.target.value))}
                  className="w-full accent-[#13294b]"
                />
              </div>
            </div>

            <div className="overflow-hidden rounded-md border border-slate-200 bg-slate-50 lg:col-span-4">
              <div className="flex items-center justify-between bg-[#13294b] px-3 py-1 text-[11px] font-semibold text-white">
                <span>Min Step-Up Penalty (bps)</span>
                <span className="font-mono-num">+{minStepUp} bps</span>
              </div>
              <div className="px-3 py-2">
                <input
                  type="range"
                  min={0}
                  max={75}
                  step={25}
                  value={minStepUp}
                  onChange={(e) => setMinStepUp(Number(e.target.value))}
                  className="w-full accent-[#13294b]"
                />
              </div>
            </div>

            <div className="flex items-center justify-between rounded-md border border-slate-200 bg-slate-50 px-3 py-2 lg:col-span-4">
              <div className="text-xs text-slate-600">
                Showing{" "}
                <strong className="font-mono-num text-slate-900">
                  {kpis.total}
                </strong>{" "}
                of{" "}
                <strong className="font-mono-num text-slate-900">
                  {kpis.universeTotal}
                </strong>{" "}
                SLBs
              </div>
              <button
                type="button"
                onClick={resetFilters}
                className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 transition hover:bg-slate-100"
              >
                <RotateCcw className="h-3 w-3" />
                Reset Filters
              </button>
            </div>
          </div>
        </section>

        {/* Row 2: Executive KPI Cards */}
        <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <div className="rounded-lg border border-slate-200 border-t-4 border-t-[#13294b] bg-white p-4 shadow-[0_1px_3px_rgba(15,23,42,0.06)]">
            <div className="flex items-center justify-between text-xs font-medium text-slate-500">
              <span>Active Universe</span>
              <Sparkles className="h-4 w-4 text-blue-600" />
            </div>
            <div className="mt-1.5 flex items-baseline gap-2">
              <span className="font-mono-num text-2xl font-bold text-slate-900">
                {kpis.total}
              </span>
              <span className="text-xs text-slate-500">
                Global &amp; APAC SLBs
              </span>
            </div>
            <div className="mt-1.5 text-[11px] text-slate-500">
              Matched across 30 total USD/EUR bonds
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 border-t-4 border-t-emerald-600 bg-white p-4 shadow-[0_1px_3px_rgba(15,23,42,0.06)]">
            <div className="flex items-center justify-between text-xs font-medium text-slate-500">
              <span>Credible Alpha Picks</span>
              <TrendingUp className="h-4 w-4 text-emerald-600" />
            </div>
            <div className="mt-1.5 flex items-baseline gap-2">
              <span className="font-mono-num text-2xl font-bold text-emerald-700">
                {kpis.alphaCount}
              </span>
              <span className="text-xs text-slate-500">
                in Buy Quadrant
              </span>
            </div>
            {kpis.topAlpha ? (
              <button
                type="button"
                onClick={() => openIssuer(kpis.topAlpha!.issuer_id)}
                className="mt-1.5 inline-flex items-center gap-1 text-xs font-semibold text-emerald-700 hover:underline"
              >
                Top: {kpis.topAlpha.issuer_id} (
                {formatSignedBps(kpis.topAlpha.option_adjusted_mispricing_bps)})
                <ArrowUpRight className="h-3.5 w-3.5" />
              </button>
            ) : (
              <div className="mt-1.5 text-[11px] text-slate-400">
                None matching filter
              </div>
            )}
          </div>

          <div className="rounded-lg border border-slate-200 border-t-4 border-t-rose-600 bg-white p-4 shadow-[0_1px_3px_rgba(15,23,42,0.06)]">
            <div className="flex items-center justify-between text-xs font-medium text-slate-500">
              <span>Structural Loophole Alerts</span>
              <AlertOctagon className="h-4 w-4 text-rose-600" />
            </div>
            <div className="mt-1.5 flex items-baseline gap-2">
              <span className="font-mono-num text-2xl font-bold text-rose-700">
                {kpis.flaggedCount}
              </span>
              <span className="text-xs text-slate-500">
                carry &ge;1 Red Flag
              </span>
            </div>
            <div className="mt-1.5 text-[11px] text-slate-500">
              CFO CapEx arbitrage, short tails, call traps
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 border-t-4 border-t-blue-600 bg-white p-4 shadow-[0_1px_3px_rgba(15,23,42,0.06)]">
            <div className="flex items-center justify-between text-xs font-medium text-slate-500">
              <span>Avg Option Val vs. Greenium</span>
              <span className="rounded bg-blue-50 px-1.5 py-0.5 text-[10px] font-semibold text-blue-700">
                10k MC
              </span>
            </div>
            <div className="mt-1.5 flex items-baseline gap-2">
              <span className="font-mono-num text-2xl font-bold text-blue-700">
                {formatBps(kpis.avgOpt, 1)}
              </span>
              <span className="text-xs text-slate-500">
                vs. {formatSignedBps(kpis.avgRawGrn, 1)} raw
              </span>
            </div>
            <div className="mt-1.5 text-[11px] text-slate-500">
              Hidden optionality drives net alpha
            </div>
          </div>
        </section>

        {/* Row 3: Corporate BI Summary Row (Inline Data-Bar Table + Sector Bar + Donut) */}
        <PortfolioSummaryWidgets
          issuers={filteredIssuers}
          onSelectIssuer={openIssuer}
        />

        {/* Row 4: 2x2 Quadrant Map + Interpretation Panel */}
        <section className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-[0_1px_3px_rgba(15,23,42,0.06)] lg:col-span-8">
            <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">
                  2&times;2 Option-Adjusted Mispricing vs. Economic Credibility
                </h2>
                <p className="text-xs text-slate-500">
                  Bubble size reflects step-up magnitude (25 vs. 75 bps). Click any node to launch the Issuer Workbench.
                </p>
              </div>
              <span className="font-mono-num text-xs font-medium text-slate-500">
                {filteredIssuers.length} / {kpis.universeTotal} shown
              </span>
            </div>
            <QuadrantChart
              issuers={filteredIssuers}
              onSelectIssuer={openIssuer}
            />
          </div>

          <aside className="flex flex-col justify-between gap-3 rounded-lg border border-slate-200 bg-white p-4 shadow-[0_1px_3px_rgba(15,23,42,0.06)] lg:col-span-4">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                Quadrant Decision Framework
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                Click any quadrant card to isolate those issuers across all charts.
              </p>

              <div className="mt-3 space-y-2">
                {(
                  [
                    "credible_alpha",
                    "cheap_with_loopholes",
                    "credible_rich",
                    "overpriced_greenwash",
                  ] as QuadrantCategory[]
                ).map((qKey) => {
                  const meta = QUADRANT_META[qKey];
                  const count = filteredIssuers.filter(
                    (i) => i.quadrant === qKey,
                  ).length;
                  return (
                    <button
                      key={qKey}
                      type="button"
                      onClick={() =>
                        setQuadrant((prev) => (prev === qKey ? "All" : qKey))
                      }
                      className={`w-full rounded-md border p-2.5 text-left transition ${
                        quadrant === qKey
                          ? `${meta.borderClass} ${meta.bgClass}`
                          : "border-slate-200 bg-slate-50 hover:border-slate-300"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span
                          className={`text-xs font-bold ${meta.textClass}`}
                        >
                          {meta.label}
                        </span>
                        <span className="font-mono-num text-xs font-semibold text-slate-700">
                          {count}
                        </span>
                      </div>
                      <p className="mt-0.5 text-[11px] leading-relaxed text-slate-600">
                        {meta.description}
                      </p>
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-[11px] text-slate-600">
              <strong className="text-slate-900">Data Provenance:</strong> Curves
              from FRED (USD) &amp; ECB (EUR). Seed bond prices are calibrated
              benchmarks (<code className="text-slate-800">is_indicative=true</code>).
            </div>
          </aside>
        </section>

        {/* Row 5: Full-Width Navy-Header Screener */}
        <section className="space-y-2">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">
              SLB Portfolio Screener &amp; Relative-Value Signals
            </h2>
            <span className="text-xs text-slate-500">
              Click column headers to sort · Click any row to open Dual-Lens Workbench
            </span>
          </div>
          <UniverseTable
            issuers={filteredIssuers}
            onSelectIssuer={openIssuer}
          />
        </section>
      </main>
    </div>
  );
}
