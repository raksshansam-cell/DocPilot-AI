"""FastAPI application and REST API endpoints for DocPilot AI."""

import json
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from backend.app.ai_providers import AIProviderManager
from backend.app.config import Settings, get_settings
from backend.app.database import Database
from backend.app.demo_generator import generate_demo_dataset
from backend.app.docling_engine import DoclingEngine, render_pdf_page_png
from backend.app.evaluation import evaluate_extraction_predictions, run_deterministic_evaluation
from backend.app.exports import (
    export_consolidated_report,
    export_extraction_csv,
    export_table_csv,
)
from backend.app.jobs import JobManager
from backend.app.pipeline import DocumentIntelligencePipeline
from backend.app.schemas import (
    CorrectionRequest,
    DocumentStatus,
    ExtractionRequest,
    ReprocessRequest,
    SettingsUpdateRequest,
    ValidationStatus,
)
from backend.app.security import (
    SecurityValidationError,
    compute_sha256,
    redact_secrets,
    safe_resolve_path,
    sanitize_filename,
    validate_uploaded_file,
)
from backend.app.validation import verify_evidence_and_consistency
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse, Response


class AppContainer:
    """Holds application singletons for easy testing and dependency access."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.db = Database(settings.db_path)
        self.docling_engine = DoclingEngine(settings)
        self.ai_manager = AIProviderManager(settings)
        self.pipeline = DocumentIntelligencePipeline(
            settings=settings,
            docling_engine=self.docling_engine,
            ai_manager=self.ai_manager,
        )
        self.job_manager = JobManager(
            settings=settings,
            db=self.db,
            pipeline=self.pipeline,
        )


def create_app(settings_override: Settings | None = None) -> FastAPI:
    settings = settings_override or get_settings()
    settings.ensure_directories()
    container = AppContainer(settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        container.job_manager.recover_stale_jobs()
        yield

    app = FastAPI(
        title="DocPilot AI",
        version="1.0.0",
        description="Intelligent Document Processing & Document Intelligence System built on Docling",
        lifespan=lifespan,
    )
    app.state.container = container

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        return {"status": "ok", "service": "DocPilot AI", "version": "1.0.0"}

    @app.get("/api/overview")
    async def get_overview() -> dict[str, Any]:
        docs = container.db.list_documents()
        jobs = container.db.list_jobs(limit=200)
        extractions = container.db.list_extractions()

        latest_cat_by_doc: dict[str, str] = {}
        for ext in extractions:
            if ext["document_id"] not in latest_cat_by_doc:
                latest_cat_by_doc[ext["document_id"]] = ext["predicted_category"]

        cat_dist: dict[str, int] = {}
        for d in docs:
            cat = latest_cat_by_doc.get(d["id"], "unclassified")
            cat_dist[cat] = cat_dist.get(cat, 0) + 1

        return {
            "total_documents": len(docs),
            "processed_documents": sum(
                1
                for d in docs
                if d["status"]
                in (
                    DocumentStatus.COMPLETED.value,
                    DocumentStatus.PARTIALLY_COMPLETED.value,
                    DocumentStatus.NEEDS_REVIEW.value,
                )
            ),
            "ocr_processed_documents": sum(1 for d in docs if d.get("ocr_used")),
            "extracted_tables": sum(int(d.get("table_count") or 0) for d in docs),
            "failed_jobs": sum(1 for j in jobs if j["status"] == "failed"),
            "pending_jobs": sum(1 for j in jobs if j["status"] in ("queued", "running")),
            "document_type_distribution": cat_dist,
        }

    @app.get("/api/documents")
    async def list_documents(
        status: str | None = Query(default=None),
        search: str | None = Query(default=None),
    ) -> dict[str, Any]:
        docs = container.db.list_documents(status=status, search=search)
        extractions = container.db.list_extractions()
        ext_map: dict[str, dict[str, Any]] = {}
        for ext in extractions:
            if ext["document_id"] not in ext_map:
                ext_map[ext["document_id"]] = ext

        items = []
        for d in docs:
            ext = ext_map.get(d["id"])
            items.append(
                {
                    "id": d["id"],
                    "filename": d["filename"],
                    "sha256": d["sha256"],
                    "file_size": d["file_size"],
                    "format": d["format"],
                    "page_count": d["page_count"],
                    "status": d["status"],
                    "ocr_used": bool(d["ocr_used"]),
                    "ocr_performed": bool(d["ocr_used"]),
                    "ocr_enabled": bool(d["ocr_enabled"]),
                    "table_count": d["table_count"],
                    "figure_count": d["figure_count"],
                    "processing_duration_ms": d["processing_duration_ms"],
                    "predicted_category": ext["predicted_category"] if ext else "unclassified",
                    "error_message": d["error_message"],
                    "created_at": d["created_at"],
                    "updated_at": d["updated_at"],
                }
            )
        return {"documents": items}

    @app.post("/api/documents/upload")
    async def upload_documents(
        files: Annotated[list[UploadFile], File(...)],
        ocr_enabled: Annotated[bool, Form()] = True,
        ocr_language: Annotated[str, Form()] = "en",
        table_extraction_enabled: Annotated[bool, Form()] = True,
        run_ai: Annotated[bool, Form()] = False,
    ) -> dict[str, Any]:
        uploaded_results: list[dict[str, Any]] = []
        for up in files:
            raw_bytes = await up.read()
            orig_name = up.filename or "document"
            try:
                ext = validate_uploaded_file(
                    filename=orig_name,
                    content=raw_bytes,
                    max_file_size_mb=settings.max_file_size_mb,
                    archive_max_bytes=settings.archive_max_bytes,
                )
            except SecurityValidationError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

            sha = compute_sha256(raw_bytes)
            existing = container.db.find_document_by_sha256(sha)
            if existing:
                uploaded_results.append(
                    {
                        "document": existing,
                        "duplicate": True,
                        "duplicate_of": existing["id"],
                        "job": None,
                    }
                )
                continue

            doc_id = str(uuid.uuid4())
            clean_name = sanitize_filename(orig_name)
            dest_path = safe_resolve_path(settings.upload_dir, f"{doc_id}_{clean_name}")
            dest_path.write_bytes(raw_bytes)

            doc = container.db.create_document(
                {
                    "id": doc_id,
                    "filename": clean_name,
                    "file_path": str(dest_path),
                    "sha256": sha,
                    "file_size": len(raw_bytes),
                    "mime_type": up.content_type or "application/octet-stream",
                    "format": ext.lstrip("."),
                    "status": DocumentStatus.UPLOADED.value,
                    "ocr_enabled": ocr_enabled,
                    "ocr_language": ocr_language,
                    "table_extraction_enabled": table_extraction_enabled,
                }
            )
            job = container.job_manager.enqueue(
                document_id=doc_id,
                run_ai=run_ai,
                ocr_enabled=ocr_enabled,
                ocr_language=ocr_language,
                table_extraction_enabled=table_extraction_enabled,
            )
            uploaded_results.append(
                {
                    "document": doc,
                    "duplicate": False,
                    "job": job,
                }
            )

        return {"uploaded": uploaded_results}

    @app.post("/api/documents/load-demo")
    async def load_demo_documents() -> dict[str, Any]:
        gt_path = settings.demo_dir / "ground_truth.json"
        if not gt_path.exists():
            generate_demo_dataset(settings.demo_dir)
        gt = json.loads(gt_path.read_text(encoding="utf-8"))

        loaded = []
        for entry in gt.get("documents", []):
            src_path = settings.demo_dir / "documents" / entry["filename"]
            if not src_path.exists():
                continue
            raw_bytes = src_path.read_bytes()
            sha = compute_sha256(raw_bytes)
            existing = container.db.find_document_by_sha256(sha)
            if existing:
                loaded.append({"filename": entry["filename"], "duplicate": True, "id": existing["id"]})
                continue

            doc_id = str(uuid.uuid4())
            dest_path = safe_resolve_path(settings.upload_dir, f"{doc_id}_{entry['filename']}")
            dest_path.write_bytes(raw_bytes)
            doc = container.db.create_document(
                {
                    "id": doc_id,
                    "filename": entry["filename"],
                    "file_path": str(dest_path),
                    "sha256": sha,
                    "file_size": len(raw_bytes),
                    "mime_type": "application/octet-stream",
                    "format": src_path.suffix.lstrip(".").lower(),
                    "status": DocumentStatus.UPLOADED.value,
                    "ocr_enabled": True,
                    "ocr_language": "en",
                    "table_extraction_enabled": True,
                }
            )
            job = container.job_manager.enqueue(
                document_id=doc["id"],
                run_ai=False,
                ocr_enabled=True,
                ocr_language="en",
                table_extraction_enabled=True,
            )
            loaded.append({"filename": entry["filename"], "duplicate": False, "id": doc["id"], "job_id": job["id"]})
        return {"loaded": loaded}

    @app.get("/api/documents/{doc_id}")
    async def get_document_detail(doc_id: str) -> dict[str, Any]:
        doc = container.db.get_document(doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found.")
        ext = container.db.get_latest_extraction(doc_id)
        corrections = container.db.list_corrections(doc_id)

        extraction_payload = None
        if ext:
            extraction_payload = {
                "id": ext["id"],
                "provider": ext["provider"],
                "model": ext["model"],
                "predicted_category": ext["predicted_category"],
                "classification_explanation": ext["classification_explanation"],
                "classification_evidence": json.loads(ext["classification_evidence_json"] or "[]"),
                "uncertainty_note": ext["uncertainty_note"],
                "schema_name": ext["schema_name"],
                "extracted_fields": json.loads(ext["extracted_fields_json"] or "{}"),
                "original_fields": json.loads(ext["original_fields_json"] or "{}"),
                "validation_summary": json.loads(ext["validation_summary_json"] or "{}"),
                "pipeline_trace": json.loads(ext["pipeline_trace_json"] or "[]"),
                "status": ext["status"],
                "created_at": ext["created_at"],
                "updated_at": ext["updated_at"],
            }

        return {
            "document": {
                "id": doc["id"],
                "filename": doc["filename"],
                "sha256": doc["sha256"],
                "file_size": doc["file_size"],
                "format": doc["format"],
                "page_count": doc["page_count"],
                "status": doc["status"],
                "ocr_used": bool(doc["ocr_used"]),
                "ocr_performed": bool(doc["ocr_used"]),
                "ocr_enabled": bool(doc["ocr_enabled"]),
                "ocr_language": doc["ocr_language"],
                "table_count": doc["table_count"],
                "figure_count": doc["figure_count"],
                "markdown_content": doc["markdown_content"],
                "plain_text": doc["plain_text"],
                "layout": json.loads(doc["layout_json"] or "{}"),
                "tables": json.loads(doc["tables_json"] or "[]"),
                "warnings": json.loads(doc["warnings_json"] or "[]"),
                "error_message": doc["error_message"],
                "processing_duration_ms": doc["processing_duration_ms"],
                "created_at": doc["created_at"],
                "updated_at": doc["updated_at"],
            },
            "extraction": extraction_payload,
            "corrections": corrections,
        }

    @app.get("/api/documents/{doc_id}/file")
    async def get_document_file(doc_id: str) -> FileResponse:
        doc = container.db.get_document(doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found.")
        path = Path(doc["file_path"])
        if not path.exists():
            raise HTTPException(status_code=404, detail="Stored file not found.")
        ext = path.suffix.lower()
        media_map = {
            ".pdf": "application/pdf",
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
        }
        media_type = media_map.get(ext, doc["mime_type"] or "application/octet-stream")
        return FileResponse(
            path=str(path),
            media_type=media_type,
            headers={"Content-Disposition": f'inline; filename="{doc["filename"]}"'},
        )

    @app.get("/api/documents/{doc_id}/pages/{page_number}/image")
    async def get_document_page_image(doc_id: str, page_number: int) -> Response:
        import asyncio

        doc = container.db.get_document(doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found.")
        path = Path(doc["file_path"])
        if not path.exists():
            raise HTTPException(status_code=404, detail="Stored file not found.")
        ext = path.suffix.lower()
        if ext in {".png", ".jpg", ".jpeg"}:
            if page_number != 1:
                raise HTTPException(status_code=404, detail="Image documents have only 1 page.")
            media = "image/png" if ext == ".png" else "image/jpeg"
            return Response(content=path.read_bytes(), media_type=media)
        if ext != ".pdf":
            raise HTTPException(status_code=400, detail="Page image rendering is supported for PDF and image files.")
        try:
            png_bytes = await asyncio.to_thread(render_pdf_page_png, path, page_number, 2.0)
            return Response(content=png_bytes, media_type="image/png")
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/documents/{doc_id}/reprocess")
    async def reprocess_document(doc_id: str, req: ReprocessRequest) -> dict[str, Any]:
        doc = container.db.get_document(doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found.")
        job = container.job_manager.enqueue(
            document_id=doc_id,
            run_ai=False,
            ocr_enabled=req.ocr_enabled,
            ocr_language=req.ocr_language,
            table_extraction_enabled=req.table_extraction_enabled,
            page_start=req.page_start,
            page_end=req.page_end,
        )
        return {"job": job}

    @app.delete("/api/documents/{doc_id}")
    async def delete_document(doc_id: str) -> dict[str, Any]:
        doc = container.db.get_document(doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found.")
        path = Path(doc["file_path"])
        if path.exists():
            try:
                path.unlink()
            except OSError:
                pass
        container.db.delete_document(doc_id)
        return {"deleted": True, "id": doc_id}

    @app.get("/api/jobs")
    async def list_jobs() -> dict[str, Any]:
        return {"jobs": container.db.list_jobs(limit=100)}

    @app.post("/api/jobs/{job_id}/retry")
    async def retry_job(job_id: str) -> dict[str, Any]:
        job = container.db.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        doc = container.db.get_document(job["document_id"])
        if not doc:
            raise HTTPException(status_code=404, detail="Associated document not found.")
        new_job = container.job_manager.enqueue(
            document_id=doc["id"],
            run_ai=False,
            ocr_enabled=bool(doc["ocr_enabled"]),
            ocr_language=doc["ocr_language"],
            table_extraction_enabled=bool(doc["table_extraction_enabled"]),
        )
        return {"job": new_job}

    @app.post("/api/documents/{doc_id}/extract")
    async def run_ai_extraction(doc_id: str, req: ExtractionRequest) -> dict[str, Any]:
        doc = container.db.get_document(doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found.")

        settings_map = container.db.get_settings_map()
        consent = settings_map.get("ai_consent_granted", "false").lower() == "true"
        if not consent:
            raise HTTPException(
                status_code=403,
                detail="External AI consent is required in Settings before transmitting document excerpts.",
            )

        custom_fields = [cf.model_dump() for cf in req.custom_fields] if req.custom_fields else None
        result_state = await container.pipeline.run(
            {
                "document_id": doc_id,
                "file_path": doc["file_path"],
                "ocr_enabled": bool(doc["ocr_enabled"]),
                "ocr_language": doc["ocr_language"],
                "table_extraction_enabled": bool(doc["table_extraction_enabled"]),
                "run_ai": True,
                "consent_granted": True,
                "preferred_provider": req.provider or settings_map.get("default_provider", "groq"),
                "groq_model": settings_map.get("groq_model", settings.groq_model),
                "gemini_model": settings_map.get("gemini_model", settings.gemini_model),
                "schema_override": req.schema_override,
                "custom_fields": custom_fields,
            }
        )

        final_status = result_state.get("final_status", DocumentStatus.NEEDS_REVIEW.value)
        container.db.update_document(doc_id, status=final_status)
        saved = container.db.save_extraction(
            {
                "document_id": doc_id,
                "provider": result_state.get("provider_used", "none"),
                "model": result_state.get("model_used", "none"),
                "predicted_category": result_state.get("predicted_category", "other"),
                "classification_explanation": result_state.get("classification_explanation", ""),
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
        return {
            "extraction_id": saved["id"],
            "status": final_status,
            "provider": saved["provider"],
            "model": saved["model"],
            "predicted_category": saved["predicted_category"],
            "warnings": result_state.get("warnings", []),
        }

    @app.post("/api/documents/{doc_id}/corrections")
    async def submit_correction(doc_id: str, req: CorrectionRequest) -> dict[str, Any]:
        doc = container.db.get_document(doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found.")
        ext = container.db.get_latest_extraction(doc_id)
        if not ext:
            raise HTTPException(status_code=404, detail="No extraction found for document.")

        fields = json.loads(ext["extracted_fields_json"] or "{}")
        orig_fields = json.loads(ext["original_fields_json"] or "{}")

        existing_entry = fields.get(req.field_path) or {}
        orig_val = (
            existing_entry.get("original_value", existing_entry.get("value"))
            if isinstance(existing_entry, dict)
            else existing_entry
        )

        updated_entry = dict(existing_entry) if isinstance(existing_entry, dict) else {}
        updated_entry["original_value"] = orig_val
        updated_entry["value"] = req.corrected_value
        updated_entry["validation_status"] = ValidationStatus.HUMAN_REVIEWED.value
        updated_entry["validation_note"] = req.reviewer_note or "Manually corrected by reviewer."
        fields[req.field_path] = updated_entry

        layout = json.loads(doc["layout_json"] or "{}")
        validated, summary = verify_evidence_and_consistency(
            extracted_fields=fields,
            plain_text=doc["plain_text"],
            markdown=doc["markdown_content"],
            pages=layout.get("pages", []),
            page_count=doc["page_count"],
            category=ext["schema_name"],
        )

        container.db.record_correction(
            document_id=doc_id,
            extraction_id=ext["id"],
            field_path=req.field_path,
            original_value=orig_val,
            corrected_value=req.corrected_value,
            reviewer_note=req.reviewer_note,
        )
        new_status = summary.get("recommended_status", DocumentStatus.NEEDS_REVIEW.value)
        container.db.update_extraction_fields(ext["id"], validated, summary, new_status)
        container.db.update_document(doc_id, status=new_status)

        return {
            "updated": True,
            "extracted_fields": validated,
            "validation_summary": summary,
            "original_fields": orig_fields,
        }

    @app.get("/api/documents/{doc_id}/export/{export_type}")
    async def export_document(
        doc_id: str,
        export_type: str,
        table_index: int = Query(default=0, ge=0),
    ) -> Response:
        doc = container.db.get_document(doc_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found.")
        ext = container.db.get_latest_extraction(doc_id)
        stem = Path(doc["filename"]).stem

        if export_type == "docling_json":
            return Response(
                content=doc["docling_json"] or "{}",
                media_type="application/json",
                headers={"Content-Disposition": f'attachment; filename="{stem}_docling.json"'},
            )
        if export_type == "markdown":
            return PlainTextResponse(
                content=doc["markdown_content"] or "",
                media_type="text/markdown",
                headers={"Content-Disposition": f'attachment; filename="{stem}.md"'},
            )
        if export_type == "plain_text":
            return PlainTextResponse(
                content=doc["plain_text"] or "",
                media_type="text/plain",
                headers={"Content-Disposition": f'attachment; filename="{stem}.txt"'},
            )
        if export_type == "extracted_json":
            payload = {
                "document_id": doc_id,
                "filename": doc["filename"],
                "predicted_category": ext["predicted_category"] if ext else "unclassified",
                "extracted_fields": json.loads(ext["extracted_fields_json"]) if ext else {},
                "original_fields": json.loads(ext["original_fields_json"]) if ext else {},
                "validation_summary": json.loads(ext["validation_summary_json"]) if ext else {},
            }
            return Response(
                content=json.dumps(payload, indent=2),
                media_type="application/json",
                headers={"Content-Disposition": f'attachment; filename="{stem}_extracted.json"'},
            )
        if export_type == "table_csv":
            tables = json.loads(doc["tables_json"] or "[]")
            if table_index >= len(tables):
                raise HTTPException(status_code=404, detail="Requested table index not found.")
            csv_text = export_table_csv(tables[table_index])
            return Response(
                content=csv_text,
                media_type="text/csv",
                headers={
                    "Content-Disposition": f'attachment; filename="{stem}_table_{table_index + 1}.csv"'
                },
            )
        if export_type == "extraction_csv":
            fields = json.loads(ext["extracted_fields_json"]) if ext else {}
            orig = json.loads(ext["original_fields_json"]) if ext else {}
            csv_text = export_extraction_csv(fields, orig)
            return Response(
                content=csv_text,
                media_type="text/csv",
                headers={"Content-Disposition": f'attachment; filename="{stem}_extraction.csv"'},
            )
        if export_type == "report":
            report_md = export_consolidated_report(doc, ext)
            return PlainTextResponse(
                content=report_md,
                media_type="text/markdown",
                headers={"Content-Disposition": f'attachment; filename="{stem}_report.md"'},
            )
        raise HTTPException(status_code=400, detail=f"Unsupported export type: {export_type}")

    @app.get("/api/tables")
    async def list_all_tables() -> dict[str, Any]:
        docs = container.db.list_documents()
        all_tables = []
        for d in docs:
            tables = json.loads(d["tables_json"] or "[]")
            for tbl in tables:
                all_tables.append(
                    {
                        "document_id": d["id"],
                        "filename": d["filename"],
                        **tbl,
                    }
                )
        return {"tables": all_tables}

    @app.get("/api/settings")
    async def get_app_settings() -> dict[str, Any]:
        s_map = container.db.get_settings_map()
        providers = container.ai_manager.get_provider_status(
            groq_model=s_map.get("groq_model"),
            gemini_model=s_map.get("gemini_model"),
        )
        return {
            "settings": {
                "ai_consent_granted": s_map.get("ai_consent_granted", "false") == "true",
                "default_ocr_enabled": s_map.get("default_ocr_enabled", "true") == "true",
                "default_ocr_language": s_map.get("default_ocr_language", "en"),
                "default_table_extraction": s_map.get("default_table_extraction", "true") == "true",
                "default_provider": s_map.get("default_provider", "groq"),
                "groq_model": s_map.get("groq_model", settings.groq_model),
                "gemini_model": s_map.get("gemini_model", settings.gemini_model),
            },
            "providers": providers,
            "limits": {
                "max_file_size_mb": settings.max_file_size_mb,
                "max_pages": settings.max_pages,
                "max_workers": settings.max_workers,
            },
        }

    @app.put("/api/settings")
    async def update_app_settings(req: SettingsUpdateRequest) -> dict[str, Any]:
        updates = req.model_dump(exclude_none=True)
        for k, v in updates.items():
            val_str = str(v).lower() if isinstance(v, bool) else str(v)
            container.db.update_setting(k, val_str)
        return await get_app_settings()

    @app.post("/api/providers/verify/{provider}")
    async def verify_provider_endpoint(provider: str) -> dict[str, Any]:
        s_map = container.db.get_settings_map()
        model = (
            s_map.get("groq_model") if provider == "groq" else s_map.get("gemini_model")
        )
        return await container.ai_manager.verify_provider(provider, model_override=model)

    @app.get("/api/evaluation/latest")
    async def get_latest_evaluation() -> dict[str, Any]:
        det_ev = container.db.get_latest_evaluation("deterministic_docling_cpu")
        ext_ev = container.db.get_latest_evaluation("llm_extraction")
        if not det_ev:
            det_ev = container.db.get_latest_evaluation()
        return {
            "evaluation": (
                {
                    "id": det_ev["id"],
                    "run_type": det_ev["run_type"],
                    "metrics": json.loads(det_ev["metrics_json"]),
                    "details": json.loads(det_ev["details_json"]),
                    "created_at": det_ev["created_at"],
                }
                if det_ev
                else None
            ),
            "extraction_evaluation": (
                {
                    "id": ext_ev["id"],
                    "run_type": ext_ev["run_type"],
                    "metrics": json.loads(ext_ev["metrics_json"]),
                    "details": json.loads(ext_ev["details_json"]),
                    "created_at": ext_ev["created_at"],
                }
                if ext_ev
                else None
            ),
        }

    @app.post("/api/evaluation/run-extraction")
    async def run_extraction_evaluation_endpoint() -> dict[str, Any]:
        gt_path = settings.demo_dir / "ground_truth.json"
        if not gt_path.exists():
            generate_demo_dataset(settings.demo_dir)
        gt = json.loads(gt_path.read_text(encoding="utf-8"))
        gt_docs = gt.get("documents", [])

        docs = container.db.list_documents()
        doc_by_name = {d["filename"]: d for d in docs}
        predictions: dict[str, dict[str, Any]] = {}
        for gt_doc in gt_docs:
            d = doc_by_name.get(gt_doc["filename"])
            if not d:
                continue
            ext = container.db.get_latest_extraction(d["id"])
            if not ext or ext["provider"] == "none":
                continue
            predictions[gt_doc["filename"]] = {
                "predicted_category": ext["predicted_category"],
                "extracted_fields": json.loads(ext["extracted_fields_json"] or "{}"),
            }

        result = evaluate_extraction_predictions(gt_docs, predictions)
        saved = container.db.save_evaluation(
            run_type="llm_extraction",
            metrics=result["metrics"],
            details=result["details"],
        )
        return {
            "id": saved["id"],
            "run_type": saved["run_type"],
            "metrics": result["metrics"],
            "details": result["details"],
            "created_at": saved["created_at"],
        }

    @app.post("/api/evaluation/run")
    async def run_evaluation_endpoint() -> dict[str, Any]:
        import asyncio

        if not (settings.demo_dir / "ground_truth.json").exists():
            generate_demo_dataset(settings.demo_dir)
        result = await asyncio.to_thread(
            run_deterministic_evaluation,
            settings.demo_dir,
            container.docling_engine,
        )
        saved = container.db.save_evaluation(
            run_type="deterministic_docling_cpu",
            metrics=result["metrics"],
            details=result["details"],
        )
        return {
            "id": saved["id"],
            "run_type": saved["run_type"],
            "metrics": result["metrics"],
            "details": result["details"],
            "created_at": saved["created_at"],
        }

    @app.exception_handler(Exception)
    async def global_exception_handler(_request: Any, exc: Exception) -> Response:
        safe = redact_secrets(str(exc))
        return Response(
            content=json.dumps({"detail": f"Internal server error: {safe}"}),
            status_code=500,
            media_type="application/json",
        )

    return app


app = create_app()
