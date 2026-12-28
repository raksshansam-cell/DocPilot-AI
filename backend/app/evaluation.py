"""Reproducible evaluation framework for conversion, OCR, tables, and extraction."""

import json
import re
from pathlib import Path
from typing import Any

from backend.app.docling_engine import DoclingEngine, DoclingProcessingOptions


def _normalize(s: Any) -> str:
    if s is None:
        return ""
    return re.sub(r"\s+", " ", str(s)).strip().lower()


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            curr.append(min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def compute_cer(reference: str, hypothesis: str) -> float:
    """Compute Character Error Rate (CER) between reference and OCR hypothesis."""
    ref_norm = _normalize(reference)
    hyp_norm = _normalize(hypothesis)
    if not ref_norm:
        return 0.0 if not hyp_norm else 1.0
    dist = _levenshtein(ref_norm, hyp_norm)
    return round(min(1.0, dist / max(1, len(ref_norm))), 4)


def compute_table_cell_accuracy(
    expected_tables: list[list[list[str]]],
    actual_tables: list[dict[str, Any]],
) -> float | None:
    """Compare expected table cell strings against Docling-extracted table cells."""
    expected_cells: list[str] = []
    for tbl in expected_tables:
        for row in tbl:
            for cell in row:
                val = _normalize(cell)
                if val:
                    expected_cells.append(val)
    if not expected_cells:
        return None

    actual_cells_set: set[str] = set()
    for tbl in actual_tables:
        for h in tbl.get("headers") or []:
            actual_cells_set.add(_normalize(h))
        for row in tbl.get("rows") or []:
            for cell in row:
                actual_cells_set.add(_normalize(cell))

    matched = sum(1 for c in expected_cells if c in actual_cells_set)
    return round(matched / len(expected_cells), 4)


def run_deterministic_evaluation(
    demo_dir: Path,
    engine: DoclingEngine,
) -> dict[str, Any]:
    """Run real CPU-based Docling conversion, OCR, and table extraction over the demo dataset."""
    gt_path = demo_dir / "ground_truth.json"
    if not gt_path.exists():
        raise FileNotFoundError("ground_truth.json not found in demo directory.")
    gt = json.loads(gt_path.read_text(encoding="utf-8"))
    docs = gt.get("documents", [])

    results: list[dict[str, Any]] = []
    success_count = 0
    latencies: list[float] = []
    cer_scores: list[float] = []
    table_accuracies: list[float] = []

    for item in docs:
        file_path = demo_dir / "documents" / item["filename"]
        conv = engine.convert_file(
            file_path,
            DoclingProcessingOptions(
                ocr_enabled=True,
                ocr_language="en",
                table_extraction_enabled=True,
            ),
        )
        if conv.success:
            success_count += 1
        latencies.append(conv.duration_ms)

        cer = None
        if item.get("is_scanned") and item.get("expected_ocr_text"):
            cer = compute_cer(item["expected_ocr_text"], conv.plain_text or conv.markdown)
            cer_scores.append(cer)

        tbl_acc = None
        if item.get("expected_tables"):
            tbl_acc = compute_table_cell_accuracy(item["expected_tables"], conv.tables)
            if tbl_acc is not None:
                table_accuracies.append(tbl_acc)

        results.append(
            {
                "filename": item["filename"],
                "success": conv.success,
                "partial": conv.partial,
                "format": conv.format_name,
                "page_count": conv.page_count,
                "ocr_enabled": True,
                "ocr_performed": conv.ocr_used,
                "ocr_used": conv.ocr_used,
                "tables_detected": len(conv.tables),
                "duration_ms": conv.duration_ms,
                "ocr_cer": cer,
                "table_cell_accuracy": tbl_acc,
                "error": conv.error_message,
            }
        )

    total = len(docs)
    metrics = {
        "evaluation_mode": "deterministic_docling_cpu",
        "total_documents": total,
        "conversion_success_rate": round(success_count / total, 4) if total else 0.0,
        "avg_ocr_cer": round(sum(cer_scores) / len(cer_scores), 4) if cer_scores else None,
        "avg_ocr_accuracy": (
            round(1.0 - (sum(cer_scores) / len(cer_scores)), 4) if cer_scores else None
        ),
        "avg_table_cell_accuracy": (
            round(sum(table_accuracies) / len(table_accuracies), 4)
            if table_accuracies
            else None
        ),
        "avg_processing_latency_ms": (
            round(sum(latencies) / len(latencies), 2) if latencies else 0.0
        ),
    }
    return {"metrics": metrics, "details": {"documents": results}}


def evaluate_extraction_predictions(
    ground_truth_docs: list[dict[str, Any]],
    predictions_by_filename: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Compute classification accuracy, exact/normalized match, precision, recall, F1, and evidence accuracy."""
    cls_total = 0
    cls_correct = 0
    tp = fp = fn = 0
    exact_matches = 0
    norm_matches = 0
    total_gt_fields = 0
    missing_detected = 0
    missing_total = 0
    evidence_verified = 0
    evidence_total = 0

    per_doc: list[dict[str, Any]] = []
    for gt_doc in ground_truth_docs:
        fname = gt_doc["filename"]
        pred = predictions_by_filename.get(fname)
        if not pred:
            continue

        cls_total += 1
        pred_cat = pred.get("predicted_category")
        if pred_cat == gt_doc.get("category"):
            cls_correct += 1

        exp_fields = gt_doc.get("expected_fields") or {}
        pred_fields = pred.get("extracted_fields") or {}

        doc_tp = doc_total = 0
        for field_name, exp_val in exp_fields.items():
            total_gt_fields += 1
            doc_total += 1
            p_entry = pred_fields.get(field_name) or {}
            p_val = p_entry.get("value") if isinstance(p_entry, dict) else p_entry
            if p_val is not None and str(p_val).strip() != "":
                if str(p_val).strip() == str(exp_val).strip():
                    exact_matches += 1
                if _normalize(p_val) == _normalize(exp_val):
                    tp += 1
                    doc_tp += 1
                    norm_matches += 1
                else:
                    fp += 1
                    fn += 1
            else:
                fn += 1

            if isinstance(p_entry, dict) and p_entry.get("value") is not None:
                evidence_total += 1
                if p_entry.get("validation_status") == "verified":
                    evidence_verified += 1

        # Missing-field identification check
        for field_name, p_entry in pred_fields.items():
            if field_name not in exp_fields:
                missing_total += 1
                if isinstance(p_entry, dict) and p_entry.get("validation_status") == "missing":
                    missing_detected += 1

        per_doc.append(
            {
                "filename": fname,
                "predicted_category": pred_cat,
                "expected_category": gt_doc.get("category"),
                "field_accuracy": round(doc_tp / doc_total, 4) if doc_total else 1.0,
            }
        )

    precision = round(tp / (tp + fp), 4) if (tp + fp) else 0.0
    recall = round(tp / (tp + fn), 4) if (tp + fn) else 0.0
    f1 = round((2 * precision * recall) / (precision + recall), 4) if (precision + recall) else 0.0

    return {
        "metrics": {
            "classification_accuracy": round(cls_correct / cls_total, 4) if cls_total else 0.0,
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "exact_match_accuracy": round(exact_matches / total_gt_fields, 4) if total_gt_fields else 0.0,
            "normalized_match_accuracy": round(norm_matches / total_gt_fields, 4) if total_gt_fields else 0.0,
            "missing_field_identification_rate": (
                round(missing_detected / missing_total, 4) if missing_total else None
            ),
            "evidence_validation_accuracy": (
                round(evidence_verified / evidence_total, 4) if evidence_total else None
            ),
            "evaluated_documents": cls_total,
        },
        "details": {"documents": per_doc},
    }
