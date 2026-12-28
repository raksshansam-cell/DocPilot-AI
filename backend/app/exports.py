"""Export generators for Docling JSON, Markdown, plain text, CSVs, and consolidated reports."""

import csv
import io
import json
from typing import Any

from backend.app.security import sanitize_csv_cell


def export_table_csv(table: dict[str, Any]) -> str:
    """Export a single extracted table to CSV with formula-injection protection."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    headers = table.get("headers") or []
    rows = table.get("rows") or []
    if headers:
        writer.writerow([sanitize_csv_cell(h) for h in headers])
    for row in rows:
        writer.writerow([sanitize_csv_cell(cell) for cell in row])
    return buf.getvalue()


def export_extraction_csv(
    extracted_fields: dict[str, Any],
    original_fields: dict[str, Any] | None = None,
) -> str:
    """Export structured extraction fields to CSV, distinguishing source vs corrected values."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "field_name",
            "current_value",
            "original_source_value",
            "is_human_corrected",
            "validation_status",
            "page_number",
            "source_excerpt",
            "validation_note",
        ]
    )
    orig_map = original_fields or {}
    for field_name, entry in extracted_fields.items():
        if not isinstance(entry, dict):
            entry = {"value": entry}
        orig_entry = orig_map.get(field_name) if isinstance(orig_map.get(field_name), dict) else {}
        orig_val = entry.get("original_value", orig_entry.get("value"))
        curr_val = entry.get("value")
        is_corrected = entry.get("validation_status") == "human_reviewed"

        curr_str = json.dumps(curr_val) if isinstance(curr_val, (list, dict)) else curr_val
        orig_str = json.dumps(orig_val) if isinstance(orig_val, (list, dict)) else orig_val

        writer.writerow(
            [
                sanitize_csv_cell(field_name),
                sanitize_csv_cell(curr_str),
                sanitize_csv_cell(orig_str),
                sanitize_csv_cell(str(is_corrected).lower()),
                sanitize_csv_cell(entry.get("validation_status", "")),
                sanitize_csv_cell(entry.get("page_number", "")),
                sanitize_csv_cell(entry.get("source_excerpt", "")),
                sanitize_csv_cell(entry.get("validation_note", "")),
            ]
        )
    return buf.getvalue()


def export_consolidated_report(
    document: dict[str, Any],
    extraction: dict[str, Any] | None = None,
) -> str:
    """Generate a consolidated Markdown processing report for a document."""
    lines = [
        "# DocPilot AI — Consolidated Processing Report",
        "",
        f"- **Document ID**: `{document.get('id')}`",
        f"- **Filename**: `{document.get('filename')}`",
        f"- **Format**: `{document.get('format')}`",
        f"- **SHA-256**: `{document.get('sha256')}`",
        f"- **Status**: `{document.get('status')}`",
        f"- **Pages**: {document.get('page_count', 0)}",
        f"- **OCR Used**: {bool(document.get('ocr_used'))} (Language: `{document.get('ocr_language', 'en')}`)",
        f"- **Tables Detected**: {document.get('table_count', 0)}",
        f"- **Figures Detected**: {document.get('figure_count', 0)}",
        f"- **Processing Duration**: {document.get('processing_duration_ms', 0)} ms",
        "",
    ]

    warnings = json.loads(document.get("warnings_json") or "[]")
    if warnings:
        lines.append("## Warnings")
        for w in warnings:
            lines.append(f"- {w}")
        lines.append("")

    if extraction:
        lines.extend(
            [
                "## AI Classification & Extraction",
                f"- **Predicted Category**: `{extraction.get('predicted_category')}`",
                f"- **Schema**: `{extraction.get('schema_name')}`",
                f"- **Provider / Model**: `{extraction.get('provider')}` / `{extraction.get('model')}`",
                f"- **Explanation**: {extraction.get('classification_explanation')}",
                f"- **Uncertainty Note**: {extraction.get('uncertainty_note')}",
                "",
                "### Extracted Fields",
                "| Field | Value | Status | Page | Excerpt |",
                "| --- | --- | --- | --- | --- |",
            ]
        )
        fields = json.loads(extraction.get("extracted_fields_json") or "{}")
        for fname, entry in fields.items():
            val = entry.get("value") if isinstance(entry, dict) else entry
            st = entry.get("validation_status", "") if isinstance(entry, dict) else ""
            pg = entry.get("page_number", "") if isinstance(entry, dict) else ""
            ex = (entry.get("source_excerpt") or "")[:80].replace("\n", " ") if isinstance(entry, dict) else ""
            lines.append(f"| {fname} | {val} | {st} | {pg} | {ex} |")
        lines.append("")

    lines.extend(
        [
            "## Document Markdown Preview",
            "",
            (document.get("markdown_content") or "")[:4000],
        ]
    )
    return "\n".join(lines)
