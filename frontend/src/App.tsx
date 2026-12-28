import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  CheckSquare,
  FileSearch,
  FolderKanban,
  GitBranch,
  LayoutDashboard,
  Settings,
  Sparkles,
  Table2,
} from "lucide-react";
import { api } from "./api";
import {
  DocumentExplorerView,
  DocumentLibraryView,
  OverviewView,
  TableExplorerView,
} from "./components/DocumentViews";
import {
  EvaluationView,
  ExtractionWorkspaceView,
  PipelineView,
  SettingsHistoryView,
  ValidationReviewView,
} from "./components/WorkspaceViews";
import type {
  AppSettingsResponse,
  DocumentDetailResponse,
  DocumentSummary,
  EvaluationResponse,
  ExtractedTable,
  ExtractionEvaluationResponse,
  JobRecord,
  NavTab,
  OverviewData,
} from "./types";

const NAV_ITEMS: Array<{ id: NavTab; label: string; icon: React.ReactNode }> = [
  { id: "overview", label: "Overview", icon: <LayoutDashboard size={17} /> },
  { id: "library", label: "Document Library", icon: <FolderKanban size={17} /> },
  { id: "explorer", label: "Document Explorer", icon: <FileSearch size={17} /> },
  { id: "tables", label: "Table Explorer", icon: <Table2 size={17} /> },
  { id: "extraction", label: "AI Extraction", icon: <Sparkles size={17} /> },
  { id: "validation", label: "Validation & Review", icon: <CheckSquare size={17} /> },
  { id: "pipeline", label: "LangGraph Pipeline", icon: <GitBranch size={17} /> },
  { id: "evaluation", label: "Evaluation", icon: <BarChart3 size={17} /> },
  { id: "settings", label: "History & Settings", icon: <Settings size={17} /> },
];

