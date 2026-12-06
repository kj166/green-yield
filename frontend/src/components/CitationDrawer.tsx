"use client";

import { useEffect } from "react";
import { BookOpen, FileText, ShieldCheck, X } from "lucide-react";
import type { SPTClause } from "@/types/greenYield";

interface CitationDrawerProps {
  open: boolean;
  onClose: () => void;
  issuerName: string;
  slbIsin: string;
  spts: SPTClause[];
}

export function CitationDrawer({
  open,
  onClose,
  issuerName,
  slbIsin,
  spts,
}: CitationDrawerProps) {
  useEffect(() => {
    if (!open) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="no-print fixed inset-0 z-50 flex justify-end">
      <div
        className="fixed inset-0 bg-slate-900/40 backdrop-blur-xs"
        onClick={onClose}
      />

      <aside className="relative z-10 flex h-full w-full max-w-xl flex-col border-l border-slate-200 bg-white shadow-2xl">
        <div className="flex items-center justify-between bg-[#13294b] px-5 py-4 text-white">
          <div>
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-emerald-300">
              <ShieldCheck className="h-4 w-4" />
              Auditable Prospectus Evidence
            </div>
            <h2 className="mt-1 text-base font-semibold text-white">
              {issuerName} · <span className="font-mono-num text-blue-100">{slbIsin}</span>
            </h2>
          </div>

          <button
            type="button"
            onClick={onClose}
            className="rounded-md bg-white/10 p-1.5 text-white transition hover:bg-white/20"
            aria-label="Close citation drawer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto bg-[#f3f5f9] p-5">
          <div className="rounded-lg border border-blue-200 bg-blue-50 p-3 text-xs leading-relaxed text-slate-700">
            Every SLB contract term (baseline, target, observation date, and step-up bps)
            is anchored to a verbatim excerpt and page index from the official Sustainable
            Financing Framework or Offering Circular.
          </div>

          {spts.map((spt, idx) => (
            <div
              key={`${spt.kpi_name}-${idx}`}
              className="space-y-3 rounded-lg border border-slate-200 bg-white p-4 shadow-xs"
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <span className="text-[10px] font-bold uppercase tracking-wider text-blue-700">
                    SPT #{idx + 1} · {spt.payout_type.replace("_", " ")}
                  </span>
                  <h3 className="text-sm font-semibold text-slate-900">
                    {spt.kpi_name}
                  </h3>
                </div>
                <span className="rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-0.5 font-mono-num text-xs font-semibold text-indigo-800">
                  +{spt.step_up_bps.toFixed(0)} bps
                </span>
              </div>

              <div className="grid grid-cols-2 gap-2 rounded-md border border-slate-200 bg-slate-50 p-2.5 text-xs">
                <div>
                  <span className="text-slate-500">Baseline ({spt.baseline_year}):</span>{" "}
                  <strong className="font-mono-num text-slate-900">
                    {spt.baseline_value} {spt.kpi_unit}
                  </strong>
                </div>
                <div>
                  <span className="text-slate-500">Target ({spt.target_observation_date}):</span>{" "}
                  <strong className="font-mono-num text-emerald-700">
                    {spt.target_value} {spt.kpi_unit}
                  </strong>
                </div>
              </div>

              <div className="space-y-2.5">
                {spt.citations.map((cit, cIdx) => (
                  <div
                    key={`${cit.document_title}-${cIdx}`}
                    className="rounded-md border border-slate-200 bg-slate-50 p-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-800">
                        <FileText className="h-3.5 w-3.5 text-blue-600" />
                        {cit.document_title}
                      </div>
                      <span className="inline-flex items-center gap-1 rounded border border-blue-200 bg-blue-50 px-2 py-0.5 font-mono-num text-[11px] font-semibold text-blue-800">
                        <BookOpen className="h-3 w-3" />
                        Page {cit.page_number}
                      </span>
                    </div>
                    <blockquote className="mt-2 border-l-2 border-[#13294b] pl-3 text-xs italic leading-relaxed text-slate-700">
                      &ldquo;{cit.verbatim_quote}&rdquo;
                    </blockquote>
                  </div>
                ))}
                {spt.citations.length === 0 && (
                  <p className="text-xs text-rose-700">
                    No verbatim source citations attached to this SPT clause.
                  </p>
                )}
              </div>
            </div>
          ))}
        </div>
      </aside>
    </div>
  );
}
