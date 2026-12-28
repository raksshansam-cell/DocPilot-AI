"""SQLite persistence layer for DocPilot AI."""

import json
import sqlite3
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def utc_now_iso() -> str:
    """Return ISO-8601 UTC timestamp string."""
    return datetime.now(UTC).isoformat()


class Database:
    """Thread-safe SQLite database wrapper."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_schema()

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Yield a SQLite connection with row_factory and WAL mode."""
        with self._lock:
            conn = sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _init_schema(self) -> None:
        with self.connection() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    file_size INTEGER NOT NULL,
                    mime_type TEXT NOT NULL,
                    format TEXT NOT NULL,
                    page_count INTEGER DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'uploaded',
                    ocr_used INTEGER DEFAULT 0,
                    ocr_enabled INTEGER DEFAULT 1,
                    ocr_language TEXT DEFAULT 'en',
                    table_extraction_enabled INTEGER DEFAULT 1,
                    table_count INTEGER DEFAULT 0,
                    figure_count INTEGER DEFAULT 0,
                    markdown_content TEXT DEFAULT '',
                    plain_text TEXT DEFAULT '',
                    docling_json TEXT DEFAULT '{}',
                    layout_json TEXT DEFAULT '{}',
                    tables_json TEXT DEFAULT '[]',
                    warnings_json TEXT DEFAULT '[]',
                    error_message TEXT DEFAULT '',
                    processing_duration_ms REAL DEFAULT 0.0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_documents_sha256 ON documents(sha256);
                CREATE INDEX IF NOT EXISTS idx_documents_status ON documents(status);

                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'queued',
                    progress INTEGER DEFAULT 0,
                    current_stage TEXT DEFAULT 'queued',
                    attempt_count INTEGER DEFAULT 0,
                    max_attempts INTEGER DEFAULT 2,
                    error_message TEXT DEFAULT '',
                    started_at TEXT,
                    completed_at TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_jobs_document_id ON jobs(document_id);

                CREATE TABLE IF NOT EXISTS extractions (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    predicted_category TEXT NOT NULL,
                    classification_explanation TEXT DEFAULT '',
                    classification_evidence_json TEXT DEFAULT '[]',
                    uncertainty_note TEXT DEFAULT '',
                    schema_name TEXT NOT NULL,
                    extracted_fields_json TEXT DEFAULT '{}',
                    original_fields_json TEXT DEFAULT '{}',
                    validation_summary_json TEXT DEFAULT '{}',
                    pipeline_trace_json TEXT DEFAULT '[]',
                    status TEXT NOT NULL DEFAULT 'completed',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_extractions_document_id ON extractions(document_id);

                CREATE TABLE IF NOT EXISTS corrections (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL,
                    extraction_id TEXT NOT NULL,
                    field_path TEXT NOT NULL,
                    original_value_json TEXT,
                    corrected_value_json TEXT,
                    reviewer_note TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE CASCADE,
                    FOREIGN KEY(extraction_id) REFERENCES extractions(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS settings_state (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS evaluations (
                    id TEXT PRIMARY KEY,
                    run_type TEXT NOT NULL,
                    metrics_json TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            defaults = {
                "ai_consent_granted": "false",
                "default_ocr_enabled": "true",
                "default_ocr_language": "en",
                "default_table_extraction": "true",
                "default_provider": "groq",
                "groq_model": "openai/gpt-oss-20b",
                "gemini_model": "gemini-3.5-flash-lite",
            }
            now = utc_now_iso()
            for key, val in defaults.items():
                conn.execute(
                    "INSERT OR IGNORE INTO settings_state (key, value, updated_at) VALUES (?, ?, ?)",
                    (key, val, now),
                )

    def get_settings_map(self) -> dict[str, str]:
        with self.connection() as conn:
            rows = conn.execute("SELECT key, value FROM settings_state").fetchall()
            return {row["key"]: row["value"] for row in rows}

    def update_setting(self, key: str, value: str) -> None:
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO settings_state (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
                """,
                (key, value, utc_now_iso()),
            )

    def find_document_by_sha256(self, sha256: str) -> dict[str, Any] | None:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT * FROM documents WHERE sha256 = ? ORDER BY created_at DESC LIMIT 1",
                (sha256,),
            ).fetchone()
            return dict(row) if row else None

    def create_document(self, doc: dict[str, Any]) -> dict[str, Any]:
        now = utc_now_iso()
        doc_id = doc.get("id") or str(uuid.uuid4())
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO documents (
                    id, filename, file_path, sha256, file_size, mime_type, format,
                    status, ocr_enabled, ocr_language, table_extraction_enabled,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc_id,
                    doc["filename"],
                    doc["file_path"],
                    doc["sha256"],
                    doc["file_size"],
                    doc["mime_type"],
                    doc["format"],
                    doc.get("status", "uploaded"),
                    int(doc.get("ocr_enabled", True)),
                    doc.get("ocr_language", "en"),
                    int(doc.get("table_extraction_enabled", True)),
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
            return dict(row)

    def update_document(self, doc_id: str, **fields: Any) -> dict[str, Any] | None:
        if not fields:
            return self.get_document(doc_id)
        fields["updated_at"] = utc_now_iso()
        assignments = ", ".join(f"{k} = ?" for k in fields)
        values = list(fields.values()) + [doc_id]
        with self.connection() as conn:
            conn.execute(f"UPDATE documents SET {assignments} WHERE id = ?", values)
            row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
            return dict(row) if row else None

    def get_document(self, doc_id: str) -> dict[str, Any] | None:
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
            return dict(row) if row else None

    def list_documents(self, status: str | None = None, search: str | None = None) -> list[dict[str, Any]]:
        query = "SELECT * FROM documents WHERE 1=1"
        params: list[Any] = []
        if status and status != "all":
            query += " AND status = ?"
            params.append(status)
        if search:
            query += " AND (filename LIKE ? OR plain_text LIKE ?)"
            like = f"%{search}%"
            params.extend([like, like])
        query += " ORDER BY created_at DESC"
        with self.connection() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    def delete_document(self, doc_id: str) -> bool:
        with self.connection() as conn:
            cur = conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
            return cur.rowcount > 0

    def create_job(self, document_id: str, max_attempts: int = 2) -> dict[str, Any]:
        job_id = str(uuid.uuid4())
        now = utc_now_iso()
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO jobs (id, document_id, status, progress, current_stage, attempt_count, max_attempts, created_at)
                VALUES (?, ?, 'queued', 0, 'queued', 0, ?, ?)
                """,
                (job_id, document_id, max_attempts, now),
            )
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            return dict(row)

    def update_job(self, job_id: str, **fields: Any) -> dict[str, Any] | None:
        if not fields:
            return self.get_job(job_id)
        assignments = ", ".join(f"{k} = ?" for k in fields)
        values = list(fields.values()) + [job_id]
        with self.connection() as conn:
            conn.execute(f"UPDATE jobs SET {assignments} WHERE id = ?", values)
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            return dict(row) if row else None

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            return dict(row) if row else None

    def list_jobs(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                SELECT j.*, d.filename, d.format
                FROM jobs j
                LEFT JOIN documents d ON j.document_id = d.id
                ORDER BY j.created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def save_extraction(self, extraction: dict[str, Any]) -> dict[str, Any]:
        ext_id = extraction.get("id") or str(uuid.uuid4())
        now = utc_now_iso()
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO extractions (
                    id, document_id, provider, model, predicted_category,
                    classification_explanation, classification_evidence_json,
                    uncertainty_note, schema_name, extracted_fields_json,
                    original_fields_json, validation_summary_json,
                    pipeline_trace_json, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ext_id,
                    extraction["document_id"],
                    extraction["provider"],
                    extraction["model"],
                    extraction["predicted_category"],
                    extraction.get("classification_explanation", ""),
                    json.dumps(extraction.get("classification_evidence", [])),
                    extraction.get("uncertainty_note", ""),
                    extraction["schema_name"],
                    json.dumps(extraction.get("extracted_fields", {})),
                    json.dumps(extraction.get("original_fields", extraction.get("extracted_fields", {}))),
                    json.dumps(extraction.get("validation_summary", {})),
                    json.dumps(extraction.get("pipeline_trace", [])),
                    extraction.get("status", "completed"),
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM extractions WHERE id = ?", (ext_id,)).fetchone()
            return dict(row)

    def get_latest_extraction(self, document_id: str) -> dict[str, Any] | None:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT * FROM extractions WHERE document_id = ? ORDER BY created_at DESC LIMIT 1",
                (document_id,),
            ).fetchone()
            return dict(row) if row else None

    def list_extractions(self) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute("SELECT * FROM extractions ORDER BY created_at DESC").fetchall()
            return [dict(r) for r in rows]

    def update_extraction_fields(
        self,
        extraction_id: str,
        extracted_fields: dict[str, Any],
        validation_summary: dict[str, Any],
        status: str,
    ) -> dict[str, Any] | None:
        with self.connection() as conn:
            conn.execute(
                """
                UPDATE extractions
                SET extracted_fields_json = ?, validation_summary_json = ?, status = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    json.dumps(extracted_fields),
                    json.dumps(validation_summary),
                    status,
                    utc_now_iso(),
                    extraction_id,
                ),
            )
            row = conn.execute("SELECT * FROM extractions WHERE id = ?", (extraction_id,)).fetchone()
            return dict(row) if row else None

    def record_correction(
        self,
        document_id: str,
        extraction_id: str,
        field_path: str,
        original_value: Any,
        corrected_value: Any,
        reviewer_note: str = "",
    ) -> dict[str, Any]:
        corr_id = str(uuid.uuid4())
        now = utc_now_iso()
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO corrections (
                    id, document_id, extraction_id, field_path,
                    original_value_json, corrected_value_json, reviewer_note, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    corr_id,
                    document_id,
                    extraction_id,
                    field_path,
                    json.dumps(original_value),
                    json.dumps(corrected_value),
                    reviewer_note,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM corrections WHERE id = ?", (corr_id,)).fetchone()
            return dict(row)

    def list_corrections(self, document_id: str) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM corrections WHERE document_id = ? ORDER BY created_at DESC",
                (document_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def save_evaluation(
        self, run_type: str, metrics: dict[str, Any], details: dict[str, Any]
    ) -> dict[str, Any]:
        eval_id = str(uuid.uuid4())
        now = utc_now_iso()
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO evaluations (id, run_type, metrics_json, details_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (eval_id, run_type, json.dumps(metrics), json.dumps(details), now),
            )
            row = conn.execute("SELECT * FROM evaluations WHERE id = ?", (eval_id,)).fetchone()
            return dict(row)

    def get_latest_evaluation(self, run_type: str | None = None) -> dict[str, Any] | None:
        with self.connection() as conn:
            if run_type:
                row = conn.execute(
                    "SELECT * FROM evaluations WHERE run_type = ? ORDER BY created_at DESC LIMIT 1",
                    (run_type,),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT * FROM evaluations ORDER BY created_at DESC LIMIT 1"
                ).fetchone()
            return dict(row) if row else None
