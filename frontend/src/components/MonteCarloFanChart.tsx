"use client";

import { useMemo } from "react";
import type * as echarts from "echarts";
import { EChartBox } from "@/components/EChartBox";
import type { PercentileBand } from "@/types/greenYield";

interface MonteCarloFanChartProps {
  fanChart: PercentileBand[];
  targetValue: number;
  targetYear: number;
  kpiName: string;
  kpiUnit: string;
  direction: "decrease" | "increase";
  pMiss: number;
  actualOutcome?: { year: number; value: number; missed: boolean } | null;
  subtitle?: string;
}

export function MonteCarloFanChart({
  fanChart,
  targetValue,
  targetYear,
  kpiName,
  kpiUnit,
  direction,
  pMiss,
  actualOutcome,
  subtitle,
}: MonteCarloFanChartProps) {
  const option = useMemo<echarts.EChartsCoreOption>(() => {
    const years = fanChart.map((b) => String(b.year));
    const allVals = [
      ...fanChart.flatMap((b) => [b.p10, b.p90]),
      targetValue,
      ...(actualOutcome ? [actualOutcome.value] : []),
    ];
    const minVal = Math.min(...allVals);
    const maxVal = Math.max(...allVals);
    const span = Math.max(1e-4, maxVal - minVal);
    const yMin = Math.max(0, minVal - span * 0.14);
    const yMax =
      kpiUnit === "%" ? Math.min(100, maxVal + span * 0.12) : maxVal + span * 0.14;

    const decimals = maxVal < 2 ? 4 : maxVal < 20 ? 2 : 1;

    const series: echarts.SeriesOption[] = [
      {
        name: "P10 Base",
        type: "line",
        stack: "outer",
        symbol: "none",
        lineStyle: { opacity: 0 },
        areaStyle: { opacity: 0 },
        silent: true,
        data: fanChart.map((b) => b.p10),
      },
      {
        name: "P10–P90 Cone",
        type: "line",
        stack: "outer",
        symbol: "none",
        lineStyle: { opacity: 0 },
        areaStyle: { color: "rgba(37, 99, 235, 0.12)" },
        silent: true,
        data: fanChart.map((b) => Math.max(0, b.p90 - b.p10)),
      },
      {
        name: "P25 Base",
        type: "line",
        stack: "inner",
        symbol: "none",
        lineStyle: { opacity: 0 },
        areaStyle: { opacity: 0 },
        silent: true,
        data: fanChart.map((b) => b.p25),
      },
      {
        name: "P25–P75 Core",
        type: "line",
        stack: "inner",
        symbol: "none",
        lineStyle: { opacity: 0 },
        areaStyle: { color: "rgba(37, 99, 235, 0.24)" },
        silent: true,
        data: fanChart.map((b) => Math.max(0, b.p75 - b.p25)),
      },
      {
        name: "Median / Actual",
        type: "line",
        symbol: "circle",
        symbolSize: 6,
        lineStyle: { color: "#1d4ed8", width: 2.5 },
        itemStyle: { color: "#1d4ed8" },
        data: fanChart.map((b) => b.p50),
        markLine: {
          silent: true,
          symbol: "none",
          lineStyle: { color: "#d97706", type: "dashed", width: 1.8 },
          label: {
            position: "insideEndTop",
            formatter: `SPT (${targetYear}): ${targetValue.toFixed(decimals)}`,
            color: "#b45309",
            fontSize: 10,
            fontWeight: 700,
          },
          data: [{ yAxis: targetValue }],
        },
      },
    ];

    if (actualOutcome) {
      series.push({
        name: "Realized Outcome",
        type: "scatter",
        symbol: "pin",
        symbolSize: 28,
        itemStyle: {
          color: actualOutcome.missed ? "#e11d48" : "#059669",
        },
        label: {
          show: true,
          position: "top",
          formatter: `Actual: ${actualOutcome.value.toFixed(decimals)}`,
          color: actualOutcome.missed ? "#be123c" : "#047857",
          fontSize: 10,
          fontWeight: 700,
        },
        data: [[String(actualOutcome.year), actualOutcome.value]],
      });
    }

    return {
      backgroundColor: "transparent",
      grid: { left: 58, right: 20, top: 32, bottom: 32 },
      tooltip: {
        trigger: "axis",
        backgroundColor: "#ffffff",
        borderColor: "#cbd5e1",
        borderWidth: 1,
        textStyle: { color: "#0f172a", fontSize: 12 },
        formatter: (params: Array<{ dataIndex?: number }>) => {
          const idx = params?.[0]?.dataIndex ?? 0;
          const b = fanChart[idx];
          if (!b) return "";
          const isHist = Math.abs(b.p90 - b.p10) < 1e-9;
          if (isHist) {
            return `
              <div>
                <div style="font-weight:700;color:#13294b">${b.year} (Observed)</div>
                <div style="margin-top:4px">${kpiName}: <strong>${b.p50.toFixed(decimals)} ${kpiUnit}</strong></div>
              </div>
            `;
          }
          return `
            <div style="min-width:170px">
              <div style="font-weight:700;color:#13294b;margin-bottom:4px">${b.year} (Simulated)</div>
              <div style="display:flex;justify-content:space-between"><span>P90 (Upper):</span><span>${b.p90.toFixed(decimals)}</span></div>
              <div style="display:flex;justify-content:space-between"><span>P75:</span><span>${b.p75.toFixed(decimals)}</span></div>
              <div style="display:flex;justify-content:space-between;color:#1d4ed8"><span>P50 (Median):</span><strong>${b.p50.toFixed(decimals)}</strong></div>
              <div style="display:flex;justify-content:space-between"><span>P25:</span><span>${b.p25.toFixed(decimals)}</span></div>
              <div style="display:flex;justify-content:space-between"><span>P10 (Lower):</span><span>${b.p10.toFixed(decimals)}</span></div>
            </div>
          `;
        },
      },
      xAxis: {
        type: "category",
        boundaryGap: false,
        data: years,
        axisLine: { lineStyle: { color: "#cbd5e1" } },
        axisLabel: { color: "#475569", fontSize: 11 },
      },
      yAxis: {
        type: "value",
        min: Number(yMin.toFixed(decimals)),
        max: Number(yMax.toFixed(decimals)),
        axisLine: { lineStyle: { color: "#cbd5e1" } },
        axisLabel: {
          color: "#475569",
          fontSize: 11,
          formatter: (v: number) => v.toFixed(decimals),
        },
        splitLine: { lineStyle: { color: "#e2e8f0", type: "dashed" } },
      },
      series,
    };
  }, [fanChart, targetValue, targetYear, kpiName, kpiUnit, actualOutcome]);

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-[0_1px_3px_rgba(15,23,42,0.06)]">
      <div className="mb-2 flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">
            Stochastic KPI Trajectory &amp; SPT Cone
          </h3>
          <p className="mt-0.5 text-xs text-slate-500">
            {subtitle ??
              `${kpiName} (${kpiUnit}) · Target ${direction === "decrease" ? "≤" : "≥"} ${targetValue} by ${targetYear}`}
          </p>
        </div>
        <span
          className={`rounded-full border px-2.5 py-0.5 font-mono-num text-xs font-semibold ${
            pMiss >= 0.5
              ? "border-rose-200 bg-rose-50 text-rose-700"
              : pMiss > 0.15
                ? "border-amber-200 bg-amber-50 text-amber-800"
                : "border-emerald-200 bg-emerald-50 text-emerald-700"
          }`}
        >
          P(Miss) {(pMiss * 100).toFixed(1)}%
        </span>
      </div>
      <EChartBox option={option} className="h-[310px] w-full" />
    </div>
  );
}
