export type NavTab =
  | "overview"
  | "library"
  | "explorer"
  | "tables"
  | "extraction"
  | "validation"
  | "pipeline"
  | "evaluation"
  | "settings";

export interface OverviewData {
  total_documents: number;
  processed_documents: number;
  ocr_processed_documents: number;
  extracted_tables: number;
  failed_jobs: number;
  pending_jobs: number;
  document_type_distribution: Record<string, number>;
}

export interface DocumentSummary {
  id: string;
  filename: string;
  sha256: string;
  file_size: number;
  format: string;
  page_count: number;
  status: string;
  ocr_used: boolean;
  ocr_performed?: boolean;
  ocr_enabled?: boolean;
  table_count: number;
  figure_count: number;
  processing_duration_ms: number;
  predicted_category: string;
  error_message: string;
  created_at: string;
  updated_at: string;
}

export interface LayoutItem {
  order: number;
  label: string;
  text: string;
  page_number: number | null;
  bbox: { l: number; t: number; r: number; b: number; coord_origin?: string } | null;
}

export interface ExtractedTable {
  document_id?: string;
  filename?: string;
  table_index: number;
  page_number: number | null;
  bbox: { l: number; t: number; r: number; b: number } | null;
  headers: string[];
  rows: string[][];
  row_count: number;
  col_count: number;
  markdown: string;
}

export interface ExtractedFieldEntry {
  value: unknown;
  source_excerpt: string | null;
  page_number: number | null;
  validation_status: "verified" | "unverified" | "missing" | "conflicting" | "human_reviewed";
  validation_note: string;
  original_value?: unknown;
}

export interface ValidationIssue {
  field: string;
  severity: "info" | "warning" | "error";
  type: string;
  message: string;
}

export interface PipelineStepTrace {
  agent: string;
  status: string;
  duration_ms: number;
  message: string;
}

export interface ExtractionDetail {
  id: string;
  provider: string;
  model: string;
  predicted_category: string;
  classification_explanation: string;
  classification_evidence: Array<{ excerpt?: string; page_number?: number | null }>;
  uncertainty_note: string;
  schema_name: string;
  extracted_fields: Record<string, ExtractedFieldEntry>;
  original_fields: Record<string, ExtractedFieldEntry>;
  validation_summary: {
    counts?: Record<string, number>;
    total_fields?: number;
    issues?: ValidationIssue[];
    recommended_status?: string;
  };
  pipeline_trace: PipelineStepTrace[];
  status: string;
  created_at: string;
  updated_at: string;
}

export interface DocumentDetailResponse {
  document: DocumentSummary & {
    ocr_enabled: boolean;
    ocr_language: string;
    markdown_content: string;
    plain_text: string;
    layout: {
      items?: LayoutItem[];
      pages?: Array<{ page_number: number; text: string; width?: number | null; height?: number | null }>;
      figures?: Array<{ figure_index: number; page_number: number | null; caption: string }>;
    };
    tables: ExtractedTable[];
    warnings: string[];
  };
  extraction: ExtractionDetail | null;
  corrections: Array<{
    id: string;
    field_path: string;
    original_value_json: string;
    corrected_value_json: string;
    reviewer_note: string;
    created_at: string;
  }>;
}

export interface JobRecord {
  id: string;
  document_id: string;
  filename?: string;
  format?: string;
  status: string;
  progress: number;
  current_stage: string;
  attempt_count: number;
  error_message: string;
  created_at: string;
  completed_at: string | null;
}

export interface AppSettingsResponse {
  settings: {
    ai_consent_granted: boolean;
    default_ocr_enabled: boolean;
    default_ocr_language: string;
    default_table_extraction: boolean;
    default_provider: string;
    groq_model: string;
    gemini_model: string;
  };
  providers: {
    groq: { configured: boolean; model: string };
    gemini: { configured: boolean; model: string };
  };
  limits: {
    max_file_size_mb: number;
    max_pages: number;
    max_workers: number;
  };
}

export interface EvaluationResponse {
  id?: string;
  run_type?: string;
  metrics: {
    evaluation_mode: string;
    total_documents: number;
    conversion_success_rate: number;
    avg_ocr_cer: number | null;
    avg_ocr_accuracy: number | null;
    avg_table_cell_accuracy: number | null;
    avg_processing_latency_ms: number;
  };
  details: {
    documents: Array<{
      filename: string;
      success: boolean;
      partial: boolean;
      format: string;
      page_count: number;
      ocr_enabled?: boolean;
      ocr_performed?: boolean;
      ocr_used: boolean;
      tables_detected: number;
      duration_ms: number;
      ocr_cer: number | null;
      table_cell_accuracy: number | null;
      error: string;
    }>;
  };
  created_at?: string;
}

export interface ExtractionEvaluationResponse {
  id?: string;
  run_type?: string;
  metrics: {
    classification_accuracy: number;
    precision: number;
    recall: number;
    f1: number;
    exact_match_accuracy: number;
    normalized_match_accuracy: number;
    missing_field_identification_rate: number | null;
    evidence_validation_accuracy: number | null;
    evaluated_documents: number;
  };
  details: {
    documents: Array<{
      filename: string;
      predicted_category: string;
      expected_category: string;
      field_accuracy: number;
    }>;
  };
  created_at?: string;
}
