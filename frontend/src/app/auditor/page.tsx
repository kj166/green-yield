"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  FileSearch,
  FileUp,
  Loader2,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { TopBar } from "@/components/TopBar";
import { type DataMode, auditSLBPdf, loadCurvesOnly } from "@/lib/api";
import type { CurveResponse, ExtractionAuditReport } from "@/types/greenYield";

const DEMO_VERIFIED_REPORT: ExtractionAuditReport = {
  document_title: "Example_Utility_SLB_Offering_Circular_2025",
  total_pages: 148,
  pages_scanned: [4, 18, 42, 91],
  backend_name: "gemini_structured_json",
  verification_status: "PASSED",
  verified_citations_ratio: 1.0,
  spts: [
    {
      kpi_name: "Scope 1 GHG Emissions Intensity",
      kpi_unit: "gCO2eq/kWh",
      baseline_year: 2020,
      baseline_value: 400.0,
      target_value: 180.0,
      direction: "decrease",
      target_observation_date: "2028-12-31",
      step_up_bps: 25.0,
      step_up_effective_date: "2029-06-15",
      payout_type: "coupon_step_up",
      citations: [
        {
          document_title: "Example_Utility_SLB_Offering_Circular_2025",
          document_url: null,
          page_number: 42,
          verbatim_quote:
            "From a 2020 baseline of 400.0 gCO2eq/kWh, the Issuer commits to reduce Scope 1 GHG emissions intensity to 180.0 gCO2eq/kWh by 31 December 2028, failing which a coupon step-up of 25 bps (0.25%) applies effective 15 June 2029.",
        },
      ],
    },
  ],
  callable_detected: true,
  first_call_date: "2029-03-15",
  call_citations: [
    {
      document_title: "Example_Utility_SLB_Offering_Circular_2025",
      document_url: null,
      page_number: 91,
      verbatim_quote:
        "The Issuer may redeem the Notes in whole or in part at par plus accrued interest on or after 15 March 2029.",
    },
  ],
  citation_audits: [
    {
      field_name: "spts[0].citations[0]",
      citation: {
        document_title: "Example_Utility_SLB_Offering_Circular_2025",
        document_url: null,
        page_number: 42,
        verbatim_quote:
          "From a 2020 baseline of 400.0 gCO2eq/kWh, the Issuer commits to reduce Scope 1 GHG emissions intensity to 180.0 gCO2eq/kWh by 31 December 2028, failing which a coupon step-up of 25 bps (0.25%) applies effective 15 June 2029.",
      },
      status: "verified_exact",
      match_score: 1.0,
      detected_page: 42,
      numeric_grounded: true,
      message: "Exact quote verified on page 42.",
    },
    {
      field_name: "call_citations[0]",
      citation: {
        document_title: "Example_Utility_SLB_Offering_Circular_2025",
        document_url: null,
        page_number: 91,
        verbatim_quote:
          "The Issuer may redeem the Notes in whole or in part at par plus accrued interest on or after 15 March 2029.",
      },
      status: "verified_exact",
      match_score: 1.0,
      detected_page: 91,
      numeric_grounded: true,
      message: "Exact quote verified on page 91.",
    },
  ],
  audit_flags: [],
};

const DEMO_REJECTED_REPORT: ExtractionAuditReport = {
  ...DEMO_VERIFIED_REPORT,
  document_title: "Simulated_LLM_Hallucination_Test",
  verification_status: "REJECTED",
  verified_citations_ratio: 0.0,
  spts: [
    {
      ...DEMO_VERIFIED_REPORT.spts[0],
      step_up_bps: 75.0,
    },
  ],
  citation_audits: [
    {
      field_name: "spts[0].citations[0]",
      citation: DEMO_VERIFIED_REPORT.spts[0].citations[0],
      status: "verified_exact",
      match_score: 1.0,
      detected_page: 42,
      numeric_grounded: false,
      message:
        "Exact quote verified on page 42. Missing expected numeric value(s) in quote: 75/0.75.",
    },
    {
      field_name: "call_citations[0]",
      citation: {
        document_title: "Simulated_LLM_Hallucination_Test",
        document_url: null,
        page_number: 91,
        verbatim_quote:
          "Fabricated clause stating the bond is non-callable until maturity.",
      },
      status: "hallucinated_unverified",
      match_score: 0.34,
      detected_page: null,
      numeric_grounded: true,
      message: "Quote could not be grounded in document (best similarity 34.00%).",
    },
  ],
  audit_flags: [
    "HALLUCINATED_QUOTE:call_citations[0]",
    "UNGROUNDED_NUMBER:spts[0].citations[0]",
  ],
};

