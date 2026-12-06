"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  Clock,
  FileSearch,
  Layers,
  ShieldCheck,
} from "lucide-react";
import type { CurveResponse } from "@/types/greenYield";
import type { DataMode } from "@/lib/api";

interface TopBarProps {
  curves: CurveResponse[];
  dataMode: DataMode;
  activeIssuerId?: string;
}

function findPoint(curve: CurveResponse | undefined, tenor: number): string {
  if (!curve) return "—";
  const match = curve.raw_points.find(
    (pt) => Math.abs(pt.tenor_years - tenor) < 0.05,
  );
  return match ? `${(match.rate * 100).toFixed(2)}%` : "—";
}

export function TopBar({ curves, dataMode, activeIssuerId }: TopBarProps) {
  const pathname = usePathname();
  const usdCurve = curves.find((c) => c.currency === "USD");
  const eurCurve = curves.find((c) => c.currency === "EUR");
  const asOfDate = usdCurve?.as_of_date ?? eurCurve?.as_of_date ?? "—";

  const workbenchHref = `/issuers/${activeIssuerId ?? "ENEL"}`;

  return (
    <header className="no-print sticky top-0 z-30 bg-[#13294b] text-white shadow-sm">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-4 px-4 py-2.5 sm:px-6">
        <div className="flex items-center gap-6">
          <Link href="/" className="group flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-md bg-white/10 text-emerald-300 transition group-hover:bg-white/20">
              <Layers className="h-4.5 w-4.5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-base font-bold tracking-tight text-white">
                  Green-Yield
                </span>
                <span className="rounded bg-white/15 px-1.5 py-0.5 text-[10px] font-semibold tracking-wider text-blue-100">
                  SLB ANALYTICS
                </span>
              </div>
            </div>
          </Link>

          <nav className="flex items-center gap-1 rounded-md bg-white/10 p-1">
            <Link
              href="/"
              className={`flex items-center gap-1.5 rounded px-3 py-1.5 text-xs font-medium transition ${
                pathname === "/"
                  ? "bg-white text-[#13294b] shadow-xs font-semibold"
                  : "text-blue-100 hover:bg-white/10 hover:text-white"
              }`}
            >
              <Activity className="h-3.5 w-3.5" />
              Portfolio Summary
            </Link>
            <Link
              href={workbenchHref}
              className={`flex items-center gap-1.5 rounded px-3 py-1.5 text-xs font-medium transition ${
                pathname.startsWith("/issuers")
                  ? "bg-white text-[#13294b] shadow-xs font-semibold"
                  : "text-blue-100 hover:bg-white/10 hover:text-white"
              }`}
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              Issuer Workbench
            </Link>
            <Link
              href="/auditor"
              className={`flex items-center gap-1.5 rounded px-3 py-1.5 text-xs font-medium transition ${
                pathname.startsWith("/auditor")
                  ? "bg-white text-[#13294b] shadow-xs font-semibold"
                  : "text-blue-100 hover:bg-white/10 hover:text-white"
              }`}
            >
              <FileSearch className="h-3.5 w-3.5" />
              PDF Citation Auditor
            </Link>
          </nav>
        </div>

        <div className="flex flex-wrap items-center gap-3 text-xs">
          <div className="hidden items-center gap-3 rounded-md bg-white/10 px-3 py-1.5 lg:flex">
            <span className="text-[10px] font-semibold uppercase tracking-wider text-blue-200">
              FRED UST
            </span>
            <span className="font-mono-num text-white">
              5Y <strong>{findPoint(usdCurve, 5)}</strong>
            </span>
            <span className="font-mono-num text-white">
              10Y <strong>{findPoint(usdCurve, 10)}</strong>
            </span>
            <span className="h-3.5 w-px bg-white/20" />
            <span className="text-[10px] font-semibold uppercase tracking-wider text-blue-200">
              ECB AAA
            </span>
            <span className="font-mono-num text-white">
              5Y <strong>{findPoint(eurCurve, 5)}</strong>
            </span>
            <span className="font-mono-num text-white">
              10Y <strong>{findPoint(eurCurve, 10)}</strong>
            </span>
          </div>

          <div
            className="flex items-center gap-2 rounded-md border border-white/20 bg-white/10 px-3 py-1"
            title={
              dataMode === "live"
                ? "Connected to FastAPI live quant engine"
                : "Serving pre-computed DuckDB snapshot (start FastAPI for live DCM optimization & PDF uploads)"
            }
          >
            <Clock className="h-3.5 w-3.5 text-blue-200" />
            <div className="leading-tight">
              <div className="font-mono-num text-[11px] font-semibold text-white">
                As of {asOfDate}
              </div>
              <div className="flex items-center gap-1.5 text-[10px] text-blue-100">
                <span
                  className={`inline-block h-1.5 w-1.5 rounded-full ${
                    dataMode === "live" ? "bg-emerald-400" : "bg-amber-300"
                  }`}
                />
                {dataMode === "live" ? "Live FastAPI Engine" : "Snapshot Mode"}
              </div>
            </div>
          </div>
        </div>
      </div>
    </header>
  );
}
