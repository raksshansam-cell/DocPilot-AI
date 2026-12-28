"""Integration tests for AI provider fallback, consent, LangGraph pipeline, and FastAPI endpoints."""

from pathlib import Path
from typing import Any

import httpx
import pytest
from backend.app.ai_providers import AIProviderManager, ConsentRequiredError
from backend.app.config import Settings
from backend.app.demo_generator import generate_demo_dataset
from backend.app.docling_engine import DoclingEngine
from backend.app.main import create_app
from backend.app.pipeline import DocumentIntelligencePipeline
from fastapi.testclient import TestClient


@pytest.mark.asyncio
async def test_provider_consent_and_fallback(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    settings = Settings(
        GROQ_API_KEY="gsk_test_key_12345678",
        GEMINI_API_KEY="AIzaTestKey123456789",
        DOCPILOT_DATA_DIR=tmp_path / "r",
        DOCPILOT_UPLOAD_DIR=tmp_path / "u",
        DOCPILOT_EXPORT_DIR=tmp_path / "e",
        DOCPILOT_MODEL_CACHE_DIR=Path("data/model_cache"),
        DOCPILOT_DB_PATH=tmp_path / "r" / "t.db",
        DOCPILOT_AI_MAX_RETRIES=1,
    )
    mgr = AIProviderManager(settings)

    with pytest.raises(ConsentRequiredError):
        await mgr.generate_structured_json("sys", "usr", consent_granted=False)

    async def fail_groq(self: Any, system_prompt: str, user_prompt: str, model: str) -> tuple[dict[str, Any], str]:
        raise httpx.TimeoutException("Groq timeout")

    async def ok_gemini(self: Any, system_prompt: str, user_prompt: str, model: str) -> tuple[dict[str, Any], str]:
        return {"predicted_category": "invoice"}, '{"predicted_category": "invoice"}'

    monkeypatch.setattr(AIProviderManager, "_call_groq", fail_groq)
    monkeypatch.setattr(AIProviderManager, "_call_gemini", ok_gemini)

    res = await mgr.generate_structured_json("sys", "usr", consent_granted=True, preferred_provider="groq")
    assert res.provider == "gemini"
    assert res.fallback_used is True
    assert res.data["predicted_category"] == "invoice"


@pytest.mark.asyncio
async def test_langgraph_pipeline_preserves_local_conversion_without_ai(tmp_path: Path) -> None:
    demo_dir = tmp_path / "demo"
    generate_demo_dataset(demo_dir)
    settings = Settings(
        DOCPILOT_DATA_DIR=tmp_path / "r",
        DOCPILOT_UPLOAD_DIR=tmp_path / "u",
        DOCPILOT_EXPORT_DIR=tmp_path / "e",
        DOCPILOT_MODEL_CACHE_DIR=Path("data/model_cache"),
        DOCPILOT_DB_PATH=tmp_path / "r" / "t.db",
    )
    settings.ensure_directories()
    engine = DoclingEngine(settings)
    mgr = AIProviderManager(settings)
    pipeline = DocumentIntelligencePipeline(settings, engine, mgr)

    state = await pipeline.run(
        {
            "document_id": "doc-1",
            "file_path": str(demo_dir / "documents" / "invoice_01_northstar_cloud.pdf"),
            "ocr_enabled": False,
            "table_extraction_enabled": True,
            "run_ai": True,
            "consent_granted": False,
        }
    )
    assert state["conversion_success"] is True
    assert state["final_status"] == "partially_completed"
    assert len(state["pipeline_trace"]) >= 4


def test_fastapi_end_to_end_upload_duplicate_correction_export(tmp_path: Path) -> None:
    demo_dir = tmp_path / "demo"
    generate_demo_dataset(demo_dir)
    settings = Settings(
        DOCPILOT_DATA_DIR=tmp_path / "r",
        DOCPILOT_UPLOAD_DIR=tmp_path / "u",
        DOCPILOT_EXPORT_DIR=tmp_path / "e",
        DOCPILOT_MODEL_CACHE_DIR=Path("data/model_cache"),
        DOCPILOT_DB_PATH=tmp_path / "r" / "t.db",
        DOCPILOT_DEMO_DIR=demo_dir,
    )
    settings.demo_dir = demo_dir
    app = create_app(settings)

    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200

        pdf_bytes = (demo_dir / "documents" / "invoice_01_northstar_cloud.pdf").read_bytes()
        r1 = client.post(
            "/api/documents/upload",
            files={"files": ("invoice_01_northstar_cloud.pdf", pdf_bytes, "application/pdf")},
        )
        assert r1.status_code == 200
        up1 = r1.json()["uploaded"][0]
        assert up1["duplicate"] is False
        doc_id = up1["document"]["id"]

        # Duplicate SHA-256 detection
        r2 = client.post(
            "/api/documents/upload",
            files={"files": ("invoice_copy.pdf", pdf_bytes, "application/pdf")},
        )
        assert r2.status_code == 200
        assert r2.json()["uploaded"][0]["duplicate"] is True

        # Consent enforcement on /extract
        r_ext = client.post(f"/api/documents/{doc_id}/extract", json={})
        assert r_ext.status_code == 403

        # Grant consent via settings and run extraction pipeline
        r_set = client.put("/api/settings", json={"ai_consent_granted": True})
        assert r_set.status_code == 200
        assert r_set.json()["settings"]["ai_consent_granted"] is True

        r_ext_ok = client.post(f"/api/documents/{doc_id}/extract", json={"schema_override": "invoice"})
        assert r_ext_ok.status_code == 200

        # Correction endpoint
        r_corr = client.post(
            f"/api/documents/{doc_id}/corrections",
            json={"field_path": "invoice_number", "corrected_value": "INV-2026-1042", "reviewer_note": "Verified"},
        )
        assert r_corr.status_code == 200
        assert r_corr.json()["extracted_fields"]["invoice_number"]["validation_status"] == "human_reviewed"

        # Exports
        assert client.get(f"/api/documents/{doc_id}/export/markdown").status_code == 200
        assert client.get(f"/api/documents/{doc_id}/export/extraction_csv").status_code == 200
        assert client.get(f"/api/documents/{doc_id}/export/report").status_code == 200

        # Inline PDF serving & server-rendered page image fallback
        r_file = client.get(f"/api/documents/{doc_id}/file")
        assert r_file.status_code == 200
        assert r_file.headers.get("content-type", "").startswith("application/pdf")
        assert "inline" in r_file.headers.get("content-disposition", "").lower()

        r_page_img = client.get(f"/api/documents/{doc_id}/pages/1/image")
        assert r_page_img.status_code == 200
        assert r_page_img.headers.get("content-type", "").startswith("image/png")
        assert r_page_img.content.startswith(b"\x89PNG")

        assert client.get(f"/api/documents/{doc_id}/pages/99/image").status_code == 404

        # Verify correction persisted on reload
        detail = client.get(f"/api/documents/{doc_id}").json()
        assert detail["extraction"]["extracted_fields"]["invoice_number"]["validation_status"] == "human_reviewed"
        assert len(detail["corrections"]) == 1

        # Extraction evaluation endpoint works separately from deterministic OCR metrics
        r_eval_ext = client.post("/api/evaluation/run-extraction")
        assert r_eval_ext.status_code == 200
        assert "classification_accuracy" in r_eval_ext.json()["metrics"]

        # Overview
        ov = client.get("/api/overview").json()
        assert ov["total_documents"] == 1
