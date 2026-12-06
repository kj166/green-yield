"use client";

import { useMemo } from "react";
import type * as echarts from "echarts";
import { EChartBox } from "@/components/EChartBox";
import { formatBps, formatSignedBps } from "@/lib/format";
import type { GreeniumSummary, SLBValuationResult } from "@/types/greenYield";

interface VanillaCurveChartProps {
  greenium: GreeniumSummary;
  valuation: SLBValuationResult;
}

export function VanillaCurveChart({
  greenium,
  valuation,
}: VanillaCurveChartProps) {
  const option = useMemo<echarts.EChartsCoreOption>(() => {
    const vanillaPts = greenium.vanilla_points;
    const allZ = [
      ...vanillaPts.map((p) => p.z_spread * 10_000),
      valuation.market_slb_z_spread_bps,
      valuation.vanilla_interp_z_spread_bps,
      valuation.fair_slb_z_spread_bps,
    ];
    const minZ = Math.min(...allZ);
    const maxZ = Math.max(...allZ);
    const padZ = Math.max(8, (maxZ - minZ) * 0.25);
    const yMin = Math.max(0, Math.floor((minZ - padZ) / 5) * 5);
    const yMax = Math.ceil((maxZ + padZ) / 5) * 5;

    const allT = [
      ...vanillaPts.map((p) => p.years_to_maturity),
      greenium.slb_years_to_maturity,
    ];
    const minT = Math.max(0, Math.floor(Math.min(...allT) - 0.8));
    const maxT = Math.ceil(Math.max(...allT) + 0.8);

    const slbMarketColor =
      valuation.relative_value_signal === "CHEAP_BUY_SLB"
        ? "#059669"
        : valuation.relative_value_signal === "RICH_AVOID_SLB"
          ? "#e11d48"
          : "#475569";

    return {
      backgroundColor: "transparent",
      grid: { left: 56, right: 24, top: 38, bottom: 44 },
      legend: {
        top: 2,
        right: 10,
        textStyle: { color: "#475569", fontSize: 11 },
        itemWidth: 12,
        itemHeight: 8,
      },
      tooltip: {
        trigger: "item",
        backgroundColor: "#ffffff",
        borderColor: "#cbd5e1",
        borderWidth: 1,
        textStyle: { color: "#0f172a", fontSize: 12 },
        formatter: (params: {
          seriesName?: string;
          data?: { meta?: Record<string, string | number> };
        }) => {
          const m = params.data?.meta;
          if (!m) return params.seriesName ?? "";
          return `
            <div style="min-width:190px">
              <div style="font-weight:700;color:#13294b;margin-bottom:4px">${params.seriesName}</div>
              ${m.isin ? `<div style="color:#64748b;font-size:11px">${m.isin} · Mat ${m.maturity}</div>` : ""}
              <div style="display:flex;justify-content:space-between;gap:12px;margin-top:4px"><span>Tenor:</span><strong>${Number(m.tenor).toFixed(2)} yrs</strong></div>
              <div style="display:flex;justify-content:space-between;gap:12px"><span>Z-Spread:</span><strong>${Number(m.zBps).toFixed(1)} bps</strong></div>
              ${m.ytmPct !== undefined ? `<div style="display:flex;justify-content:space-between;gap:12px"><span>YTM:</span><span>${Number(m.ytmPct).toFixed(2)}%</span></div>` : ""}
              ${m.cleanPrice !== undefined ? `<div style="display:flex;justify-content:space-between;gap:12px"><span>Clean Price:</span><span>${Number(m.cleanPrice).toFixed(2)}</span></div>` : ""}
            </div>
          `;
        },
      },
      xAxis: {
        type: "value",
        name: "Years to Maturity",
        nameLocation: "middle",
        nameGap: 26,
        min: minT,
        max: maxT,
        nameTextStyle: { color: "#475569", fontSize: 11, fontWeight: 600 },
        axisLine: { lineStyle: { color: "#cbd5e1" } },
        axisLabel: { color: "#475569", fontSize: 11 },
        splitLine: { lineStyle: { color: "#e2e8f0", type: "dashed" } },
      },
      yAxis: {
        type: "value",
        name: "Z-Spread (bps)",
        nameTextStyle: { color: "#475569", fontSize: 11, fontWeight: 600 },
        min: yMin,
        max: yMax,
        axisLine: { lineStyle: { color: "#cbd5e1" } },
        axisLabel: { color: "#475569", fontSize: 11 },
        splitLine: { lineStyle: { color: "#e2e8f0", type: "dashed" } },
      },
      series: [
        {
          name: "Issuer Vanilla Curve",
          type: "line",
          smooth: false,
          symbol: "circle",
          symbolSize: 10,
          lineStyle: { color: "#2563eb", width: 2.2 },
          itemStyle: { color: "#2563eb", borderColor: "#ffffff", borderWidth: 1.5 },
          label: {
            show: true,
            position: "top",
            formatter: (p: { data?: { meta?: { maturity?: string } } }) =>
              p.data?.meta?.maturity?.slice(0, 4) ?? "",
            color: "#1e40af",
            fontSize: 10,
            fontWeight: 600,
          },
          data: vanillaPts.map((pt) => ({
            value: [
              Number(pt.years_to_maturity.toFixed(2)),
              Number((pt.z_spread * 10_000).toFixed(1)),
            ],
            meta: {
              isin: pt.isin,
              maturity: pt.maturity_date,
              tenor: pt.years_to_maturity,
              zBps: pt.z_spread * 10_000,
              ytmPct: pt.ytm * 100,
              cleanPrice: pt.clean_price,
            },
          })),
        },
        {
          name: "Vanilla Interp",
          type: "scatter",
          symbol: "diamond",
          symbolSize: 12,
          itemStyle: {
            color: "#ffffff",
            borderColor: "#2563eb",
            borderWidth: 2,
          },
          data: [
            {
              value: [
                Number(greenium.slb_years_to_maturity.toFixed(2)),
                Number(valuation.vanilla_interp_z_spread_bps.toFixed(1)),
              ],
              meta: {
                tenor: greenium.slb_years_to_maturity,
                zBps: valuation.vanilla_interp_z_spread_bps,
                ytmPct: greenium.interp_vanilla_ytm * 100,
              },
            },
          ],
        },
        {
          name: "SLB Market",
          type: "scatter",
          symbol: "circle",
          symbolSize: 14,
          itemStyle: {
            color: slbMarketColor,
            borderColor: "#ffffff",
            borderWidth: 2,
          },
          data: [
            {
              value: [
                Number(greenium.slb_years_to_maturity.toFixed(2)),
                Number(valuation.market_slb_z_spread_bps.toFixed(1)),
              ],
              meta: {
                isin: greenium.slb_isin,
                maturity: "SLB",
                tenor: greenium.slb_years_to_maturity,
                zBps: valuation.market_slb_z_spread_bps,
                ytmPct: greenium.slb_ytm * 100,
                cleanPrice: greenium.slb_clean_price,
              },
            },
          ],
        },
        {
          name: "Model Fair SLB",
          type: "scatter",
          symbol: "diamond",
          symbolSize: 13,
          itemStyle: {
            color: "#4338ca",
            borderColor: "#ffffff",
            borderWidth: 1.5,
          },
          data: [
            {
              value: [
                Number(greenium.slb_years_to_maturity.toFixed(2)),
                Number(valuation.fair_slb_z_spread_bps.toFixed(1)),
              ],
              meta: {
                tenor: greenium.slb_years_to_maturity,
                zBps: valuation.fair_slb_z_spread_bps,
              },
            },
          ],
        },
      ],
    };
  }, [greenium, valuation]);

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-[0_1px_3px_rgba(15,23,42,0.06)]">
      <div className="mb-2 flex flex-wrap items-start justify-between gap-2">
        <div>
          <div className="flex items-center gap-2">
            <h3 className="text-sm font-semibold text-slate-900">
              Issuer Vanilla Curve vs. SLB Spread
            </h3>
            <span className="rounded border border-slate-200 bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-slate-700">
              {greenium.bracket_status}
            </span>
          </div>
          <p className="mt-0.5 text-xs text-slate-500">
            Raw Greenium{" "}
            <strong className="font-mono-num text-blue-700">
              {formatSignedBps(greenium.raw_greenium_z_spread_bps)}
            </strong>{" "}
            · Option{" "}
            <strong className="font-mono-num text-indigo-700">
              {formatBps(valuation.option_value_bps, 2)}
            </strong>{" "}
            · OA Mispricing{" "}
            <strong
              className={`font-mono-num ${
                valuation.option_adjusted_mispricing_bps >= 0
                  ? "text-emerald-700"
                  : "text-rose-700"
              }`}
            >
              {formatSignedBps(valuation.option_adjusted_mispricing_bps, 2)}
            </strong>
          </p>
        </div>
      </div>
      <EChartBox option={option} className="h-[310px] w-full" />
    </div>
  );
}
