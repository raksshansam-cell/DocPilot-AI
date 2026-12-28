import { useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  Download,
  FileText,
  FolderOpen,
  RefreshCw,
  Search,
  Trash2,
  Upload,
} from "lucide-react";
import type { DocumentDetailResponse, DocumentSummary, ExtractedTable, OverviewData } from "../types";

export function OverviewView({
  overview,
  onNavigateLibrary,
  onLoadDemo,
  loadingDemo,
}: {
  overview: OverviewData | null;
  onNavigateLibrary: () => void;
  onLoadDemo: () => void;
  loadingDemo: boolean;
}) {
  if (!overview) return <div className="card">Loading overview...</div>;
  const distEntries = Object.entries(overview.document_type_distribution || {});

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">System Overview</h1>
          <p className="page-subtitle">Real-time document processing, OCR, and extraction metrics</p>
        </div>
        <div style={{ display: "flex", gap: 10 }}>
          <button className="btn" onClick={onLoadDemo} disabled={loadingDemo}>
            <FolderOpen size={16} /> {loadingDemo ? "Loading Demo..." : "Load 11 Demo Documents"}
          </button>
          <button className="btn btn-primary" onClick={onNavigateLibrary}>
            <Upload size={16} /> Upload Documents
          </button>
        </div>
      </div>

      <div className="card-grid">
        <div className="card">
          <div className="stat-label">Total Documents</div>
          <div className="stat-value">{overview.total_documents}</div>
        </div>
        <div className="card">
          <div className="stat-label">Processed Documents</div>
          <div className="stat-value">{overview.processed_documents}</div>
        </div>
        <div className="card">
          <div className="stat-label">OCR-Processed</div>
          <div className="stat-value">{overview.ocr_processed_documents}</div>
        </div>
        <div className="card">
          <div className="stat-label">Extracted Tables</div>
          <div className="stat-value">{overview.extracted_tables}</div>
        </div>
        <div className="card">
          <div className="stat-label">Pending / Failed Jobs</div>
          <div className="stat-value">
            {overview.pending_jobs} / {overview.failed_jobs}
          </div>
        </div>
      </div>

      <div className="card">
        <h3 style={{ marginTop: 0 }}>Document Type Distribution</h3>
        {distEntries.length === 0 ? (
          <p style={{ color: "var(--text-muted)" }}>No documents uploaded yet. Load the demo dataset or upload files.</p>
        ) : (
          <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
            {distEntries.map(([cat, count]) => (
              <div
                key={cat}
                style={{
                  padding: "10px 16px",
                  borderRadius: 8,
                  background: "var(--surface-alt)",
                  border: "1px solid var(--border)",
                }}
              >
                <div style={{ fontSize: "0.78rem", color: "var(--text-muted)", textTransform: "uppercase" }}>
                  {cat.replace("_", " ")}
                </div>
                <div style={{ fontSize: "1.25rem", fontWeight: 700 }}>{count}</div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export function DocumentLibraryView({
  documents,
  selectedDocId,
  onSelectDoc,
  onUpload,
  onReprocess,
  onDelete,
  onLoadDemo,
  search,
  setSearch,
  statusFilter,
  setStatusFilter,
}: {
  documents: DocumentSummary[];
  selectedDocId: string | null;
  onSelectDoc: (id: string) => void;
  onUpload: (files: File[], opts: { ocr_enabled: boolean; ocr_language: string; table_extraction_enabled: boolean }) => Promise<void>;
  onReprocess: (id: string) => Promise<void>;
  onDelete: (id: string) => Promise<void>;
  onLoadDemo: () => Promise<void>;
  search: string;
  setSearch: (v: string) => void;
  statusFilter: string;
  setStatusFilter: (v: string) => void;
}) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);
  const [ocrEnabled, setOcrEnabled] = useState(true);
  const [ocrLang, setOcrLang] = useState("en");
  const [tableEnabled, setTableEnabled] = useState(true);
  const [uploading, setUploading] = useState(false);

  const handleFiles = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    setUploading(true);
    try {
      await onUpload(Array.from(fileList), {
        ocr_enabled: ocrEnabled,
        ocr_language: ocrLang,
        table_extraction_enabled: tableEnabled,
      });
    } finally {
      setUploading(false);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Document Library</h1>
          <p className="page-subtitle">Upload PDFs, scanned images, DOCX, PPTX, or XLSX for Docling conversion</p>
        </div>
        <button className="btn" onClick={onLoadDemo}>
          <FolderOpen size={16} /> Load Demo Dataset
        </button>
      </div>

      <div
        className={`dropzone ${dragging ? "dragging" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          void handleFiles(e.dataTransfer.files);
        }}
        onClick={() => fileInputRef.current?.click()}
      >
        <input
          ref={fileInputRef}
          type="file"
          multiple
          accept=".pdf,.docx,.pptx,.xlsx,.png,.jpg,.jpeg"
          style={{ display: "none" }}
          onChange={(e) => void handleFiles(e.target.files)}
        />
        <Upload size={26} color="#2563eb" />
        <div style={{ fontWeight: 600, marginTop: 8 }}>
          {uploading ? "Uploading and queueing jobs..." : "Drop documents here or click to browse"}
        </div>
        <div style={{ fontSize: "0.82rem", color: "var(--text-muted)", marginTop: 4 }}>
          Supports Digital & Scanned PDF, DOCX, PPTX, XLSX, PNG, JPEG (SHA-256 deduplicated)
        </div>
        <div
          style={{ display: "flex", gap: 16, justifyContent: "center", marginTop: 12, flexWrap: "wrap" }}
          onClick={(e) => e.stopPropagation()}
        >
          <label style={{ fontSize: "0.82rem", display: "flex", alignItems: "center", gap: 6 }}>
            <input type="checkbox" checked={ocrEnabled} onChange={(e) => setOcrEnabled(e.target.checked)} />
            Enable OCR
          </label>
          <label style={{ fontSize: "0.82rem", display: "flex", alignItems: "center", gap: 6 }}>
            <input type="checkbox" checked={tableEnabled} onChange={(e) => setTableEnabled(e.target.checked)} />
            Extract Tables
          </label>
          <label style={{ fontSize: "0.82rem", display: "flex", alignItems: "center", gap: 6 }}>
            OCR Lang:
            <input
              className="input"
              style={{ width: 64, padding: "4px 8px" }}
              value={ocrLang}
              onChange={(e) => setOcrLang(e.target.value)}
            />
          </label>
        </div>
      </div>

      <div className="card">
        <div style={{ display: "flex", gap: 10, marginBottom: 14, flexWrap: "wrap" }}>
          <div style={{ position: "relative", flex: 1, minWidth: 220 }}>
            <Search size={15} style={{ position: "absolute", left: 10, top: 10, color: "#94a3b8" }} />
            <input
              className="input"
              style={{ width: "100%", paddingLeft: 32 }}
              placeholder="Search filename or extracted text..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <select className="select" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="all">All Statuses</option>
            <option value="completed">Completed</option>
            <option value="processing">Processing</option>
            <option value="needs_review">Needs Review</option>
            <option value="partially_completed">Partially Completed</option>
            <option value="failed">Failed</option>
          </select>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Filename</th>
                <th>Format</th>
                <th>Pages</th>
                <th>OCR</th>
                <th>Tables</th>
                <th>Category</th>
                <th>Status</th>
                <th>Latency</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {documents.length === 0 ? (
                <tr>
                  <td colSpan={9} style={{ textAlign: "center", color: "var(--text-muted)", padding: 24 }}>
                    No documents match your filter.
                  </td>
                </tr>
              ) : (
                documents.map((doc) => (
                  <tr
                    key={doc.id}
                    style={{ background: doc.id === selectedDocId ? "#eff6ff" : undefined }}
                  >
                    <td>
                      <button
                        className="btn"
                        style={{ border: "none", padding: 0, background: "transparent", fontWeight: 600, color: "#1d4ed8" }}
                        onClick={() => onSelectDoc(doc.id)}
                      >
                        <FileText size={15} /> {doc.filename}
                      </button>
                    </td>
                    <td>{doc.format.toUpperCase()}</td>
                    <td>{doc.page_count}</td>
                    <td>
                      {doc.ocr_performed ?? doc.ocr_used
                        ? "Performed"
                        : doc.ocr_enabled
                        ? "Enabled (Not Needed)"
                        : "Disabled"}
                    </td>
                    <td>{doc.table_count}</td>
                    <td>{doc.predicted_category.replace("_", " ")}</td>
                    <td>
                      <span className={`badge badge-${doc.status}`}>{doc.status.replace("_", " ")}</span>
                    </td>
                    <td>{Math.round(doc.processing_duration_ms)} ms</td>
                    <td>
                      <div style={{ display: "flex", gap: 6 }}>
                        <button className="btn" title="Reprocess" onClick={() => void onReprocess(doc.id)}>
                          <RefreshCw size={14} />
                        </button>
                        <button className="btn btn-danger" title="Delete" onClick={() => void onDelete(doc.id)}>
                          <Trash2 size={14} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function DocumentExplorerView({ detail }: { detail: DocumentDetailResponse | null }) {
  const [viewMode, setViewMode] = useState<"markdown" | "text" | "layout">("markdown");
  const [previewMode, setPreviewMode] = useState<"image" | "pdf">("image");
  const [activePage, setActivePage] = useState<number>(1);
  const [selectedPageFilter, setSelectedPageFilter] = useState<number | "all">("all");
  const [highlightQuery, setHighlightQuery] = useState("");
  const [selectedLayoutOrder, setSelectedLayoutOrder] = useState<number | null>(null);

  if (!detail) {
    return (
      <div className="card">
        Select a document from the Library to inspect its original preview, Markdown, and layout provenance.
      </div>
    );
  }

  const { document: doc } = detail;
  const totalPages = Math.max(1, doc.page_count || 1);
  const currentPage = Math.min(activePage, totalPages);
  const pages = doc.layout?.pages || [];
  const currentPageMeta = pages.find((p) => p.page_number === currentPage);
  const allLayoutItems = doc.layout?.items || [];
  const layoutItems = allLayoutItems.filter(
    (item) => selectedPageFilter === "all" || item.page_number === selectedPageFilter
  );
  const activePageBoxes = allLayoutItems.filter(
    (item) => item.page_number === currentPage && item.bbox != null
  );
  const pageText =
    selectedPageFilter === "all"
      ? doc.plain_text
      : pages.find((p) => p.page_number === selectedPageFilter)?.text || "";

  const fmt = doc.format.toLowerCase();
  const isPdf = fmt === "pdf";
  const isImage = ["png", "jpg", "jpeg"].includes(fmt);
  const isPreviewable = isPdf || isImage;

  const computeBboxStyle = (
    bbox: { l: number; t: number; r: number; b: number; coord_origin?: string },
    pageW?: number | null,
    pageH?: number | null
  ): React.CSSProperties | null => {
    const w = pageW || 612;
    const h = pageH || 792;
    const leftPct = (Math.min(bbox.l, bbox.r) / w) * 100;
    const widthPct = (Math.abs(bbox.r - bbox.l) / w) * 100;
    const isBottomLeft = (bbox.coord_origin || "BOTTOMLEFT").toUpperCase() === "BOTTOMLEFT";
    const topCoord = isBottomLeft ? h - Math.max(bbox.t, bbox.b) : Math.min(bbox.t, bbox.b);
    const topPct = (topCoord / h) * 100;
    const heightPct = (Math.abs(bbox.t - bbox.b) / h) * 100;
    return {
      position: "absolute",
      left: `${Math.max(0, leftPct)}%`,
      top: `${Math.max(0, topPct)}%`,
      width: `${Math.min(100, widthPct)}%`,
      height: `${Math.min(100, heightPct)}%`,
      pointerEvents: "auto",
      cursor: "pointer",
    };
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">{doc.filename}</h1>
          <p className="page-subtitle">
            {doc.format.toUpperCase()} • {doc.page_count} page(s) • OCR:{" "}
            {doc.ocr_performed ?? doc.ocr_used
              ? "Performed"
              : doc.ocr_enabled
              ? "Enabled (Not Needed)"
              : "Disabled"}{" "}
            • SHA-256: {doc.sha256.slice(0, 12)}...
          </p>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <a className="btn" href={`/api/documents/${doc.id}/export/markdown`} download>
            <Download size={14} /> Markdown
          </a>
          <a className="btn" href={`/api/documents/${doc.id}/export/docling_json`} download>
            <Download size={14} /> Docling JSON
          </a>
          <a className="btn" href={`/api/documents/${doc.id}/export/report`} download>
            <Download size={14} /> Report
          </a>
        </div>
      </div>

      <div className="split-grid">
        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10, flexWrap: "wrap", gap: 8 }}>
            <h3 style={{ margin: 0 }}>Original Document Preview</h3>
            {isPdf && (
              <div style={{ display: "flex", gap: 6 }}>
                <button
                  className={`btn ${previewMode === "image" ? "btn-primary" : ""}`}
                  onClick={() => setPreviewMode("image")}
                >
                  Page Image + BBox
                </button>
                <button
                  className={`btn ${previewMode === "pdf" ? "btn-primary" : ""}`}
                  onClick={() => setPreviewMode("pdf")}
                >
                  Embedded PDF
                </button>
              </div>
            )}
          </div>

          {isPreviewable && (previewMode === "image" || isImage) && (
            <div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                  <button
                    className="btn"
                    disabled={currentPage <= 1}
                    onClick={() => setActivePage((p) => Math.max(1, p - 1))}
                  >
                    Prev
                  </button>
                  <span style={{ fontSize: "0.84rem" }}>
                    Page {currentPage} of {totalPages}
                  </span>
                  <button
                    className="btn"
                    disabled={currentPage >= totalPages}
                    onClick={() => setActivePage((p) => Math.min(totalPages, p + 1))}
                  >
                    Next
                  </button>
                </div>
                <span style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                  {activePageBoxes.length} layout box(es)
                </span>
              </div>

              <div
                style={{
                  position: "relative",
                  display: "inline-block",
                  width: "100%",
                  border: "1px solid var(--border)",
                  borderRadius: 8,
                  overflow: "hidden",
                  background: "#ffffff",
                }}
              >
                <img
                  src={`/api/documents/${doc.id}/pages/${currentPage}/image`}
                  alt={`${doc.filename} page ${currentPage}`}
                  style={{ display: "block", width: "100%", height: "auto" }}
                />
                {activePageBoxes.map((item) => {
                  if (!item.bbox) return null;
                  const style = computeBboxStyle(item.bbox, currentPageMeta?.width, currentPageMeta?.height);
                  if (!style) return null;
                  const isHighlighted =
                    selectedLayoutOrder === item.order ||
                    (highlightQuery.trim().length > 0 &&
                      item.text.toLowerCase().includes(highlightQuery.toLowerCase()));
                  return (
                    <div
                      key={item.order}
                      title={`${item.label}: ${item.text.slice(0, 80)}`}
                      onClick={() => {
                        setSelectedLayoutOrder(item.order);
                        setViewMode("layout");
                      }}
                      style={{
                        ...style,
                        border: isHighlighted ? "2px solid #dc2626" : "1px solid rgba(37, 99, 235, 0.35)",
                        background: isHighlighted ? "rgba(250, 204, 21, 0.28)" : "rgba(37, 99, 235, 0.05)",
                      }}
                    />
                  );
                })}
              </div>
            </div>
          )}

          {isPdf && previewMode === "pdf" && (
            <iframe
              src={`/api/documents/${doc.id}/file#page=${currentPage}`}
              title={doc.filename}
              style={{ width: "100%", height: 560, border: "1px solid var(--border)", borderRadius: 8 }}
            />
          )}

          {!isPreviewable && (
            <div className="alert alert-info">
              Direct browser preview is available for PDF and image files. Use the Markdown / Layout panels for{" "}
              {doc.format.toUpperCase()} inspection.
            </div>
          )}
        </div>

        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between", gap: 8, marginBottom: 12, flexWrap: "wrap" }}>
            <div style={{ display: "flex", gap: 6 }}>
              <button
                className={`btn ${viewMode === "markdown" ? "btn-primary" : ""}`}
                onClick={() => setViewMode("markdown")}
              >
                Markdown
              </button>
              <button
                className={`btn ${viewMode === "text" ? "btn-primary" : ""}`}
                onClick={() => setViewMode("text")}
              >
                Plain Text
              </button>
              <button
                className={`btn ${viewMode === "layout" ? "btn-primary" : ""}`}
                onClick={() => setViewMode("layout")}
              >
                Layout & BBox ({layoutItems.length})
              </button>
            </div>
            <select
              className="select"
              value={selectedPageFilter}
              onChange={(e) => {
                const val = e.target.value === "all" ? "all" : Number(e.target.value);
                setSelectedPageFilter(val);
                if (typeof val === "number") setActivePage(val);
              }}
            >
              <option value="all">All Pages</option>
              {Array.from({ length: totalPages }, (_, i) => i + 1).map((p) => (
                <option key={p} value={p}>
                  Page {p}
                </option>
              ))}
            </select>
          </div>

          <input
            className="input"
            style={{ width: "100%", marginBottom: 10 }}
            placeholder="Search / highlight source phrase on page & layout..."
            value={highlightQuery}
            onChange={(e) => setHighlightQuery(e.target.value)}
          />

          {viewMode === "markdown" && (
            <div className="markdown-body" style={{ maxHeight: 500, overflowY: "auto" }}>
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{doc.markdown_content || "_No content_"}</ReactMarkdown>
            </div>
          )}

          {viewMode === "text" && (
            <pre
              style={{
                whiteSpace: "pre-wrap",
                fontSize: "0.82rem",
                maxHeight: 500,
                overflowY: "auto",
                background: "var(--surface-alt)",
                padding: 12,
                borderRadius: 8,
              }}
            >
              {pageText || "No text extracted."}
            </pre>
          )}

          {viewMode === "layout" && (
            <div style={{ maxHeight: 500, overflowY: "auto" }}>
              <table>
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Label</th>
                    <th>Page</th>
                    <th>BBox</th>
                    <th>Text</th>
                  </tr>
                </thead>
                <tbody>
                  {layoutItems.map((it) => {
                    const isSelected =
                      selectedLayoutOrder === it.order ||
                      (highlightQuery.trim().length > 0 &&
                        it.text.toLowerCase().includes(highlightQuery.toLowerCase()));
                    return (
                      <tr
                        key={it.order}
                        onClick={() => {
                          setSelectedLayoutOrder(it.order);
                          if (it.page_number) setActivePage(it.page_number);
                        }}
                        style={{
                          cursor: "pointer",
                          background: isSelected ? "#fef9c3" : undefined,
                        }}
                      >
                        <td>{it.order}</td>
                        <td>{it.label}</td>
                        <td>{it.page_number ?? "-"}</td>
                        <td style={{ fontSize: "0.75rem" }}>
                          {it.bbox ? `${it.bbox.l}, ${it.bbox.t}, ${it.bbox.r}, ${it.bbox.b}` : "-"}
                        </td>
                        <td>{it.text}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export function TableExplorerView({ tables }: { tables: ExtractedTable[] }) {
  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Table Explorer</h1>
          <p className="page-subtitle">Interactive preview and CSV export of Docling-extracted tables</p>
        </div>
      </div>

      {tables.length === 0 ? (
        <div className="card">No tables extracted yet. Upload or process documents containing tables.</div>
      ) : (
        tables.map((tbl, idx) => (
          <div className="card" key={`${tbl.document_id}-${tbl.table_index}-${idx}`} style={{ marginBottom: 16 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
              <div>
                <strong>{tbl.filename}</strong> — Table #{tbl.table_index + 1} (Page {tbl.page_number ?? "?"})
                <span style={{ marginLeft: 10, fontSize: "0.8rem", color: "var(--text-muted)" }}>
                  {tbl.row_count} rows × {tbl.col_count} cols
                </span>
              </div>
              {tbl.document_id && (
                <a
                  className="btn"
                  href={`/api/documents/${tbl.document_id}/export/table_csv?table_index=${tbl.table_index}`}
                  download
                >
                  <Download size={14} /> Export CSV
                </a>
              )}
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    {tbl.headers.map((h, i) => (
                      <th key={i}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {tbl.rows.map((row, rIdx) => (
                    <tr key={rIdx}>
                      {row.map((cell, cIdx) => (
                        <td key={cIdx}>{cell}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ))
      )}
    </div>
  );
}
