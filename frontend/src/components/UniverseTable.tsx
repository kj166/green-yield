"use client";

import { useMemo, useState } from "react";
import { AlertTriangle, ArrowUpDown, ExternalLink } from "lucide-react";
import {
  QUADRANT_META,
  RESOLUTION_LABELS,
  SIGNAL_META,
  formatBps,
  formatRatioPct,
  formatSignedBps,
} from "@/lib/format";
import type { UniverseIssuerSummary } from "@/types/greenYield";

interface UniverseTableProps {
  issuers: UniverseIssuerSummary[];
  onSelectIssuer: (issuerId: string) => void;
}

type SortKey =
  | "issuer_id"
  | "step_up_bps"
  | "p_miss"
  | "raw_greenium_z_spread_bps"
  | "option_value_bps"
  | "option_adjusted_mispricing_bps"
  | "credibility_score"
  | "cfo_incentive_ratio";

export function UniverseTable({ issuers, onSelectIssuer }: UniverseTableProps) {
  const [sortKey, setSortKey] = useState<SortKey>(
    "option_adjusted_mispricing_bps",
  );
  const [sortDesc, setSortDesc] = useState(true);

  const sorted = useMemo(() => {
    const copy = [...issuers];
    copy.sort((a, b) => {
      const av = a[sortKey] ?? -999;
      const bv = b[sortKey] ?? -999;
      if (typeof av === "string" && typeof bv === "string") {
        return sortDesc ? bv.localeCompare(av) : av.localeCompare(bv);
      }
      return sortDesc ? Number(bv) - Number(av) : Number(av) - Number(bv);
    });
    return copy;
  }, [issuers, sortKey, sortDesc]);

  function handleSort(key: SortKey) {
    if (sortKey === key) {
      setSortDesc((prev) => !prev);
    } else {
      setSortKey(key);
      setSortDesc(true);
    }
  }

  const headerBtn = (label: string, key: SortKey, align = "right") => (
    <button
      type="button"
      onClick={() => handleSort(key)}
      className={`inline-flex items-center gap-1 text-[11px] font-semibold tracking-wide transition hover:text-blue-200 ${
        sortKey === key ? "text-emerald-300" : "text-white"
      } ${align === "left" ? "justify-start" : "justify-end w-full"}`}
    >
      {label}
      <ArrowUpDown className="h-3 w-3 opacity-80" />
    </button>
  );

  return (
    <div className="overflow-hidden rounded-lg border border-slate-200 bg-white shadow-[0_1px_3px_rgba(15,23,42,0.06)]">
      <div className="overflow-x-auto">
        <table className="w-full min-w-[980px] border-collapse text-left">
          <thead>
            <tr className="bg-[#13294b] text-white">
              <th className="px-4 py-2.5">{headerBtn("Issuer", "issuer_id", "left")}</th>
              <th className="px-3 py-2.5 text-[11px] font-semibold tracking-wide text-white">
                ISIN / CCY
              </th>
              <th className="px-3 py-2.5 text-right">{headerBtn("Step-Up", "step_up_bps")}</th>
              <th className="px-3 py-2.5 text-right">{headerBtn("P(Miss)", "p_miss")}</th>
              <th className="px-3 py-2.5 text-right">
                {headerBtn("Raw Greenium", "raw_greenium_z_spread_bps")}
              </th>
              <th className="px-3 py-2.5 text-right">
                {headerBtn("Option Val", "option_value_bps")}
              </th>
              <th className="px-3 py-2.5 text-right">
                {headerBtn("OA Mispricing", "option_adjusted_mispricing_bps")}
              </th>
              <th className="px-3 py-2.5 text-right">
                {headerBtn("Credibility", "credibility_score")}
              </th>
              <th className="px-3 py-2.5 text-right">
                {headerBtn("CFO Bite", "cfo_incentive_ratio")}
              </th>
              <th className="px-3 py-2.5 text-[11px] font-semibold tracking-wide text-white">
                Signal &amp; Quadrant
              </th>
              <th className="px-4 py-2.5 text-right text-[11px] font-semibold tracking-wide text-white">
                Audit / Open
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200/80 text-sm">
            {sorted.map((item, idx) => {
              const qMeta = QUADRANT_META[item.quadrant];
              const sMeta = SIGNAL_META[item.relative_value_signal];
              return (
                <tr
                  key={item.slb_isin}
                  onClick={() => onSelectIssuer(item.issuer_id)}
                  className={`group cursor-pointer transition hover:bg-blue-50/70 ${
                    idx % 2 === 1 ? "bg-slate-50/70" : "bg-white"
                  }`}
                >
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-slate-900 group-hover:text-blue-700">
                        {item.issuer_id}
                      </span>
                      <span className="rounded border border-slate-200 bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-slate-700">
                        {item.credit_rating}
                      </span>
                    </div>
                    <div className="mt-0.5 text-xs text-slate-500">
                      {item.region} · {item.sector}
                    </div>
                  </td>

                  <td className="px-3 py-3">
                    <div className="font-mono-num text-xs font-medium text-slate-800">
                      {item.slb_isin}
                    </div>
                    <div className="mt-0.5 font-mono-num text-[11px] text-slate-500">
                      {item.currency} · {(item.coupon_rate * 100).toFixed(3)}% ·{" "}
                      {item.maturity_date.slice(0, 4)}
                    </div>
                  </td>

                  <td className="px-3 py-3 text-right font-mono-num text-xs font-medium text-slate-800">
                    +{item.step_up_bps.toFixed(0)} bps
                  </td>

                  <td className="px-3 py-3 text-right">
                    <div className="font-mono-num text-xs font-semibold text-slate-900">
                      {(item.p_miss * 100).toFixed(1)}%
                    </div>
                    <div className="mt-0.5 text-[10px] text-slate-500">
                      {RESOLUTION_LABELS[item.resolution_status]}
                    </div>
                  </td>

                  <td
                    className={`px-3 py-3 text-right font-mono-num text-xs font-medium ${
                      item.raw_greenium_z_spread_bps < 0
                        ? "text-blue-700"
                        : "text-slate-600"
                    }`}
                  >
                    {formatSignedBps(item.raw_greenium_z_spread_bps)}
                  </td>

                  <td className="px-3 py-3 text-right font-mono-num text-xs font-semibold text-indigo-700">
                    {formatBps(item.option_value_bps, 2)}
                  </td>

                  <td
                    className={`px-3 py-3 text-right font-mono-num text-xs font-bold ${
                      item.option_adjusted_mispricing_bps >= 3
                        ? "text-emerald-700"
                        : item.option_adjusted_mispricing_bps <= -3
                          ? "text-rose-700"
                          : "text-slate-700"
                    }`}
                  >
                    {formatSignedBps(item.option_adjusted_mispricing_bps, 2)}
                  </td>

                  <td className="px-3 py-3 text-right">
                    <div className="relative ml-auto flex w-20 items-center justify-end overflow-hidden rounded bg-slate-100 px-2 py-0.5">
                      <div
                        className="absolute inset-y-0 left-0 bg-sky-200/80"
                        style={{ width: `${item.credibility_score}%` }}
                      />
                      <span className="relative z-10 font-mono-num text-xs font-semibold text-slate-900">
                        {item.credibility_score.toFixed(0)}
                      </span>
                    </div>
                  </td>

                  <td className="px-3 py-3 text-right font-mono-num text-xs text-slate-700">
                    {formatRatioPct(item.cfo_incentive_ratio)}
                  </td>

                  <td className="px-3 py-3">
                    <div className="flex flex-col gap-1">
                      <span
                        className={`inline-flex w-fit items-center rounded border px-1.5 py-0.5 text-[10px] font-semibold tracking-wide ${sMeta.className}`}
                      >
                        {sMeta.label}
                      </span>
                      <span className={`text-[11px] font-medium ${qMeta.textClass}`}>
                        {qMeta.shortLabel}
                      </span>
                    </div>
                  </td>

                  <td className="px-4 py-3 text-right">
                    <div className="inline-flex items-center gap-2">
                      {item.red_flags.length > 0 ? (
                        <span
                          className="inline-flex items-center gap-1 rounded-full border border-rose-200 bg-rose-50 px-2 py-0.5 text-[11px] font-semibold text-rose-700"
                          title={item.red_flags.join(" | ")}
                        >
                          <AlertTriangle className="h-3 w-3" />
                          {item.red_flags.length}
                        </span>
                      ) : (
                        <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700">
                          Clean
                        </span>
                      )}
                      <ExternalLink className="h-3.5 w-3.5 text-blue-600 transition group-hover:translate-x-0.5" />
                    </div>
                  </td>
                </tr>
              );
            })}
            {sorted.length === 0 && (
              <tr>
                <td
                  colSpan={11}
                  className="px-4 py-10 text-center text-sm text-slate-500"
                >
                  No SLBs match the active filters.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
