"""Bounded background job manager with SQLite persistence."""

import asyncio
import json
import logging
from typing import Any

from backend.app.config import Settings
from backend.app.database import Database, utc_now_iso
from backend.app.pipeline import DocumentIntelligencePipeline
from backend.app.schemas import DocumentStatus
from backend.app.security import redact_secrets

logger = logging.getLogger(__name__)


class JobManager:
    """Manages bounded concurrent background document processing jobs."""

    def __init__(
        self,
        settings: Settings,
        db: Database,
        pipeline: DocumentIntelligencePipeline,
    ) -> None:
        self.settings = settings
        self.db = db
        self.pipeline = pipeline
        self._semaphore = asyncio.Semaphore(max(1, settings.max_workers))
        self._tasks: set[asyncio.Task[Any]] = set()

    def recover_stale_jobs(self) -> None:
        """Mark any jobs left in 'running' state after a restart as failed/retryable."""
        with self.db.connection() as conn:
            conn.execute(
                """
                UPDATE jobs
                SET status = 'failed', error_message = 'Interrupted by application restart. Ready to retry.'
                WHERE status = 'running'
                """
            )
            conn.execute(
                """
                UPDATE documents
                SET status = 'failed', error_message = 'Processing interrupted by restart.'
                WHERE status = 'processing'
                """
            )

    def enqueue(
        self,
        document_id: str,
        run_ai: bool = False,
        ocr_enabled: bool = True,
        ocr_language: str = "en",
        table_extraction_enabled: bool = True,
        page_start: int | None = None,
        page_end: int | None = None,
    ) -> dict[str, Any]:
        """Create a persistent job record and schedule background execution."""
        job = self.db.create_job(document_id=document_id, max_attempts=2)
        task = asyncio.create_task(
            self._run_job(
                job_id=job["id"],
                document_id=document_id,
                run_ai=run_ai,
                ocr_enabled=ocr_enabled,
                ocr_language=ocr_language,
                table_extraction_enabled=table_extraction_enabled,
                page_start=page_start,
                page_end=page_end,
            )
        )
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return job

    async def _run_job(
        self,
        job_id: str,
        document_id: str,
        run_ai: bool,
        ocr_enabled: bool,
        ocr_language: str,
        table_extraction_enabled: bool,
        page_start: int | None,
        page_end: int | None,
    ) -> None:
        async with self._semaphore:
            doc = self.db.get_document(document_id)
            if not doc:
                self.db.update_job(
                    job_id,
                    status="failed",
                    current_stage="missing_document",
                    error_message="Document not found.",
                    completed_at=utc_now_iso(),
                )
                return

            job = self.db.get_job(job_id)
            attempts = (job["attempt_count"] if job else 0) + 1
            self.db.update_job(
                job_id,
                status="running",
                progress=15,
                current_stage="docling_conversion",
                attempt_count=attempts,
                started_at=utc_now_iso(),
            )
            self.db.update_document(document_id, status=DocumentStatus.PROCESSING.value, error_message="")

            settings_map = self.db.get_settings_map()
            consent = settings_map.get("ai_consent_granted", "false").lower() == "true"

            try:
                result_state = await self.pipeline.run(
                    {
                        "document_id": document_id,
                        "file_path": doc["file_path"],
                        "ocr_enabled": ocr_enabled,
                        "ocr_language": ocr_language,
                        "table_extraction_enabled": table_extraction_enabled,
                        "page_start": page_start,
                        "page_end": page_end,
                        "run_ai": run_ai,
                        "consent_granted": consent,
                        "preferred_provider": settings_map.get("default_provider", "groq"),
                        "groq_model": settings_map.get("groq_model", self.settings.groq_model),
                        "gemini_model": settings_map.get("gemini_model", self.settings.gemini_model),
                    }
                )

                self.db.update_job(job_id, progress=85, current_stage="persisting_results")

                conv = result_state.get("conversion_output")
                final_status = result_state.get("final_status", DocumentStatus.FAILED.value)
                warnings = result_state.get("warnings") or []
                errors = result_state.get("errors") or []

                if conv and conv.success:
                    self.db.update_document(
                        document_id,
                        status=final_status,
                        page_count=conv.page_count,
                        ocr_used=int(conv.ocr_used),
                        table_count=len(conv.tables),
                        figure_count=len(conv.figures),
                        markdown_content=conv.markdown,
                        plain_text=conv.plain_text,
                        docling_json=json.dumps(conv.docling_json),
                        layout_json=json.dumps(
                            {
                                "items": conv.layout_items,
                                "pages": conv.pages,
                                "figures": conv.figures,
                            }
                        ),
                        tables_json=json.dumps(conv.tables),
                        warnings_json=json.dumps(warnings),
                        error_message="",
                        processing_duration_ms=conv.duration_ms,
                    )
                else:
                    err_msg = redact_secrets("; ".join(errors) or "Conversion failed.")
                    self.db.update_document(
                        document_id,
                        status=DocumentStatus.FAILED.value,
                        warnings_json=json.dumps(warnings),
                        error_message=err_msg,
                    )

                # Persist pipeline trace even if AI was skipped
                self.db.save_extraction(
                    {
                        "document_id": document_id,
                        "provider": result_state.get("provider_used", "none"),
                        "model": result_state.get("model_used", "none"),
                        "predicted_category": result_state.get("predicted_category", "other"),
                        "classification_explanation": result_state.get(
                            "classification_explanation", ""
                        ),
                        "classification_evidence": result_state.get("classification_evidence", []),
                        "uncertainty_note": result_state.get("uncertainty_note", ""),
                        "schema_name": result_state.get("selected_schema", "other"),
                        "extracted_fields": result_state.get("extracted_fields", {}),
                        "original_fields": result_state.get("extracted_fields", {}),
                        "validation_summary": result_state.get("validation_summary", {}),
                        "pipeline_trace": result_state.get("pipeline_trace", []),
                        "status": final_status,
                    }
                )

                job_status = "failed" if final_status == DocumentStatus.FAILED.value else "completed"
                self.db.update_job(
                    job_id,
                    status=job_status,
                    progress=100,
                    current_stage="done",
                    error_message=redact_secrets("; ".join(errors)) if job_status == "failed" else "",
                    completed_at=utc_now_iso(),
                )
            except Exception as exc:
                safe_err = redact_secrets(str(exc))
                logger.exception("Job %s failed: %s", job_id, safe_err)
                self.db.update_document(
                    document_id,
                    status=DocumentStatus.FAILED.value,
                    error_message=safe_err,
                )
                self.db.update_job(
                    job_id,
                    status="failed",
                    progress=100,
                    current_stage="failed",
                    error_message=safe_err,
                    completed_at=utc_now_iso(),
                )