export default function App() {
  const [activeTab, setActiveTab] = useState<NavTab>("overview");
  const [overview, setOverview] = useState<OverviewData | null>(null);
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [selectedDocId, setSelectedDocId] = useState<string | null>(null);
  const [docDetail, setDocDetail] = useState<DocumentDetailResponse | null>(null);
  const [tables, setTables] = useState<ExtractedTable[]>([]);
  const [jobs, setJobs] = useState<JobRecord[]>([]);
  const [settings, setSettings] = useState<AppSettingsResponse | null>(null);
  const [evaluation, setEvaluation] = useState<EvaluationResponse | null>(null);
  const [extractionEvaluation, setExtractionEvaluation] = useState<ExtractionEvaluationResponse | null>(null);

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [loadingDemo, setLoadingDemo] = useState(false);
  const [runningEval, setRunningEval] = useState(false);
  const [runningExtEval, setRunningExtEval] = useState(false);

  const refreshCore = useCallback(async () => {
    try {
      const [ov, docsRes, tblRes, jobsRes, setRes] = await Promise.all([
        api.getOverview(),
        api.listDocuments(statusFilter, search),
        api.listTables(),
        api.listJobs(),
        api.getSettings(),
      ]);
      setOverview(ov);
      setDocuments(docsRes.documents);
      setTables(tblRes.tables);
      setJobs(jobsRes.jobs);
      setSettings(setRes);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Failed to load dashboard data");
    }
  }, [statusFilter, search]);

  const refreshDetail = useCallback(async (docId: string | null) => {
    if (!docId) {
      setDocDetail(null);
      return;
    }
    try {
      const detail = await api.getDocumentDetail(docId);
      setDocDetail(detail);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Failed to load document detail");
    }
  }, []);

  useEffect(() => {
    void refreshCore();
    void api
      .getLatestEvaluation()
      .then((r) => {
        setEvaluation(r.evaluation);
        setExtractionEvaluation(r.extraction_evaluation);
      })
      .catch(() => {});
  }, [refreshCore]);

  useEffect(() => {
    void refreshDetail(selectedDocId);
  }, [selectedDocId, refreshDetail]);

  // Poll while any job is queued/running
  useEffect(() => {
    const hasActive = jobs.some((j) => j.status === "queued" || j.status === "running");
    if (!hasActive) return;
    const timer = setInterval(() => {
      void refreshCore();
      if (selectedDocId) void refreshDetail(selectedDocId);
    }, 2500);
    return () => clearInterval(timer);
  }, [jobs, selectedDocId, refreshCore, refreshDetail]);

  const handleLoadDemo = async () => {
    setLoadingDemo(true);
    setErrorBanner(null);
    try {
      await api.loadDemoDataset();
      await refreshCore();
      setActiveTab("library");
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Failed to load demo dataset");
    } finally {
      setLoadingDemo(false);
    }
  };

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <Activity size={24} color="#60a5fa" />
          <div>
            <div className="brand-title">DocPilot AI</div>
            <div className="brand-sub">Powered by Docling</div>
          </div>
        </div>
        <nav className="nav-list">
          {NAV_ITEMS.map((item) => (
            <button
              key={item.id}
              className={`nav-item ${activeTab === item.id ? "active" : ""}`}
              onClick={() => setActiveTab(item.id)}
            >
              {item.icon}
              <span>{item.label}</span>
            </button>
          ))}
        </nav>
      </aside>

      <main className="main-content">
        {errorBanner && (
          <div className="alert alert-error" style={{ display: "flex", justifyContent: "space-between" }}>
            <span>{errorBanner}</span>
            <button className="btn" onClick={() => setErrorBanner(null)}>
              Dismiss
            </button>
          </div>
        )}

        {activeTab === "overview" && (
          <OverviewView
            overview={overview}
            onNavigateLibrary={() => setActiveTab("library")}
            onLoadDemo={() => void handleLoadDemo()}
            loadingDemo={loadingDemo}
          />
        )}

        {activeTab === "library" && (
          <DocumentLibraryView
            documents={documents}
            selectedDocId={selectedDocId}
            onSelectDoc={(id) => {
              setSelectedDocId(id);
              setActiveTab("explorer");
            }}
            onUpload={async (files, opts) => {
              setErrorBanner(null);
              const res = await api.uploadDocuments(files, { ...opts, run_ai: false });
              const firstId = res.uploaded[0]?.document?.id;
              if (firstId) setSelectedDocId(firstId);
              await refreshCore();
            }}
            onReprocess={async (id) => {
              await api.reprocessDocument(id, {
                ocr_enabled: settings?.settings.default_ocr_enabled ?? true,
                ocr_language: settings?.settings.default_ocr_language ?? "en",
                table_extraction_enabled: settings?.settings.default_table_extraction ?? true,
              });
              await refreshCore();
            }}
            onDelete={async (id) => {
              await api.deleteDocument(id);
              if (selectedDocId === id) setSelectedDocId(null);
              await refreshCore();
            }}
            onLoadDemo={handleLoadDemo}
            search={search}
            setSearch={setSearch}
            statusFilter={statusFilter}
            setStatusFilter={setStatusFilter}
          />
        )}

        {activeTab === "explorer" && <DocumentExplorerView detail={docDetail} />}

        {activeTab === "tables" && <TableExplorerView tables={tables} />}

        {activeTab === "extraction" && (
          <ExtractionWorkspaceView
            detail={docDetail}
            settings={settings}
            onRunExtraction={async (payload) => {
              if (!selectedDocId) return;
              setErrorBanner(null);
              await api.runExtraction(selectedDocId, payload);
              await refreshDetail(selectedDocId);
              await refreshCore();
            }}
          />
        )}

        {activeTab === "validation" && (
          <ValidationReviewView
            detail={docDetail}
            onSubmitCorrection={async (fieldPath, correctedValue, note) => {
              if (!selectedDocId) return;
              await api.submitCorrection(selectedDocId, {
                field_path: fieldPath,
                corrected_value: correctedValue,
                reviewer_note: note,
              });
              await refreshDetail(selectedDocId);
              await refreshCore();
            }}
          />
        )}

        {activeTab === "pipeline" && <PipelineView detail={docDetail} />}

        {activeTab === "evaluation" && (
          <EvaluationView
            evaluation={evaluation}
            extractionEvaluation={extractionEvaluation}
            running={runningEval}
            runningExtraction={runningExtEval}
            onRunEvaluation={async () => {
              setRunningEval(true);
              setErrorBanner(null);
              try {
                const res = await api.runEvaluation();
                setEvaluation(res);
              } catch (err) {
                setErrorBanner(err instanceof Error ? err.message : "Evaluation failed");
              } finally {
                setRunningEval(false);
              }
            }}
            onRunExtractionEvaluation={async () => {
              setRunningExtEval(true);
              setErrorBanner(null);
              try {
                const res = await api.runExtractionEvaluation();
                setExtractionEvaluation(res);
              } catch (err) {
                setErrorBanner(err instanceof Error ? err.message : "Extraction evaluation failed");
              } finally {
                setRunningExtEval(false);
              }
            }}
          />
        )}

        {activeTab === "settings" && (
          <SettingsHistoryView
            settings={settings}
            jobs={jobs}
            onUpdateSettings={async (payload) => {
              const updated = await api.updateSettings(payload);
              setSettings(updated);
            }}
            onVerifyProvider={(provider) => api.verifyProvider(provider)}
            onRetryJob={async (jobId) => {
              await api.retryJob(jobId);
              await refreshCore();
            }}
          />
        )}
      </main>
    </div>
  );
}
