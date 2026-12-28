import { useState } from "react";
import { CheckCircle2, Play, Plus, RefreshCw, ShieldCheck, Sparkles, Trash2 } from "lucide-react";
import type {
  AppSettingsResponse,
  DocumentDetailResponse,
  EvaluationResponse,
  ExtractionEvaluationResponse,
  JobRecord,
} from "../types";

export function ExtractionWorkspaceView({
  detail,
  settings,
  onRunExtraction,
}: {
  detail: DocumentDetailResponse | null;
  settings: AppSettingsResponse | null;
  onRunExtraction: (payload: {
    provider?: string;
    schema_override?: string;
    custom_fields?: Array<{ name: string; description: string; required: boolean }>;
  }) => Promise<void>;
}) {
  const [provider, setProvider] = useState(settings?.settings.default_provider || "groq");
  const [schemaOverride, setSchemaOverride] = useState<string>("");
  const [customFields, setCustomFields] = useState<Array<{ name: string; description: string; required: boolean }>>([]);
  const [newFieldName, setNewFieldName] = useState("");
  const [running, setRunning] = useState(false);

  if (!detail) {
    return <div className="card">Select a document from the Library to run AI classification and extraction.</div>;
  }

  const ext = detail.extraction;
  const consentGranted = settings?.settings.ai_consent_granted ?? false;

  const handleRun = async () => {
    setRunning(true);
    try {
      await onRunExtraction({
        provider,
        schema_override: schemaOverride || undefined,
        custom_fields: customFields.length > 0 ? customFields : undefined,
      });
    } finally {
      setRunning(false);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">AI Extraction Workspace</h1>
          <p className="page-subtitle">Document: {detail.document.filename}</p>
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          <select className="select" value={provider} onChange={(e) => setProvider(e.target.value)}>
            <option value="groq">Groq ({settings?.settings.groq_model})</option>
            <option value="gemini">Gemini ({settings?.settings.gemini_model})</option>
          </select>
          <select className="select" value={schemaOverride} onChange={(e) => setSchemaOverride(e.target.value)}>
            <option value="">Auto-detect Schema</option>
            <option value="invoice">Invoice</option>
            <option value="resume">Resume</option>
            <option value="contract">Contract</option>
            <option value="financial_report">Financial Report</option>
            <option value="purchase_order">Purchase Order</option>
            <option value="technical_report">Technical Report</option>
          </select>
          <button className="btn btn-primary" onClick={() => void handleRun()} disabled={running || !consentGranted}>
            <Sparkles size={15} /> {running ? "Running Pipeline..." : "Run AI Extraction"}
          </button>
        </div>
      </div>

      {!consentGranted && (
        <div className="alert alert-warning">
          External AI transmission is disabled. Grant consent in <strong>History & Settings</strong> to enable Groq /
          Gemini classification and extraction. Local Docling conversion remains available.
        </div>
      )}

      <div className="card" style={{ marginBottom: 16 }}>
        <h3 style={{ marginTop: 0 }}>Custom Extraction Fields (Optional)</h3>
        <div style={{ display: "flex", gap: 8, marginBottom: 10 }}>
          <input
            className="input"
            placeholder="Field name (e.g. tax_id)"
            value={newFieldName}
            onChange={(e) => setNewFieldName(e.target.value)}
          />
          <button
            className="btn"
            onClick={() => {
              if (!newFieldName.trim()) return;
              setCustomFields([...customFields, { name: newFieldName.trim(), description: "", required: true }]);
              setNewFieldName("");
            }}
          >
            <Plus size={14} /> Add Field
          </button>
        </div>
        {customFields.length > 0 && (
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            {customFields.map((cf, idx) => (
              <span key={idx} className="badge badge-uploaded" style={{ gap: 6 }}>
                {cf.name}
                <Trash2
                  size={12}
                  style={{ cursor: "pointer" }}
                  onClick={() => setCustomFields(customFields.filter((_, i) => i !== idx))}
                />
              </span>
            ))}
          </div>
        )}
      </div>

      {ext && (
        <div className="card" style={{ marginBottom: 16 }}>
          <h3 style={{ marginTop: 0 }}>Classification & Provider Summary</h3>
          <p>
            <strong>Predicted Category:</strong>{" "}
            <span className="badge badge-processing">{ext.predicted_category.replace("_", " ")}</span>{" "}
            <span style={{ marginLeft: 12, color: "var(--text-muted)", fontSize: "0.85rem" }}>
              Provider: {ext.provider} ({ext.model})
            </span>
          </p>
          <p style={{ fontSize: "0.9rem" }}>{ext.classification_explanation || "No AI explanation recorded."}</p>
          {ext.uncertainty_note && (
            <p style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
              <strong>Uncertainty Note:</strong> {ext.uncertainty_note}
            </p>
          )}
        </div>
      )}

      {ext && (
        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
            <h3 style={{ margin: 0 }}>Structured Extraction Results ({ext.schema_name})</h3>
            <div style={{ display: "flex", gap: 8 }}>
              <a className="btn" href={`/api/documents/${detail.document.id}/export/extracted_json`} download>
                Export JSON
              </a>
              <a className="btn" href={`/api/documents/${detail.document.id}/export/extraction_csv`} download>
                Export CSV
              </a>
            </div>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Field</th>
                  <th>Value</th>
                  <th>Source Excerpt</th>
                  <th>Page</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(ext.extracted_fields || {}).map(([fname, entry]) => (
                  <tr key={fname}>
                    <td style={{ fontWeight: 600 }}>{fname}</td>
                    <td>
                      {typeof entry.value === "object" && entry.value !== null
                        ? JSON.stringify(entry.value)
                        : String(entry.value ?? "null")}
                    </td>
                    <td style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                      {entry.source_excerpt || "-"}
                    </td>
                    <td>{entry.page_number ?? "-"}</td>
                    <td>
                      <span className={`badge badge-${entry.validation_status}`}>{entry.validation_status}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

export function ValidationReviewView({
  detail,
  onSubmitCorrection,
}: {
  detail: DocumentDetailResponse | null;
  onSubmitCorrection: (fieldPath: string, correctedValue: string, note: string) => Promise<void>;
}) {
  const [editingField, setEditingField] = useState<string | null>(null);
  const [editValue, setEditValue] = useState("");
  const [editNote, setEditNote] = useState("");

  if (!detail || !detail.extraction) {
    return <div className="card">Select a document with extraction results to review and correct fields.</div>;
  }

  const { extraction } = detail;
  const counts = extraction.validation_summary?.counts || {};
  const issues = extraction.validation_summary?.issues || [];

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Validation & Human Review</h1>
          <p className="page-subtitle">Evidence verification, consistency checks, and manual corrections</p>
        </div>
      </div>

      <div className="card-grid">
        {["verified", "unverified", "missing", "conflicting", "human_reviewed"].map((k) => (
          <div className="card" key={k}>
            <div className="stat-label">{k.replace("_", " ")}</div>
            <div className="stat-value">{counts[k] ?? 0}</div>
          </div>
        ))}
      </div>

      {issues.length > 0 && (
        <div className="card" style={{ marginBottom: 16 }}>
          <h3 style={{ marginTop: 0 }}>Detected Issues & Inconsistencies</h3>
          {issues.map((iss, i) => (
            <div key={i} className={`alert alert-${iss.severity === "error" ? "error" : "warning"}`}>
              <strong>{iss.field}</strong> ({iss.type}): {iss.message}
            </div>
          ))}
        </div>
      )}

      <div className="card">
        <h3 style={{ marginTop: 0 }}>Field Review & Manual Corrections</h3>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Field</th>
                <th>Current Value</th>
                <th>Original AI Value</th>
                <th>Status & Note</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(extraction.extracted_fields || {}).map(([fname, entry]) => (
                <tr key={fname}>
                  <td style={{ fontWeight: 600 }}>{fname}</td>
                  <td>
                    {editingField === fname ? (
                      <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                        <input
                          className="input"
                          value={editValue}
                          onChange={(e) => setEditValue(e.target.value)}
                        />
                        <input
                          className="input"
                          placeholder="Reviewer note..."
                          value={editNote}
                          onChange={(e) => setEditNote(e.target.value)}
                        />
                      </div>
                    ) : (
                      String(
                        typeof entry.value === "object" && entry.value !== null
                          ? JSON.stringify(entry.value)
                          : entry.value ?? "null"
                      )
                    )}
                  </td>
                  <td style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                    {entry.original_value !== undefined ? String(entry.original_value) : "-"}
                  </td>
                  <td>
                    <span className={`badge badge-${entry.validation_status}`}>{entry.validation_status}</span>
                    <div style={{ fontSize: "0.78rem", color: "var(--text-muted)", marginTop: 4 }}>
                      {entry.validation_note}
                    </div>
                  </td>
                  <td>
                    {editingField === fname ? (
                      <div style={{ display: "flex", gap: 6 }}>
                        <button
                          className="btn btn-primary"
                          onClick={async () => {
                            await onSubmitCorrection(fname, editValue, editNote);
                            setEditingField(null);
                          }}
                        >
                          Save
                        </button>
                        <button className="btn" onClick={() => setEditingField(null)}>
                          Cancel
                        </button>
                      </div>
                    ) : (
                      <button
                        className="btn"
                        onClick={() => {
                          setEditingField(fname);
                          setEditValue(entry.value != null ? String(entry.value) : "");
                          setEditNote("");
                        }}
                      >
                        Correct
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function PipelineView({ detail }: { detail: DocumentDetailResponse | null }) {
  if (!detail || !detail.extraction) {
    return <div className="card">Select a processed document to inspect its LangGraph StateGraph execution trace.</div>;
  }

  const trace = detail.extraction.pipeline_trace || [];
  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">LangGraph Pipeline Trace</h1>
          <p className="page-subtitle">Bounded 10-agent StateGraph execution for {detail.document.filename}</p>
        </div>
      </div>

      <div className="card">
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          {trace.map((step, idx) => (
            <div
              key={idx}
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                padding: "12px 14px",
                borderRadius: 8,
                border: "1px solid var(--border)",
                background: "var(--surface-alt)",
              }}
            >
              <div>
                <div style={{ fontWeight: 600 }}>
                  {idx + 1}. {step.agent}
                </div>
                <div style={{ fontSize: "0.84rem", color: "var(--text-muted)" }}>{step.message}</div>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                <span style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>{step.duration_ms} ms</span>
                <span className={`badge badge-${step.status}`}>{step.status}</span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export function EvaluationView({
  evaluation,
  extractionEvaluation,
  onRunEvaluation,
  onRunExtractionEvaluation,
  running,
  runningExtraction,
}: {
  evaluation: EvaluationResponse | null;
  extractionEvaluation: ExtractionEvaluationResponse | null;
  onRunEvaluation: () => Promise<void>;
  onRunExtractionEvaluation: () => Promise<void>;
  running: boolean;
  runningExtraction: boolean;
}) {
  const m = evaluation?.metrics;
  const em = extractionEvaluation?.metrics;
  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Evaluation & Benchmarks</h1>
          <p className="page-subtitle">
            Deterministic Docling/OCR metrics kept strictly separate from live LLM extraction metrics
          </p>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button className="btn btn-primary" onClick={() => void onRunEvaluation()} disabled={running}>
            <Play size={15} /> {running ? "Running Docling Benchmark..." : "Run Deterministic Benchmark"}
          </button>
          <button
            className="btn"
            onClick={() => void onRunExtractionEvaluation()}
            disabled={runningExtraction}
          >
            <Sparkles size={15} /> {runningExtraction ? "Evaluating Extraction..." : "Evaluate LLM Extraction"}
          </button>
        </div>
      </div>

      {!m ? (
        <div className="card" style={{ marginBottom: 16 }}>
          No deterministic benchmark run recorded yet. Click "Run Deterministic Benchmark" to evaluate all 11 demo documents.
        </div>
      ) : (
        <>
          <div className="card-grid">
            <div className="card">
              <div className="stat-label">Conversion Success</div>
              <div className="stat-value">{(m.conversion_success_rate * 100).toFixed(1)}%</div>
            </div>
            <div className="card">
              <div className="stat-label">OCR Accuracy (1 - CER)</div>
              <div className="stat-value">
                {m.avg_ocr_accuracy != null ? `${(m.avg_ocr_accuracy * 100).toFixed(1)}%` : "N/A"}
              </div>
            </div>
            <div className="card">
              <div className="stat-label">Table Cell Accuracy</div>
              <div className="stat-value">
                {m.avg_table_cell_accuracy != null ? `${(m.avg_table_cell_accuracy * 100).toFixed(1)}%` : "N/A"}
              </div>
            </div>
            <div className="card">
              <div className="stat-label">Avg Latency</div>
              <div className="stat-value">{Math.round(m.avg_processing_latency_ms)} ms</div>
            </div>
          </div>

          <div className="card" style={{ marginBottom: 16 }}>
            <h3 style={{ marginTop: 0 }}>Deterministic Docling & OCR Results</h3>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Filename</th>
                    <th>Format</th>
                    <th>Success</th>
                    <th>OCR Enabled</th>
                    <th>OCR Performed</th>
                    <th>Tables</th>
                    <th>OCR CER</th>
                    <th>Table Acc</th>
                    <th>Duration</th>
                  </tr>
                </thead>
                <tbody>
                  {evaluation.details.documents.map((d) => (
                    <tr key={d.filename}>
                      <td style={{ fontWeight: 600 }}>{d.filename}</td>
                      <td>{d.format.toUpperCase()}</td>
                      <td>
                        <span className={`badge badge-${d.success ? "completed" : "failed"}`}>
                          {d.success ? "pass" : "fail"}
                        </span>
                      </td>
                      <td>{d.ocr_enabled ?? true ? "Yes" : "No"}</td>
                      <td>{d.ocr_performed ?? d.ocr_used ? "Yes" : "No"}</td>
                      <td>{d.tables_detected}</td>
                      <td>{d.ocr_cer != null ? d.ocr_cer.toFixed(4) : "-"}</td>
                      <td>{d.table_cell_accuracy != null ? `${(d.table_cell_accuracy * 100).toFixed(1)}%` : "-"}</td>
                      <td>{Math.round(d.duration_ms)} ms</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}

      {em && (
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Live LLM Extraction Metrics ({em.evaluated_documents} documents)</h3>
          <div className="card-grid">
            <div className="card">
              <div className="stat-label">Classification Acc</div>
              <div className="stat-value">{(em.classification_accuracy * 100).toFixed(1)}%</div>
            </div>
            <div className="card">
              <div className="stat-label">Precision / Recall / F1</div>
              <div className="stat-value" style={{ fontSize: "1.2rem" }}>
                {(em.precision * 100).toFixed(1)}% / {(em.recall * 100).toFixed(1)}% / {(em.f1 * 100).toFixed(1)}%
              </div>
            </div>
            <div className="card">
              <div className="stat-label">Exact / Norm Match</div>
              <div className="stat-value" style={{ fontSize: "1.2rem" }}>
                {(em.exact_match_accuracy * 100).toFixed(1)}% / {(em.normalized_match_accuracy * 100).toFixed(1)}%
              </div>
            </div>
            <div className="card">
              <div className="stat-label">Evidence Verified</div>
              <div className="stat-value">
                {em.evidence_validation_accuracy != null
                  ? `${(em.evidence_validation_accuracy * 100).toFixed(1)}%`
                  : "N/A"}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export function SettingsHistoryView({
  settings,
  jobs,
  onUpdateSettings,
  onVerifyProvider,
  onRetryJob,
}: {
  settings: AppSettingsResponse | null;
  jobs: JobRecord[];
  onUpdateSettings: (payload: Record<string, unknown>) => Promise<void>;
  onVerifyProvider: (provider: string) => Promise<{ ok: boolean; message: string }>;
  onRetryJob: (jobId: string) => Promise<void>;
}) {
  const [verifyMsg, setVerifyMsg] = useState<string>("");

  if (!settings) return <div className="card">Loading settings...</div>;
  const s = settings.settings;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">History & Settings</h1>
          <p className="page-subtitle">OCR defaults, provider verification, privacy consent, and job history</p>
        </div>
      </div>

      <div className="split-grid" style={{ marginBottom: 16 }}>
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Privacy Consent & AI Providers</h3>
          <label style={{ display: "flex", alignItems: "flex-start", gap: 10, marginBottom: 14, cursor: "pointer" }}>
            <input
              type="checkbox"
              checked={s.ai_consent_granted}
              onChange={(e) => void onUpdateSettings({ ai_consent_granted: e.target.checked })}
            />
            <span style={{ fontSize: "0.86rem" }}>
              <strong>External AI Transmission Consent:</strong> I consent to sending extracted document excerpts to
              configured external AI providers (Groq / Gemini) for classification and structured extraction.
            </span>
          </label>

          <div style={{ display: "flex", gap: 10, marginBottom: 12, flexWrap: "wrap" }}>
            <button
              className="btn"
              onClick={async () => {
                const res = await onVerifyProvider("groq");
                setVerifyMsg(`Groq: ${res.ok ? "Connected" : res.message}`);
              }}
            >
              <ShieldCheck size={14} /> Verify Groq ({settings.providers.groq.configured ? "Key Set" : "No Key"})
            </button>
            <button
              className="btn"
              onClick={async () => {
                const res = await onVerifyProvider("gemini");
                setVerifyMsg(`Gemini: ${res.ok ? "Connected" : res.message}`);
              }}
            >
              <ShieldCheck size={14} /> Verify Gemini ({settings.providers.gemini.configured ? "Key Set" : "No Key"})
            </button>
          </div>
          {verifyMsg && <div className="alert alert-info">{verifyMsg}</div>}
        </div>

        <div className="card">
          <h3 style={{ marginTop: 0 }}>Active Models & OCR Defaults</h3>
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <label style={{ fontSize: "0.85rem" }}>
              Default Provider:
              <select
                className="select"
                style={{ marginLeft: 8 }}
                value={s.default_provider}
                onChange={(e) => void onUpdateSettings({ default_provider: e.target.value })}
              >
                <option value="groq">Groq</option>
                <option value="gemini">Gemini</option>
              </select>
            </label>
            <div style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>
              <CheckCircle2 size={14} style={{ verticalAlign: "middle", marginRight: 6 }} />
              Groq Model: <code>{s.groq_model}</code> | Gemini Model: <code>{s.gemini_model}</code>
            </div>
            <div style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>
              Max File Size: {settings.limits.max_file_size_mb} MB | Max Pages: {settings.limits.max_pages} | Workers:{" "}
              {settings.limits.max_workers}
            </div>
          </div>
        </div>
      </div>

      <div className="card">
        <h3 style={{ marginTop: 0 }}>Background Job History</h3>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Document</th>
                <th>Stage</th>
                <th>Progress</th>
                <th>Status</th>
                <th>Attempts</th>
                <th>Error</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {jobs.map((j) => (
                <tr key={j.id}>
                  <td>{j.filename || j.document_id}</td>
                  <td>{j.current_stage}</td>
                  <td>{j.progress}%</td>
                  <td>
                    <span className={`badge badge-${j.status}`}>{j.status}</span>
                  </td>
                  <td>{j.attempt_count}</td>
                  <td style={{ fontSize: "0.8rem", color: "var(--danger)" }}>{j.error_message || "-"}</td>
                  <td>
                    {j.status === "failed" && (
                      <button className="btn" onClick={() => void onRetryJob(j.id)}>
                        <RefreshCw size={13} /> Retry
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
