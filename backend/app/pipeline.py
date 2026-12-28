"""Bounded 10-agent LangGraph StateGraph for Document Intelligence."""

import time
from pathlib import Path
from typing import Any, TypedDict

from backend.app.ai_providers import AIProviderError, AIProviderManager, ConsentRequiredError
from backend.app.config import Settings
from backend.app.docling_engine import (
    DoclingConversionOutput,
    DoclingEngine,
    DoclingProcessingOptions,
)
from backend.app.schemas import (
    SCHEMA_FIELDS_BY_CATEGORY,
    CustomFieldSpec,
    DocumentCategory,
    DocumentStatus,
)
from backend.app.security import redact_secrets, wrap_untrusted_document_text
from backend.app.validation import verify_evidence_and_consistency
from langgraph.graph import END, StateGraph


class PipelineState(TypedDict, total=False):
    document_id: str
    file_path: str
    ocr_enabled: bool
    ocr_language: str
    table_extraction_enabled: bool
    page_start: int | None
    page_end: int | None
    run_ai: bool
    consent_granted: bool
    preferred_provider: str | None
    groq_model: str | None
    gemini_model: str | None
    schema_override: str | None
    custom_fields: list[dict[str, Any]] | None

    # Outputs
    valid_input: bool
    conversion_output: DoclingConversionOutput | None
    conversion_success: bool
    predicted_category: str
    classification_explanation: str
    classification_evidence: list[dict[str, Any]]
    uncertainty_note: str
    selected_schema: str
    schema_fields: list[str]
    extracted_fields: dict[str, Any]
    validation_summary: dict[str, Any]
    provider_used: str
    model_used: str
    final_status: str
    warnings: list[str]
    errors: list[str]
    pipeline_trace: list[dict[str, Any]]
    retry_count: int
    max_retries: int


def _record_node(
    state: PipelineState,
    node_name: str,
    status: str,
    started_at: float,
    message: str = "",
) -> list[dict[str, Any]]:
    trace = list(state.get("pipeline_trace") or [])
    trace.append(
        {
            "agent": node_name,
            "status": status,
            "duration_ms": round((time.perf_counter() - started_at) * 1000, 2),
            "message": message,
        }
    )
    return trace


