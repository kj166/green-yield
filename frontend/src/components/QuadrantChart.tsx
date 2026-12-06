"use client";

import { useMemo } from "react";
import type * as echarts from "echarts";
import { EChartBox } from "@/components/EChartBox";
import { QUADRANT_META } from "@/lib/format";
import type { QuadrantCategory, UniverseIssuerSummary } from "@/types/greenYield";

interface QuadrantChartProps {
  issuers: UniverseIssuerSummary[];
  selectedIssuerId?: string | null;
  onSelectIssuer: (issuerId: string) => void;
}

const QUADRANT_ORDER: QuadrantCategory[] = [
  "credible_alpha",
  "cheap_with_loopholes",
  "credible_rich",
  "overpriced_greenwash",
];

export function QuadrantChart({
  issuers,
  selectedIssuerId,
  onSelectIssuer,
}: QuadrantChartProps) {
  const option = useMemo<echarts.EChartsCoreOption>(() => {
    const mispricings = issuers.map((i) => i.option_adjusted_mispricing_bps);
    const minY = Math.min(-20, ...(mispricings.length ? mispricings : [-20]));
    const maxY = Math.max(65, ...(mispricings.length ? mispricings : [65]));
    const padY = Math.max(8, (maxY - minY) * 0.14);
    const yFloor = Math.floor((minY - padY) / 5) * 5;
    const yCeil = Math.ceil((maxY + padY) / 5) * 5;

    const series = QUADRANT_ORDER.map((q) => {
      const meta = QUADRANT_META[q];
      const items = issuers.filter((i) => i.quadrant === q);
      return {
        name: meta.label,
        type: "scatter",
        data: items.map((item) => ({
          value: [
            item.credibility_score,
            Number(item.option_adjusted_mispricing_bps.toFixed(2)),
          ],
          issuerId: item.issuer_id,
          raw: item,
          symbolSize: item.step_up_bps >= 50 ? 20 : 14,
          itemStyle: {
            color: meta.color,
            borderColor:
              selectedIssuerId === item.issuer_id ? "#13294b" : "#ffffff",
            borderWidth: selectedIssuerId === item.issuer_id ? 3 : 2,
            shadowBlur: 6,
            shadowColor: "rgba(15, 23, 42, 0.16)",
          },
        })),
        label: {
          show: true,
          position: "top",
          distance: 5,
          formatter: (params: { data?: { issuerId?: string } }) =>
            params.data?.issuerId ?? "",
          color: "#0f172a",
          fontSize: 11,
          fontWeight: 600,
          fontFamily: "JetBrains Mono, monospace",
        },
      };
    });

    return {
      backgroundColor: "transparent",
      grid: { left: 56, right: 24, top: 36, bottom: 46 },
      tooltip: {
        trigger: "item",
        backgroundColor: "#ffffff",
        borderColor: "#cbd5e1",
        borderWidth: 1,
        padding: [10, 12],
        textStyle: { color: "#0f172a", fontSize: 12 },
        formatter: (params: { data?: { raw?: UniverseIssuerSummary } }) => {
          const d = params.data?.raw;
          if (!d) return "";
          const sign = d.option_adjusted_mispricing_bps > 0 ? "+" : "";
          const rawSign = d.raw_greenium_z_spread_bps > 0 ? "+" : "";
          const flagsHtml =
            d.red_flags.length > 0
              ? `<div style="margin-top:6px;color:#be123c;font-size:11px;">Flags: ${d.red_flags.length} (${d.red_flags[0]})</div>`
              : `<div style="margin-top:6px;color:#047857;font-size:11px;">No structural loopholes flagged</div>`;
          return `
            <div style="min-width:225px">
              <div style="font-weight:700;font-size:13px;color:#13294b">${d.issuer_name}</div>
              <div style="color:#64748b;font-size:11px;margin-bottom:6px">${d.slb_isin} · ${d.currency} · ${d.sector} (${d.credit_rating})</div>
              <div style="display:flex;justify-content:space-between;gap:12px"><span>Credibility Score:</span><strong>${d.credibility_score.toFixed(1)} / 100</strong></div>
              <div style="display:flex;justify-content:space-between;gap:12px"><span>OA Mispricing:</span><strong style="color:${d.option_adjusted_mispricing_bps >= 0 ? "#047857" : "#be123c"}">${sign}${d.option_adjusted_mispricing_bps.toFixed(2)} bps</strong></div>
              <div style="display:flex;justify-content:space-between;gap:12px"><span>Option Val / Raw Grn:</span><span>${d.option_value_bps.toFixed(1)}b / ${rawSign}${d.raw_greenium_z_spread_bps.toFixed(1)}b</span></div>
              <div style="display:flex;justify-content:space-between;gap:12px"><span>P(Miss SPT) · Step-Up:</span><span>${(d.p_miss * 100).toFixed(1)}% · +${d.step_up_bps.toFixed(0)} bps</span></div>
              ${flagsHtml}
              <div style="margin-top:6px;color:#64748b;font-size:10px">Click node to open Issuer Workbench &rarr;</div>
            </div>
          `;
        },
      },
      xAxis: {
        type: "value",
        name: "Economic Credibility Score (0 – 100)",
        nameLocation: "middle",
        nameGap: 28,
        min: 20,
        max: 100,
        nameTextStyle: { color: "#475569", fontSize: 11, fontWeight: 600 },
        axisLine: { lineStyle: { color: "#cbd5e1" } },
        axisLabel: { color: "#475569", fontSize: 11 },
        splitLine: { lineStyle: { color: "#e2e8f0", type: "dashed" } },
      },
      yAxis: {
        type: "value",
        name: "OA Mispricing (bps)",
        nameTextStyle: { color: "#475569", fontSize: 11, fontWeight: 600 },
        min: yFloor,
        max: yCeil,
        axisLine: { lineStyle: { color: "#cbd5e1" } },
        axisLabel: {
          color: "#475569",
          fontSize: 11,
          formatter: (v: number) => `${v > 0 ? "+" : ""}${v}`,
        },
        splitLine: { lineStyle: { color: "#e2e8f0", type: "dashed" } },
      },
      graphic: [
        {
          type: "text",
          right: 32,
          top: 44,
          style: {
            text: "CREDIBLE ALPHA · BUY SLB",
            fill: "rgba(4, 120, 87, 0.65)",
            font: "700 10px Inter, sans-serif",
          },
        },
        {
          type: "text",
          left: 66,
          top: 44,
          style: {
            text: "CHEAP W/ LOOPHOLES",
            fill: "rgba(180, 83, 9, 0.65)",
            font: "700 10px Inter, sans-serif",
          },
        },
        {
          type: "text",
          right: 32,
          bottom: 54,
          style: {
            text: "CREDIBLE RICH / FAIR",
            fill: "rgba(29, 78, 216, 0.65)",
            font: "700 10px Inter, sans-serif",
          },
        },
        {
          type: "text",
          left: 66,
          bottom: 54,
          style: {
            text: "OVERPRICED GREENWASH",
            fill: "rgba(190, 18, 60, 0.65)",
            font: "700 10px Inter, sans-serif",
          },
        },
      ],
      series: [
        ...series,
        {
          type: "line",
          silent: true,
          symbol: "none",
          data: [],
          markLine: {
            silent: true,
            symbol: "none",
            lineStyle: { color: "#94a3b8", type: "dashed", width: 1.3 },
            label: { show: false },
            data: [{ xAxis: 55 }, { yAxis: 0 }],
          },
        },
      ],
    };
  }, [issuers, selectedIssuerId]);

  return (
    <EChartBox
      option={option}
      className="h-[395px] w-full"
      onPointClick={(params) => {
        const p = params as { data?: { issuerId?: string } };
        if (p.data?.issuerId) {
          onSelectIssuer(p.data.issuerId);
        }
      }}
    />
  );
}
