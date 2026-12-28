# DocPilot AI — Intelligent Document Processing & Document Intelligence System

> **Independent Application Notice:** DocPilot AI is an independent full-stack application built on top of the official [Docling](https://github.com/docling-project/docling) library. It does not copy or modify the Docling reference repository and preserves all applicable third-party MIT attribution.

## Project Overview & Problem Statement

Organizations receive high volumes of unstructured business documents—digital invoices, scanned image-only PDFs, receipts, resumes, contracts, financial reports, purchase orders, and presentations. Manual data entry is slow and error-prone, while naive LLM-only extraction invents missing values, fails on scanned pages, and lacks arithmetic or provenance verification.

**DocPilot AI** solves this by combining deterministic document understanding (**Docling** + **RapidOCR** on CPU) with a bounded 10-agent **LangGraph** workflow, **Pydantic** extraction schemas, **evidence & arithmetic consistency validation**, **human-in-the-loop review**, and **formula-safe exports**.

## Architecture

```mermaid
flowchart LR
    UI["React + TypeScript + Vite<br/>(127.0.0.1:5173)"] -->|REST /api/*| API["FastAPI Backend<br/>(127.0.0.1:8000)"]
    API --> SEC["Security & Privacy Guards<br/>(Magic Bytes, Zip Limits, Consent)"]
    API --> JOBS["Bounded Job Manager<br/>(SQLite Persistence)"]
    JOBS --> LG["LangGraph 10-Agent Pipeline"]
    LG --> DOC["Docling Engine + RapidOCR<br/>(PDF, DOCX, PPTX, XLSX, PNG, JPEG)"]
    LG --> AI["AI Provider Manager<br/>(Groq / Gemini + Fallback)"]
    LG --> VAL["Evidence & Consistency Validator<br/>(Excerpts, Pages, Invoice Math)"]
    API --> EXP["Export Engine<br/>(JSON, MD, TXT, Formula-Safe CSV, Report)"]
```

## Key Features

- **Real Document Processing (Docling)**: Digital PDF, scanned image-only PDF, PNG, JPEG, DOCX, PPTX, and XLSX conversion with reading-order preservation, headings, paragraphs, table structure recognition, figures/captions, page & bounding-box provenance, and SHA-256 duplicate detection.
- **Real CPU-Compatible OCR**: Automatic full-page OCR detection via `pypdfium2` text-layer inspection and `RapidOcrOptions` (`rapidocr-onnxruntime`) for scanned PDFs and images.
- **AI-Powered Classification & Extraction**: Classifies into `invoice`, `resume`, `contract`, `financial_report`, `technical_report`, `purchase_order`, or `other` with explanations, supporting evidence, and qualitative uncertainty notes (never misrepresented as calibrated probabilities).
- **Pydantic Schemas + Custom Fields**: Dedicated schemas for all 6 business document types plus user-defined custom extraction fields. Missing values remain `null` / `missing`.
- **Evidence & Consistency Validation**: Verifies source excerpts against converted document text, validates page bounds, flags unsupported values, checks invoice arithmetic (`qty * unit_price = amount`, `line_items = subtotal`, `subtotal + tax = total`), date ordering, and currency consistency.
- **Bounded 10-Agent LangGraph Pipeline**:
  1. Supervisor Agent
  2. Document Validation Agent
  3. Document Conversion Agent
  4. OCR and Layout Processing Agent
  5. Classification Agent
  6. Schema Selection Agent
  7. Information Extraction Agent
  8. Evidence Validation Agent
  9. Consistency Checking Agent
  10. Export Preparation Agent
- **AI Provider Management**: Supports Groq (`openai/gpt-oss-20b`) and Gemini (`gemini-3.5-flash-lite`) with live connectivity verification, automatic fallback, exponential backoff with jitter, `Retry-After` handling, truncated response detection, and API key redaction.
- **Human Review & Exports**: Inline manual corrections preserve original AI extractions in SQLite; exports include Docling JSON, Markdown, plain text, extracted JSON, table CSV, extraction CSV (with formula-injection protection), and consolidated Markdown reports.
- **9-View React Dashboard**: Overview, Document Library, Document Explorer, Table Explorer, AI Extraction Workspace, Validation & Review, LangGraph Pipeline, Evaluation, and History & Settings.

## Technology Stack

- **Backend**: Python 3.13, FastAPI, Docling (`2.159.2`), LangGraph, Pydantic v2, SQLite (WAL mode), `uv`, `pytest`, `ruff`
- **OCR & Document Generation**: `rapidocr-onnxruntime`, `pypdfium2`, `python-docx`, `python-pptx`, `openpyxl`, `reportlab`, `Pillow`
- **Frontend**: React 18, TypeScript, Vite, Lucide Icons, `react-markdown` + `remark-gfm`
- **AI Providers**: Groq (`openai/gpt-oss-20b`), Google Gemini (`gemini-3.5-flash-lite`)

## Installation & First-Run Model Caching

1. **Install Python dependencies** (uses `uv` and Python 3.13):
   ```bash
   uv sync --python 3.13
   ```
2. **Install Frontend dependencies**:
   ```bash
   cd frontend
   npm.cmd install
   cd ..
   ```
3. **Configure environment** (optional for local Docling conversion/OCR; required for live AI classification/extraction):
   ```bash
   cp .env.example .env
   # Edit .env to add GROQ_API_KEY and/or GEMINI_API_KEY if using external AI
   ```
4. **First-Run Model Download**: On the first PDF/OCR conversion, Docling automatically downloads its layout (`docling-layout-heron`), table structure (`docling-models`), and RapidOCR models into `data/model_cache/`. Subsequent runs use the local cache offline.

## Windows Git Bash Startup Commands

Start the Backend (terminal 1):
```bash
uv run uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Start the Frontend (terminal 2):
```bash
cd frontend && npm.cmd run dev
```

Open `http://127.0.0.1:5173` in your browser.

## API Endpoints

- `GET /api/health` — Service health check
- `GET /api/overview` — Dashboard summary metrics and category distribution
- `GET /api/documents` — List/filter/search documents
- `POST /api/documents/upload` — Upload single/multiple files with SHA-256 deduplication
- `POST /api/documents/load-demo` — Load the 11 synthetic demo documents
- `GET /api/documents/{doc_id}` — Full document detail, layout, tables, extraction, and corrections
- `GET /api/documents/{doc_id}/file` — Serve original file for preview
- `POST /api/documents/{doc_id}/reprocess` — Re-run Docling conversion with updated OCR/table/page options
- `DELETE /api/documents/{doc_id}` — Delete document and stored file
- `GET /api/jobs` & `POST /api/jobs/{job_id}/retry` — Job status history and retry
- `POST /api/documents/{doc_id}/extract` — Run LangGraph AI classification & extraction (consent-gated)
- `POST /api/documents/{doc_id}/corrections` — Submit human-reviewed field correction
- `GET /api/documents/{doc_id}/export/{export_type}` — Export `docling_json`, `markdown`, `plain_text`, `extracted_json`, `table_csv`, `extraction_csv`, or `report`
- `GET /api/tables` — List all extracted tables across documents
- `GET /api/settings` & `PUT /api/settings` — Manage OCR defaults, provider settings, and AI consent
- `POST /api/providers/verify/{provider}` — Live connectivity test for `groq` or `gemini`
- `GET /api/evaluation/latest` & `POST /api/evaluation/run` — Run and inspect reproducible benchmarks

## Demonstration Dataset & Actual Benchmark Results

The tracked dataset in `data/demo/` contains 11 original fictional documents and `data/demo/ground_truth.json`:
- 2 digital PDF invoices (`invoice_01_northstar_cloud.pdf`, `invoice_02_bluecrest_logistics.pdf`)
- 1 scanned image-only PDF invoice (`invoice_03_scanned_veridian.pdf`)
- 1 scanned PNG receipt (`scanned_receipt_note.png`)
- 1 DOCX resume (`resume_elena_vance.docx`)
- 1 PDF contract (`contract_horizon_msa.pdf`)
- 1 PDF financial report (`financial_report_q4_solaris.pdf`)
- 1 PDF technical report (`technical_report_turbine_v2.pdf`)
- 1 XLSX purchase order (`purchase_order_aurora_4419.xlsx`)
- 1 PDF with multiple complex tables (`complex_tables_benchmark.pdf`)
- 1 PPTX presentation (`quarterly_ops_deck.pptx`)

### Measured Deterministic CPU Benchmark (`run_deterministic_evaluation`)

| Metric | Measured Result |
| --- | --- |
| Total Documents Evaluated | 11 |
| Conversion Success Rate | **100.0%** (11/11) |
| OCR Performed On | `invoice_03_scanned_veridian.pdf`, `scanned_receipt_note.png` (2/11; 9 digital docs skipped OCR) |
| Average OCR Character Error Rate (CER) | **0.0146** (`0.0293` scanned PDF, `0.0000` PNG) |
| Average OCR Accuracy (`1 - CER`) | **98.53%** |
| Average Table Cell Accuracy | **97.27%** (`100.0%` across all 4 PDF table docs; `86.36%` XLSX) |
| Average Processing Latency (CPU) | **3298.35 ms** |

### Measured Live LLM Extraction Benchmark (`evaluate_extraction_predictions`)

Verified live against **Groq (`openai/gpt-oss-20b`)** and **Gemini (`gemini-3.5-flash-lite`)** across all 11 demonstration documents (kept strictly separate from deterministic OCR metrics):

| Metric | Measured Result |
| --- | --- |
| Evaluated Documents | 11 |
| Classification Accuracy | **90.91%** (10/11) |
| Precision | **61.90%** (`0.6190`) |
| Recall | **60.94%** (`0.6094`) |
| F1 Score | **61.42%** (`0.6142`) |
| Exact-Match Accuracy | **60.94%** (`0.6094`) |
| Normalized-Match Accuracy | **60.94%** (`0.6094`) |
| Missing-Field Identification Rate | **61.90%** (`0.6190`) |
| Evidence Validation Accuracy | **100.0%** (`1.0000`) |

*Note: Exact/normalized field match scores reflect strict string comparison against `ground_truth.json` (e.g., structured objects/arrays or numeric formatting differences such as `3500` vs `3500.00` count as mismatches).*

## Security & Privacy

- **Localhost-Only Default**: Backend binds to `127.0.0.1:8000` and Frontend to `127.0.0.1:5173`.
- **Upload & Archive Validation**: Validates extensions, file sizes, magic-byte signatures, path traversal (`safe_resolve_path`), and OOXML ZIP archive expansion/entry/zip-slip limits.
- **Explicit External AI Consent**: Document conversion, OCR, and table extraction run 100% locally without API keys. External AI calls are blocked (`HTTP 403`) until the user explicitly grants consent.
- **Prompt Injection & XSS Resistance**: Document text is wrapped in `<untrusted_document_data>` delimiters; Markdown is rendered safely via `react-markdown`.
- **CSV Formula Injection & Secret Redaction**: Spreadsheet exports prefix `=`, `+`, `-`, `@`, `\t`, `\r` with `'`; API keys are redacted from logs and error responses.

## Known Limitations

- First-run PDF/OCR execution requires internet access once to download Docling and RapidOCR models into `data/model_cache/`.
- Live Groq/Gemini classification and extraction require user-supplied API keys in `.env` and explicit consent.
- XLSX table cell accuracy (`86.36%` on `purchase_order_aurora_4419.xlsx`) reflects Docling's spreadsheet table framing when metadata rows and line-item rows share a single sheet.
- Strict string-level field comparison in `evaluate_extraction_predictions` penalizes valid numeric/list formatting differences (e.g. `3500` vs `3500.00` or structured work-experience objects vs single summary strings).

## Third-Party Attribution

DocPilot AI is built on top of **Docling** ([https://github.com/docling-project/docling](https://github.com/docling-project/docling)), licensed under the **MIT License** (Copyright The Docling Contributors). See [NOTICE](NOTICE) for full license text.