class DocumentIntelligencePipeline:
    """Orchestrates Docling conversion and AI extraction via a bounded LangGraph StateGraph."""

    def __init__(
        self,
        settings: Settings,
        docling_engine: DoclingEngine,
        ai_manager: AIProviderManager,
    ) -> None:
        self.settings = settings
        self.docling_engine = docling_engine
        self.ai_manager = ai_manager
        self.graph = self._build_graph()

    def _build_graph(self) -> Any:
        builder = StateGraph(PipelineState)

        builder.add_node("supervisor", self._supervisor_agent)
        builder.add_node("document_validation", self._document_validation_agent)
        builder.add_node("document_conversion", self._document_conversion_agent)
        builder.add_node("ocr_layout_processing", self._ocr_layout_agent)
        builder.add_node("classification", self._classification_agent)
        builder.add_node("schema_selection", self._schema_selection_agent)
        builder.add_node("information_extraction", self._information_extraction_agent)
        builder.add_node("evidence_validation", self._evidence_validation_agent)
        builder.add_node("consistency_checking", self._consistency_checking_agent)
        builder.add_node("export_preparation", self._export_preparation_agent)

        builder.set_entry_point("supervisor")
        builder.add_edge("supervisor", "document_validation")
        builder.add_conditional_edges(
            "document_validation",
            self._route_after_validation,
            {
                "convert": "document_conversion",
                "abort": "export_preparation",
            },
        )
        builder.add_edge("document_conversion", "ocr_layout_processing")
        builder.add_conditional_edges(
            "ocr_layout_processing",
            self._route_after_conversion,
            {
                "classify": "classification",
                "finish_local": "export_preparation",
            },
        )
        builder.add_edge("classification", "schema_selection")
        builder.add_edge("schema_selection", "information_extraction")
        builder.add_conditional_edges(
            "information_extraction",
            self._route_after_extraction,
            {
                "validate": "evidence_validation",
                "retry": "information_extraction",
                "finish": "export_preparation",
            },
        )
        builder.add_edge("evidence_validation", "consistency_checking")
        builder.add_edge("consistency_checking", "export_preparation")
        builder.add_edge("export_preparation", END)

        return builder.compile()

    async def run(self, initial_state: PipelineState) -> PipelineState:
        state: PipelineState = {
            "warnings": [],
            "errors": [],
            "pipeline_trace": [],
            "retry_count": 0,
            "max_retries": 1,
            "predicted_category": DocumentCategory.OTHER.value,
            "provider_used": "none",
            "model_used": "none",
            **initial_state,
        }
        return await self.graph.ainvoke(state)

    async def _supervisor_agent(self, state: PipelineState) -> PipelineState:
        t0 = time.perf_counter()
        return {
            "pipeline_trace": _record_node(
                state,
                "Supervisor Agent",
                "completed",
                t0,
                "Initialized bounded document intelligence workflow.",
            )
        }

    async def _document_validation_agent(self, state: PipelineState) -> PipelineState:
        t0 = time.perf_counter()
        path = Path(state["file_path"])
        if not path.exists() or not path.is_file():
            errors = list(state.get("errors") or [])
            errors.append(f"Document file not found: {path.name}")
            return {
                "valid_input": False,
                "errors": errors,
                "final_status": DocumentStatus.FAILED.value,
                "pipeline_trace": _record_node(
                    state, "Document Validation Agent", "failed", t0, "File missing on disk."
                ),
            }
        return {
            "valid_input": True,
            "pipeline_trace": _record_node(
                state,
                "Document Validation Agent",
                "completed",
                t0,
                f"Verified input file {path.name} ({path.stat().st_size} bytes).",
            ),
        }

    def _route_after_validation(self, state: PipelineState) -> str:
        return "convert" if state.get("valid_input") else "abort"

    async def _document_conversion_agent(self, state: PipelineState) -> PipelineState:
        t0 = time.perf_counter()
        opts = DoclingProcessingOptions(
            ocr_enabled=state.get("ocr_enabled", True),
            ocr_language=state.get("ocr_language", "en"),
            table_extraction_enabled=state.get("table_extraction_enabled", True),
            page_start=state.get("page_start"),
            page_end=state.get("page_end"),
        )
        import asyncio

        conv_out = await asyncio.to_thread(
            self.docling_engine.convert_file,
            Path(state["file_path"]),
            opts,
        )
        warnings = list(state.get("warnings") or [])
        warnings.extend(conv_out.warnings)
        errors = list(state.get("errors") or [])
        if not conv_out.success:
            errors.append(conv_out.error_message or "Docling conversion failed.")

        return {
            "conversion_output": conv_out,
            "conversion_success": conv_out.success,
            "warnings": warnings,
            "errors": errors,
            "pipeline_trace": _record_node(
                state,
                "Document Conversion Agent",
                "completed" if conv_out.success else "failed",
                t0,
                (
                    f"Converted {conv_out.page_count} page(s), {len(conv_out.tables)} table(s)."
                    if conv_out.success
                    else conv_out.error_message
                ),
            ),
        }

    async def _ocr_layout_agent(self, state: PipelineState) -> PipelineState:
        t0 = time.perf_counter()
        conv_out = state.get("conversion_output")
        if not conv_out or not conv_out.success:
            return {
                "final_status": DocumentStatus.FAILED.value,
                "pipeline_trace": _record_node(
                    state,
                    "OCR and Layout Processing Agent",
                    "skipped",
                    t0,
                    "Skipped due to conversion failure.",
                ),
            }
        msg = (
            f"OCR={'used' if conv_out.ocr_used else 'not_needed'}, "
            f"layout_items={len(conv_out.layout_items)}, "
            f"tables={len(conv_out.tables)}, figures={len(conv_out.figures)}."
        )
        return {
            "pipeline_trace": _record_node(
                state,
                "OCR and Layout Processing Agent",
                "completed",
                t0,
                msg,
            )
        }

    def _route_after_conversion(self, state: PipelineState) -> str:
        if not state.get("conversion_success"):
            return "finish_local"
        if not state.get("run_ai", False):
            return "finish_local"
        return "classify"

    async def _classification_agent(self, state: PipelineState) -> PipelineState:
        t0 = time.perf_counter()
        conv_out = state["conversion_output"]
        assert conv_out is not None

        if not state.get("consent_granted", False):
            warnings = list(state.get("warnings") or [])
            warnings.append("External AI classification skipped: user consent not granted.")
            return {
                "predicted_category": DocumentCategory.OTHER.value,
                "classification_explanation": "External AI transmission blocked pending user consent.",
                "uncertainty_note": "No AI classification performed.",
                "warnings": warnings,
                "pipeline_trace": _record_node(
                    state,
                    "Classification Agent",
                    "skipped",
                    t0,
                    "Consent required before transmitting document excerpts.",
                ),
            }

        if not self.ai_manager.has_configured_provider():
            warnings = list(state.get("warnings") or [])
            warnings.append("External AI classification skipped: no Groq or Gemini API key configured.")
            return {
                "predicted_category": DocumentCategory.OTHER.value,
                "classification_explanation": "No AI provider API key configured; local conversion preserved.",
                "uncertainty_note": "No AI classification performed.",
                "warnings": warnings,
                "pipeline_trace": _record_node(
                    state,
                    "Classification Agent",
                    "skipped",
                    t0,
                    "No AI API keys configured.",
                ),
            }

        system_prompt = (
            "You are a document classification assistant. Classify the document into one of: "
            "invoice, resume, contract, financial_report, technical_report, purchase_order, other. "
            "Return ONLY valid JSON with keys: "
            '"predicted_category" (string), '
            '"classification_explanation" (string), '
            '"supporting_evidence" (list of objects with "excerpt" and "page_number"), '
            '"uncertainty_note" (string describing any ambiguity; do NOT output a calibrated probability).'
        )
        user_prompt = (
            "Classify this document based strictly on its content.\n\n"
            + wrap_untrusted_document_text(conv_out.markdown or conv_out.plain_text, max_chars=12000)
        )

        try:
            res = await self.ai_manager.generate_structured_json(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                consent_granted=True,
                preferred_provider=state.get("preferred_provider"),
                groq_model=state.get("groq_model"),
                gemini_model=state.get("gemini_model"),
            )
            cat = str(res.data.get("predicted_category", "other")).lower().strip()
            valid_cats = {c.value for c in DocumentCategory}
            if cat not in valid_cats:
                cat = DocumentCategory.OTHER.value
            warnings = list(state.get("warnings") or []) + res.warnings
            return {
                "predicted_category": cat,
                "classification_explanation": str(res.data.get("classification_explanation", "")),
                "classification_evidence": res.data.get("supporting_evidence") or [],
                "uncertainty_note": str(
                    res.data.get("uncertainty_note", "Qualitative model assessment; not a calibrated probability.")
                ),
                "provider_used": res.provider,
                "model_used": res.model,
                "warnings": warnings,
                "pipeline_trace": _record_node(
                    state,
                    "Classification Agent",
                    "completed",
                    t0,
                    f"Classified as '{cat}' via {res.provider} ({res.model}).",
                ),
            }
        except (AIProviderError, ConsentRequiredError) as exc:
            warnings = list(state.get("warnings") or [])
            warnings.append(f"Classification failed: {redact_secrets(str(exc))}")
            return {
                "predicted_category": DocumentCategory.OTHER.value,
                "classification_explanation": f"AI classification failed: {redact_secrets(str(exc))}",
                "uncertainty_note": "Classification unavailable due to provider error.",
                "warnings": warnings,
                "pipeline_trace": _record_node(
                    state,
                    "Classification Agent",
                    "failed",
                    t0,
                    redact_secrets(str(exc)),
                ),
            }

    async def _schema_selection_agent(self, state: PipelineState) -> PipelineState:
        t0 = time.perf_counter()
        custom_fields = state.get("custom_fields")
        if custom_fields:
            specs = [CustomFieldSpec(**cf) for cf in custom_fields]
            field_names = [s.name for s in specs]
            schema_name = "custom"
        else:
            schema_name = state.get("schema_override") or state.get(
                "predicted_category", DocumentCategory.OTHER.value
            )
            if schema_name not in SCHEMA_FIELDS_BY_CATEGORY:
                schema_name = DocumentCategory.OTHER.value
            field_names = SCHEMA_FIELDS_BY_CATEGORY[schema_name]

        return {
            "selected_schema": schema_name,
            "schema_fields": field_names,
            "pipeline_trace": _record_node(
                state,
                "Schema Selection Agent",
                "completed",
                t0,
                f"Selected schema '{schema_name}' with {len(field_names)} field(s).",
            ),
        }

    async def _information_extraction_agent(self, state: PipelineState) -> PipelineState:
        t0 = time.perf_counter()
        conv_out = state["conversion_output"]
        assert conv_out is not None
        schema_fields = state.get("schema_fields") or []

        if not state.get("consent_granted", False) or not self.ai_manager.has_configured_provider():
            empty_fields = {
                f: {
                    "value": None,
                    "source_excerpt": None,
                    "page_number": None,
                    "validation_status": "missing",
                    "validation_note": "AI extraction not executed (consent or API key missing).",
                }
                for f in schema_fields
            }
            return {
                "extracted_fields": empty_fields,
                "pipeline_trace": _record_node(
                    state,
                    "Information Extraction Agent",
                    "skipped",
                    t0,
                    "Skipped AI extraction; local conversion preserved.",
                ),
            }

        field_list_str = ", ".join(schema_fields)
        system_prompt = (
            "You are a precision document information extraction system. "
            "Extract ONLY information explicitly present in the document. "
            "Never invent, guess, or extrapolate missing values — set missing values to null. "
            f"Extract these fields: {field_list_str}. "
            "Return ONLY valid JSON with a top-level key 'fields' mapping each field name to an object: "
            '{"value": <extracted value or null>, "source_excerpt": <exact short quote from document or null>, "page_number": <integer page number or null>}. '
            "For invoice line_items, 'value' should be a list of objects with description, quantity, unit_price, amount."
        )
        user_prompt = (
            f"Target schema: {state.get('selected_schema')}\n\n"
            + wrap_untrusted_document_text(conv_out.markdown or conv_out.plain_text, max_chars=22000)
        )

        try:
            res = await self.ai_manager.generate_structured_json(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                consent_granted=True,
                preferred_provider=state.get("preferred_provider"),
                groq_model=state.get("groq_model"),
                gemini_model=state.get("gemini_model"),
            )
            raw_fields = res.data.get("fields", res.data)
            normalized: dict[str, Any] = {}
            for fname in schema_fields:
                entry = raw_fields.get(fname)
                if isinstance(entry, dict) and "value" in entry:
                    normalized[fname] = entry
                else:
                    normalized[fname] = {
                        "value": entry if entry not in ({}, "") else None,
                        "source_excerpt": None,
                        "page_number": None,
                    }
            warnings = list(state.get("warnings") or []) + res.warnings
            return {
                "extracted_fields": normalized,
                "provider_used": res.provider,
                "model_used": res.model,
                "warnings": warnings,
                "pipeline_trace": _record_node(
                    state,
                    "Information Extraction Agent",
                    "completed",
                    t0,
                    f"Extracted {len(normalized)} fields via {res.provider} ({res.model}).",
                ),
            }
        except (AIProviderError, ConsentRequiredError) as exc:
            retry_count = state.get("retry_count", 0)
            state.get("max_retries", 1)
            warnings = list(state.get("warnings") or [])
            warnings.append(f"Extraction attempt {retry_count + 1} failed: {redact_secrets(str(exc))}")
            return {
                "retry_count": retry_count + 1,
                "warnings": warnings,
                "extracted_fields": state.get("extracted_fields") or {},
                "pipeline_trace": _record_node(
                    state,
                    "Information Extraction Agent",
                    "failed",
                    t0,
                    redact_secrets(str(exc)),
                ),
            }

    def _route_after_extraction(self, state: PipelineState) -> str:
        if state.get("extracted_fields"):
            return "validate"
        if (
            state.get("retry_count", 0) <= state.get("max_retries", 1)
            and state.get("consent_granted", False)
            and self.ai_manager.has_configured_provider()
        ):
            return "retry"
        return "finish"

    async def _evidence_validation_agent(self, state: PipelineState) -> PipelineState:
        t0 = time.perf_counter()
        conv_out = state["conversion_output"]
        assert conv_out is not None
        validated, summary = verify_evidence_and_consistency(
            extracted_fields=state.get("extracted_fields") or {},
            plain_text=conv_out.plain_text,
            markdown=conv_out.markdown,
            pages=conv_out.pages,
            page_count=conv_out.page_count,
            category=state.get("selected_schema") or state.get("predicted_category", "other"),
        )
        return {
            "extracted_fields": validated,
            "validation_summary": summary,
            "pipeline_trace": _record_node(
                state,
                "Evidence Validation Agent",
                "completed",
                t0,
                f"Verified={summary['counts'].get('verified', 0)}, Unverified={summary['counts'].get('unverified', 0)}, Missing={summary['counts'].get('missing', 0)}.",
            ),
        }

    async def _consistency_checking_agent(self, state: PipelineState) -> PipelineState:
        t0 = time.perf_counter()
        summary = state.get("validation_summary") or {}
        conflicts = summary.get("counts", {}).get("conflicting", 0)
        issues = summary.get("issues") or []
        return {
            "pipeline_trace": _record_node(
                state,
                "Consistency Checking Agent",
                "completed" if conflicts == 0 else "warning",
                t0,
                f"Detected {conflicts} conflict(s) and {len(issues)} total validation note(s).",
            )
        }

    async def _export_preparation_agent(self, state: PipelineState) -> PipelineState:
        t0 = time.perf_counter()
        conv_out = state.get("conversion_output")
        if not state.get("conversion_success"):
            final_status = DocumentStatus.FAILED.value
        elif conv_out and conv_out.partial:
            final_status = DocumentStatus.PARTIALLY_COMPLETED.value
        elif state.get("validation_summary"):
            final_status = state["validation_summary"].get(
                "recommended_status", DocumentStatus.COMPLETED.value
            )
        else:
            final_status = DocumentStatus.COMPLETED.value

        return {
            "final_status": final_status,
            "pipeline_trace": _record_node(
                state,
                "Export Preparation Agent",
                "completed",
                t0,
                f"Prepared structured artifacts; final status='{final_status}'.",
            ),
        }
