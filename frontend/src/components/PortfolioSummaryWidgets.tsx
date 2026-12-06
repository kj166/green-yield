"use client";

import { useMemo } from "react";
import type * as echarts from "echarts";
import { EChartBox } from "@/components/EChartBox";
import { QUADRANT_META, formatSignedBps } from "@/lib/format";
import type { QuadrantCategory, UniverseIssuerSummary } from "@/types/greenYield";

interface PortfolioSummaryWidgetsProps {
  issuers: UniverseIssuerSummary[];
  onSelectIssuer: (issuerId: string) => void;
}

const QUADRANT_ORDER: QuadrantCategory[] = [
  "credible_alpha",
  "cheap_with_loopholes",
  "credible_rich",
  "overpriced_greenwash",
];

export function PortfolioSummaryWidgets({
  issuers,
  onSelectIssuer,
}: PortfolioSummaryWidgetsProps) {
  const maxOptionVal = useMemo(
    () => Math.max(1, ...issuers.map((i) => i.option_value_bps)),
    [issuers],
  );

  const sortedByOption = useMemo(
    () =>
      [...issuers]
        .sort((a, b) => b.option_value_bps - a.option_value_bps)
        .slice(0, 7),
    [issuers],
  );

  const totals = useMemo(() => {
    if (issuers.length === 0) {
      return { avgOpt: 0, avgMispricing: 0, avgCred: 0 };
    }
    const n = issuers.length;
    return {
      avgOpt: issuers.reduce((a, b) => a + b.option_value_bps, 0) / n,
      avgMispricing:
        issuers.reduce((a, b) => a + b.option_adjusted_mispricing_bps, 0) / n,
      avgCred: issuers.reduce((a, b) => a + b.credibility_score, 0) / n,
    };
  }, [issuers]);

  // Bar Chart: Average Option-Adjusted Mispricing by Sector
  const sectorBarOption = useMemo<echarts.EChartsCoreOption>(() => {
    const grouped = new Map<string, { sum: number; count: number }>();
    for (const item of issuers) {
      const key =
        item.sector === "Consumer Luxury"
          ? "Luxury"
          : item.sector === "Food & Agriculture"
            ? "Food/Agri"
            : item.sector === "Semiconductors"
              ? "Semis"
              : item.sector;
      const cur = grouped.get(key) ?? { sum: 0, count: 0 };
      grouped.set(key, {
        sum: cur.sum + item.option_adjusted_mispricing_bps,
        count: cur.count + 1,
      });
    }
    const rows = Array.from(grouped.entries())
      .map(([sector, g]) => ({
        sector,
        avg: Number((g.sum / g.count).toFixed(1)),
      }))
      .sort((a, b) => b.avg - a.avg);

    return {
      backgroundColor: "transparent",
      grid: { left: 42, right: 16, top: 28, bottom: 42 },
      tooltip: {
        trigger: "axis",
        backgroundColor: "#ffffff",
        borderColor: "#cbd5e1",
        borderWidth: 1,
        textStyle: { color: "#0f172a", fontSize: 12 },
        formatter: (params: Array<{ name?: string; value?: number }>) => {
          const p = params?.[0];
          if (!p) return "";
          const v = Number(p.value ?? 0);
          return `<strong>${p.name}</strong><br/>Avg OA Mispricing: <strong>${v > 0 ? "+" : ""}${v.toFixed(1)} bps</strong>`;
        },
      },
      xAxis: {
        type: "category",
        data: rows.map((r) => r.sector),
        axisLine: { lineStyle: { color: "#cbd5e1" } },
        axisLabel: {
          color: "#475569",
          fontSize: 10,
          interval: 0,
          rotate: rows.length > 5 ? 20 : 0,
        },
      },
      yAxis: {
        type: "value",
        axisLine: { show: false },
        axisLabel: {
          color: "#64748b",
          fontSize: 10,
          formatter: (v: number) => `${v > 0 ? "+" : ""}${v}`,
        },
        splitLine: { lineStyle: { color: "#e2e8f0", type: "dashed" } },
      },
      series: [
        {
          type: "bar",
          barMaxWidth: 32,
          data: rows.map((r) => ({
            value: r.avg,
            itemStyle: {
              color: r.avg >= 0 ? "#2563eb" : "#e11d48",
              borderRadius: r.avg >= 0 ? [4, 4, 0, 0] : [0, 0, 4, 4],
            },
          })),
          label: {
            show: true,
            position: "top",
            formatter: (p: { value?: unknown }) => {
              const v = Number(p.value ?? 0);
              return `${v > 0 ? "+" : ""}${v.toFixed(1)}b`;
            },
            color: "#1e293b",
            fontSize: 10,
            fontWeight: 600,
          },
        },
      ],
    };
  }, [issuers]);

  // Donut Chart: Portfolio Breakdown by Quadrant
  const donutOption = useMemo<echarts.EChartsCoreOption>(() => {
    const total = Math.max(1, issuers.length);
    const data = QUADRANT_ORDER.map((q) => {
      const count = issuers.filter((i) => i.quadrant === q).length;
      return {
        name: QUADRANT_META[q].shortLabel,
        value: count,
        pct: ((count / total) * 100).toFixed(1),
        itemStyle: { color: QUADRANT_META[q].color },
      };
    }).filter((d) => d.value > 0);

    return {
      backgroundColor: "transparent",
      tooltip: {
        trigger: "item",
        backgroundColor: "#ffffff",
        borderColor: "#cbd5e1",
        borderWidth: 1,
        textStyle: { color: "#0f172a", fontSize: 12 },
        formatter: "{b}: <strong>{c} SLBs ({d}%)</strong>",
      },
      series: [
        {
          name: "Quadrant Mix",
          type: "pie",
          radius: ["48%", "72%"],
          center: ["50%", "52%"],
          avoidLabelOverlap: true,
          itemStyle: {
            borderColor: "#ffffff",
            borderWidth: 2,
          },
          label: {
            show: true,
            color: "#334155",
            fontSize: 10,
            fontWeight: 500,
            formatter: "{b}\n{c} ({d}%)",
          },
          labelLine: {
            length: 10,
            length2: 10,
            lineStyle: { color: "#94a3b8" },
          },
          data,
        },
      ],
    };
  }, [issuers]);

  return (
    <section className="grid grid-cols-1 gap-4 lg:grid-cols-12">
      {/* Widget 1: Metrics by Issuer with Inline Data Bars */}
      <div className="overflow-hidden rounded-lg border border-slate-200 bg-white shadow-[0_1px_3px_rgba(15,23,42,0.06)] lg:col-span-5">
        <div className="border-b border-slate-200 px-4 py-2.5">
          <h2 className="text-sm font-semibold text-slate-900">
            Option &amp; Mispricing Metrics by Issuer
          </h2>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-xs">
            <thead>
              <tr className="bg-[#13294b] text-white">
                <th className="px-3 py-2 text-left font-semibold">Issuer</th>
                <th className="px-2 py-2 text-center font-semibold">CCY</th>
                <th className="px-3 py-2 text-right font-semibold">
                  Option Val
                </th>
                <th className="px-3 py-2 text-right font-semibold">OA Misp</th>
                <th className="px-3 py-2 text-right font-semibold">Cred</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {sortedByOption.map((item) => {
                const barPct = Math.min(
                  100,
                  Math.round((item.option_value_bps / maxOptionVal) * 100),
                );
                return (
                  <tr
                    key={item.slb_isin}
                    onClick={() => onSelectIssuer(item.issuer_id)}
                    className="cursor-pointer transition hover:bg-blue-50/60"
                  >
                    <td className="px-3 py-2 font-semibold text-slate-800">
                      {item.issuer_id}
                    </td>
                    <td className="px-2 py-2 text-center font-mono-num text-slate-500">
                      {item.currency}
                    </td>
                    <td className="px-3 py-1.5 text-right">
                      <div className="relative flex items-center justify-end overflow-hidden rounded bg-slate-50 px-2 py-0.5">
                        <div
                          className="absolute inset-y-0 left-0 bg-sky-200/75"
                          style={{ width: `${barPct}%` }}
                        />
                        <span className="relative z-10 font-mono-num font-semibold text-slate-900">
                          {item.option_value_bps.toFixed(1)}b
                        </span>
                      </div>
                    </td>
                    <td
                      className={`px-3 py-2 text-right font-mono-num font-semibold ${
                        item.option_adjusted_mispricing_bps >= 0
                          ? "text-emerald-700"
                          : "text-rose-700"
                      }`}
                    >
                      {formatSignedBps(item.option_adjusted_mispricing_bps, 1)}
                    </td>
                    <td className="px-3 py-2 text-right font-mono-num text-slate-700">
                      {item.credibility_score.toFixed(0)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
            <tfoot>
              <tr className="border-t-2 border-slate-200 bg-slate-50 font-semibold text-slate-900">
                <td className="px-3 py-2">Average ({issuers.length})</td>
                <td className="px-2 py-2 text-center text-slate-500">—</td>
                <td className="px-3 py-2 text-right font-mono-num">
                  {totals.avgOpt.toFixed(1)}b
                </td>
                <td className="px-3 py-2 text-right font-mono-num">
                  {formatSignedBps(totals.avgMispricing, 1)}
                </td>
                <td className="px-3 py-2 text-right font-mono-num">
                  {totals.avgCred.toFixed(1)}
                </td>
              </tr>
            </tfoot>
          </table>
        </div>
      </div>

      {/* Widget 2: Mispricing by Sector Bar Chart */}
      <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-[0_1px_3px_rgba(15,23,42,0.06)] lg:col-span-4">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-900">
            Avg OA Mispricing by Sector
          </h2>
          <span className="text-[11px] text-slate-500">bps</span>
        </div>
        <EChartBox option={sectorBarOption} className="mt-1 h-[265px] w-full" />
      </div>

      {/* Widget 3: Quadrant Mix Donut */}
      <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-[0_1px_3px_rgba(15,23,42,0.06)] lg:col-span-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-900">
            Credibility Mix
          </h2>
          <span className="text-[11px] text-slate-500">
            {issuers.length} SLBs
          </span>
        </div>
        <EChartBox option={donutOption} className="mt-1 h-[265px] w-full" />
      </div>
    </section>
  );
}