export default function PdfAuditorPage() {
  const [curves, setCurves] = useState<CurveResponse[]>([]);
  const [dataMode, setDataMode] = useState<DataMode>("snapshot");
  const [report, setReport] = useState<ExtractionAuditReport | null>(
    DEMO_VERIFIED_REPORT,
  );
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    loadCurvesOnly()
      .then((res) => {
        if (!active) return;
        setCurves(res.curves);
        setDataMode(res.dataMode);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  async function handleFileSelect(file: File | undefined) {
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      const res = await auditSLBPdf(file);
      setReport(res);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "PDF upload failed. Ensure FastAPI backend is running on localhost:8000.",
      );
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className="min-h-screen bg-[#f3f5f9]">
      <TopBar curves={curves} dataMode={dataMode} />

      <main className="mx-auto max-w-[1440px] space-y-5 px-4 py-5 sm:px-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <Link
              href="/"
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#13294b] hover:text-blue-700"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to Portfolio Summary
            </Link>
            <div className="mt-2 flex items-center gap-2 text-xs font-bold uppercase tracking-widest text-blue-700">
              <FileSearch className="h-3.5 w-3.5" />
              Auditable Document AI &amp; Anti-Hallucination Gate
            </div>
            <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900">
              SLB Offering Circular &amp; Citation Auditor
            </h1>
            <p className="mt-1 max-w-3xl text-sm text-slate-600">
              Parses raw SLB PDFs with PyMuPDF, filters high-signal pages, extracts structured
              SPT &amp; call clauses, and programmatically verifies every quote and number against source pages.
            </p>
          </div>
        </div>

        {/* Upload Zone + Interactive Demos */}
        <section className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <label className="flex cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed border-slate-300 bg-white p-6 text-center shadow-[0_1px_3px_rgba(15,23,42,0.06)] transition hover:border-blue-500 hover:bg-blue-50/30 lg:col-span-7">
            <input
              type="file"
              accept=".pdf"
              className="hidden"
              onChange={(e) => handleFileSelect(e.target.files?.[0])}
            />
            {uploading ? (
              <Loader2 className="h-8 w-8 animate-spin text-blue-600" />
            ) : (
              <FileUp className="h-8 w-8 text-[#13294b]" />
            )}
            <div className="mt-2.5 text-sm font-semibold text-slate-900">
              {uploading
                ? "Parsing PDF & Auditing Citations..."
                : "Upload SLB Offering Circular or Framework (.pdf)"}
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Calls <code className="text-slate-800">POST /api/extraction/audit-pdf</code>{" "}
              (uses Gemini when GEMINI_API_KEY is set, else deterministic extractor).
            </p>
          </label>

          <div className="flex flex-col justify-between rounded-lg border border-slate-200 bg-white p-5 shadow-[0_1px_3px_rgba(15,23,42,0.06)] lg:col-span-5">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                Interactive Audit Gate Demos
              </h2>
              <p className="mt-1 text-xs text-slate-600">
                Inspect how <code className="text-slate-800">CitationVerifier</code> passes
                grounded clauses and blocks numeric or quote hallucinations.
              </p>
            </div>
            <div className="mt-4 flex flex-col gap-2">
              <button
                type="button"
                onClick={() => {
                  setError(null);
                  setReport(DEMO_VERIFIED_REPORT);
                }}
                className="inline-flex items-center justify-between rounded-md border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-xs font-semibold text-emerald-800 transition hover:bg-emerald-100"
              >
                <span>Load Demo: Verified Offering Circular (PASSED)</span>
                <CheckCircle2 className="h-4 w-4 text-emerald-600" />
              </button>
              <button
                type="button"
                onClick={() => {
                  setError(null);
                  setReport(DEMO_REJECTED_REPORT);
                }}
                className="inline-flex items-center justify-between rounded-md border border-rose-200 bg-rose-50 px-3.5 py-2 text-xs font-semibold text-rose-800 transition hover:bg-rose-100"
              >
                <span>Load Demo: Hallucinated Step-Up Caught (REJECTED)</span>
                <ShieldAlert className="h-4 w-4 text-rose-600" />
              </button>
            </div>
          </div>
        </section>

        {error && (
          <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-xs text-rose-800">
            {error}
          </div>
        )}

        {report && (
          <section className="space-y-4">
            {/* Gate Summary Banner */}
            <div
              className={`rounded-lg border p-4 shadow-xs ${
                report.verification_status === "PASSED"
                  ? "border-emerald-200 bg-emerald-50"
                  : report.verification_status === "NEEDS_REVIEW"
                    ? "border-amber-200 bg-amber-50"
                    : "border-rose-200 bg-rose-50"
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div className="flex items-center gap-3">
                  {report.verification_status === "PASSED" ? (
                    <ShieldCheck className="h-6 w-6 text-emerald-600" />
                  ) : report.verification_status === "NEEDS_REVIEW" ? (
                    <AlertTriangle className="h-6 w-6 text-amber-600" />
                  ) : (
                    <XCircle className="h-6 w-6 text-rose-600" />
                  )}
                  <div>
                    <div className="text-sm font-bold text-slate-900">
                      Audit Gate: {report.verification_status} ·{" "}
                      <span className="font-mono-num">{report.document_title}</span>
                    </div>
                    <div className="mt-0.5 text-xs text-slate-700">
                      Backend: <code>{report.backend_name}</code> · Pages Scanned:{" "}
                      {report.pages_scanned.join(", ")} (of {report.total_pages}) · Verified Ratio:{" "}
                      <strong className="font-mono-num">
                        {(report.verified_citations_ratio * 100).toFixed(0)}%
                      </strong>
                    </div>
                  </div>
                </div>

                {report.audit_flags.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {report.audit_flags.map((flag) => (
                      <span
                        key={flag}
                        className="rounded border border-rose-300 bg-white px-2 py-0.5 font-mono-num text-[11px] font-semibold text-rose-800"
                      >
                        {flag}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </div>

            {report.spts.length > 0 && (
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {report.spts.map((spt, i) => (
                  <div
                    key={i}
                    className="rounded-lg border border-slate-200 bg-white p-4 shadow-[0_1px_3px_rgba(15,23,42,0.06)]"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-[11px] font-bold uppercase tracking-wider text-blue-700">
                        Extracted SPT #{i + 1}
                      </span>
                      <span className="font-mono-num text-xs font-bold text-indigo-700">
                        +{spt.step_up_bps} bps ({spt.payout_type})
                      </span>
                    </div>
                    <h3 className="mt-1 text-sm font-semibold text-slate-900">
                      {spt.kpi_name} ({spt.kpi_unit})
                    </h3>
                    <div className="mt-2 grid grid-cols-2 gap-2 text-xs text-slate-600">
                      <div>
                        Baseline ({spt.baseline_year}):{" "}
                        <strong className="font-mono-num text-slate-900">
                          {spt.baseline_value}
                        </strong>
                      </div>
                      <div>
                        Target ({spt.target_observation_date}):{" "}
                        <strong className="font-mono-num text-slate-900">
                          {spt.target_value}
                        </strong>
                      </div>
                    </div>
                  </div>
                ))}

                <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-[0_1px_3px_rgba(15,23,42,0.06)]">
                  <div className="text-[11px] font-bold uppercase tracking-wider text-amber-700">
                    Call / Optional Redemption Detection
                  </div>
                  <div className="mt-1 text-sm font-semibold text-slate-900">
                    {report.callable_detected
                      ? `Callable Detected (First Call: ${report.first_call_date ?? "Unspecified"})`
                      : "No Optional Redemption Detected"}
                  </div>
                  <p className="mt-1 text-xs text-slate-600">
                    Automatically cross-checked against SPT step-up effective dates to
                    prevent call-before-step-up escape loopholes.
                  </p>
                </div>
              </div>
            )}

            {/* Citation Verification Trail */}
            <div className="overflow-hidden rounded-lg border border-slate-200 bg-white shadow-[0_1px_3px_rgba(15,23,42,0.06)]">
              <div className="bg-[#13294b] px-4 py-2.5 text-xs font-semibold uppercase tracking-wider text-white">
                Programmatic Citation Audit Trail
              </div>
              <div className="divide-y divide-slate-200">
                {report.citation_audits.map((entry, idx) => (
                  <div key={idx} className="space-y-2 p-4 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <code className="font-semibold text-slate-900">
                          {entry.field_name}
                        </code>
                        <span className="font-mono-num text-slate-500">
                          Cited p.{entry.citation.page_number}
                          {entry.detected_page !== null &&
                            ` · Grounded p.${entry.detected_page}`}
                        </span>
                      </div>
                      <div className="flex items-center gap-2">
                        <span
                          className={`rounded border px-2 py-0.5 text-[10px] font-bold uppercase ${
                            entry.status === "verified_exact"
                              ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                              : entry.status === "hallucinated_unverified"
                                ? "border-rose-200 bg-rose-50 text-rose-800"
                                : "border-amber-200 bg-amber-50 text-amber-800"
                          }`}
                        >
                          {entry.status} ({(entry.match_score * 100).toFixed(0)}%)
                        </span>
                        <span
                          className={`rounded border px-2 py-0.5 text-[10px] font-bold uppercase ${
                            entry.numeric_grounded
                              ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                              : "border-rose-200 bg-rose-50 text-rose-800"
                          }`}
                        >
                          {entry.numeric_grounded ? "Numbers Grounded" : "Number Mismatch"}
                        </span>
                      </div>
                    </div>
                    <blockquote className="border-l-2 border-[#13294b] pl-3 italic text-slate-700">
                      &ldquo;{entry.citation.verbatim_quote}&rdquo;
                    </blockquote>
                    <div className="text-[11px] text-slate-500">{entry.message}</div>
                  </div>
                ))}
              </div>
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
