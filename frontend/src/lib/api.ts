import type {
  CurveResponse,
  DCMOptimizationResult,
  DCMSandboxParams,
  DCMStructureEvaluation,
  ExtractionAuditReport,
  IssuerDetailResponse,
  StaticSnapshot,
  UniverseResponse,
} from "@/types/greenYield";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

export type DataMode = "live" | "snapshot";

let snapshotPromise: Promise<StaticSnapshot> | null = null;

async function fetchSnapshot(): Promise<StaticSnapshot> {
  if (!snapshotPromise) {
    snapshotPromise = fetch("/data/snapshot.json", { cache: "no-store" }).then(
      async (res) => {
        if (!res.ok) {
          throw new Error(`Failed to load static snapshot (${res.status}).`);
        }
        return (await res.json()) as StaticSnapshot;
      },
    );
  }
  return snapshotPromise;
}

async function fetchLiveJson<T>(path: string, timeoutMs = 2500): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(`${API_BASE_URL}${path}`, {
      signal: controller.signal,
      cache: "no-store",
    });
    if (!res.ok) {
      throw new Error(`API ${path} failed with status ${res.status}`);
    }
    return (await res.json()) as T;
  } finally {
    clearTimeout(timer);
  }
}

export async function loadCommandCenterData(): Promise<{
  curves: CurveResponse[];
  universe: UniverseResponse;
  dataMode: DataMode;
}> {
  try {
    const [curves, universe] = await Promise.all([
      fetchLiveJson<CurveResponse[]>("/api/curves"),
      fetchLiveJson<UniverseResponse>("/api/universe"),
    ]);
    return { curves, universe, dataMode: "live" };
  } catch {
    const snap = await fetchSnapshot();
    return {
      curves: snap.curves,
      universe: snap.universe,
      dataMode: "snapshot",
    };
  }
}

export async function loadIssuerWorkbenchData(issuerId: string): Promise<{
  curves: CurveResponse[];
  detail: IssuerDetailResponse;
  dataMode: DataMode;
}> {
  const normalized = issuerId.trim().toUpperCase();
  try {
    const [curves, detail] = await Promise.all([
      fetchLiveJson<CurveResponse[]>("/api/curves"),
      fetchLiveJson<IssuerDetailResponse>(`/api/issuers/${normalized}`),
    ]);
    return { curves, detail, dataMode: "live" };
  } catch {
    const snap = await fetchSnapshot();
    const detail = snap.issuers[normalized];
    if (!detail) {
      throw new Error(`Issuer '${issuerId}' not found.`);
    }
    return { curves: snap.curves, detail, dataMode: "snapshot" };
  }
}

export async function loadCurvesOnly(): Promise<{
  curves: CurveResponse[];
  dataMode: DataMode;
}> {
  try {
    const curves = await fetchLiveJson<CurveResponse[]>("/api/curves");
    return { curves, dataMode: "live" };
  } catch {
    const snap = await fetchSnapshot();
    return { curves: snap.curves, dataMode: "snapshot" };
  }
}

export async function runDCMSandbox(
  issuerId: string,
  params: DCMSandboxParams,
): Promise<DCMStructureEvaluation> {
  const res = await fetch(
    `${API_BASE_URL}/api/issuers/${issuerId.toUpperCase()}/sandbox`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(params),
    },
  );
  if (!res.ok) {
    throw new Error(`DCM Sandbox API error (${res.status}). Start FastAPI backend to run live simulations.`);
  }
  return (await res.json()) as DCMStructureEvaluation;
}

export async function optimizeDCMStructure(
  issuerId: string,
): Promise<DCMOptimizationResult> {
  const res = await fetch(
    `${API_BASE_URL}/api/issuers/${issuerId.toUpperCase()}/optimize`,
    { method: "POST" },
  );
  if (!res.ok) {
    throw new Error(`DCM Optimizer API error (${res.status}). Start FastAPI backend to run live optimization.`);
  }
  return (await res.json()) as DCMOptimizationResult;
}

export async function auditSLBPdf(file: File): Promise<ExtractionAuditReport> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${API_BASE_URL}/api/extraction/audit-pdf`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`PDF Audit API error (${res.status}): ${detail}`);
  }
  return (await res.json()) as ExtractionAuditReport;
}
