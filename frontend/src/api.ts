import type {
  AppSettingsResponse,
  DocumentDetailResponse,
  DocumentSummary,
  EvaluationResponse,
  ExtractedTable,
  ExtractionEvaluationResponse,
  JobRecord,
  OverviewData,
} from "./types";

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(url, init);
  if (!resp.ok) {
    let msg = `HTTP ${resp.status}`;
    try {
      const data = await resp.json();
      msg = data.detail || msg;
    } catch {
      // ignore non-json error body
    }
    throw new Error(msg);
  }
  return resp.json() as Promise<T>;
}

export const api = {
  getOverview: () => requestJson<OverviewData>("/api/overview"),

  listDocuments: (status?: string, search?: string) => {
    const params = new URLSearchParams();
    if (status && status !== "all") params.set("status", status);
    if (search) params.set("search", search);
    const qs = params.toString();
    return requestJson<{ documents: DocumentSummary[] }>(`/api/documents${qs ? `?${qs}` : ""}`);
  },

  uploadDocuments: async (
    files: File[],
    opts: { ocr_enabled: boolean; ocr_language: string; table_extraction_enabled: boolean; run_ai: boolean }
  ) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    form.append("ocr_enabled", String(opts.ocr_enabled));
    form.append("ocr_language", opts.ocr_language);
    form.append("table_extraction_enabled", String(opts.table_extraction_enabled));
    form.append("run_ai", String(opts.run_ai));
    return requestJson<{ uploaded: Array<{ duplicate: boolean; document: DocumentSummary }> }>(
      "/api/documents/upload",
      { method: "POST", body: form }
    );
  },

  loadDemoDataset: () => requestJson<{ loaded: Array<{ filename: string }> }>("/api/documents/load-demo", { method: "POST" }),

  getDocumentDetail: (docId: string) => requestJson<DocumentDetailResponse>(`/api/documents/${docId}`),

  reprocessDocument: (
    docId: string,
    opts: { ocr_enabled: boolean; ocr_language: string; table_extraction_enabled: boolean }
  ) =>
    requestJson(`/api/documents/${docId}/reprocess`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(opts),
    }),

  deleteDocument: (docId: string) => requestJson(`/api/documents/${docId}`, { method: "DELETE" }),

  runExtraction: (
    docId: string,
    payload: {
      provider?: string;
      schema_override?: string;
      custom_fields?: Array<{ name: string; description: string; required: boolean }>;
    }
  ) =>
    requestJson<{ extraction_id: string; status: string; provider: string; model: string; warnings: string[] }>(
      `/api/documents/${docId}/extract`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }
    ),

  submitCorrection: (
    docId: string,
    payload: { field_path: string; corrected_value: unknown; reviewer_note: string }
  ) =>
    requestJson(`/api/documents/${docId}/corrections`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  listTables: () => requestJson<{ tables: ExtractedTable[] }>("/api/tables"),

  listJobs: () => requestJson<{ jobs: JobRecord[] }>("/api/jobs"),

  retryJob: (jobId: string) => requestJson(`/api/jobs/${jobId}/retry`, { method: "POST" }),

  getSettings: () => requestJson<AppSettingsResponse>("/api/settings"),

  updateSettings: (payload: Record<string, unknown>) =>
    requestJson<AppSettingsResponse>("/api/settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  verifyProvider: (provider: string) =>
    requestJson<{ provider: string; ok: boolean; model: string; message: string }>(
      `/api/providers/verify/${provider}`,
      { method: "POST" }
    ),

  getLatestEvaluation: () =>
    requestJson<{
      evaluation: EvaluationResponse | null;
      extraction_evaluation: ExtractionEvaluationResponse | null;
    }>("/api/evaluation/latest"),

  runEvaluation: () => requestJson<EvaluationResponse>("/api/evaluation/run", { method: "POST" }),

  runExtractionEvaluation: () =>
    requestJson<ExtractionEvaluationResponse>("/api/evaluation/run-extraction", { method: "POST" }),
};
