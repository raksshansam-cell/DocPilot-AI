"""Evidence provenance verification and cross-field consistency validation."""

import re
from datetime import datetime
from typing import Any

from backend.app.schemas import DocumentCategory, ValidationStatus


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip().lower()


def _parse_number(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    if not s:
        return None
    # Strip currency symbols and commas
    cleaned = re.sub(r"[^\d.\-]", "", s.replace(",", ""))
    if not cleaned or cleaned in {"-", "."}:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _parse_date(val: Any) -> datetime | None:
    if not val:
        return None
    s = str(val).strip()
    for fmt in (
        "%Y-%m-%d",
        "%m/%d/%Y",
        "%d/%m/%Y",
        "%B %d, %Y",
        "%b %d, %Y",
        "%Y/%m/%d",
        "%d-%m-%Y",
    ):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def _value_is_empty(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, str) and not val.strip():
        return True
    if isinstance(val, (list, dict)) and len(val) == 0:
        return True
    return False


def _verify_excerpt_in_text(excerpt: str | None, full_text_norm: str, page_texts_norm: dict[int, str], page_no: int | None) -> tuple[bool, str]:
    if not excerpt or not excerpt.strip():
        return False, "No source excerpt provided."
    ex_norm = _normalize_text(excerpt)
    if len(ex_norm) < 2:
        return False, "Source excerpt too short to verify."

    # Check exact normalized substring or prefix/key tokens
    in_full = ex_norm in full_text_norm
    if not in_full:
        # Try stripping punctuation differences
        ex_alnum = re.sub(r"[^a-z0-9 ]", "", ex_norm)
        full_alnum = re.sub(r"[^a-z0-9 ]", "", full_text_norm)
        in_full = bool(ex_alnum and ex_alnum in full_alnum)

    if not in_full:
        return False, "Source excerpt not found in converted document text."

    if page_no is not None and page_no in page_texts_norm:
        p_norm = page_texts_norm[page_no]
        if ex_norm not in p_norm:
            ex_alnum = re.sub(r"[^a-z0-9 ]", "", ex_norm)
            p_alnum = re.sub(r"[^a-z0-9 ]", "", p_norm)
            if ex_alnum and ex_alnum not in p_alnum:
                return True, f"Excerpt found in document, but not confirmed on page {page_no}."

    return True, "Source excerpt verified in document."


def verify_evidence_and_consistency(
    extracted_fields: dict[str, Any],
    plain_text: str,
    markdown: str,
    pages: list[dict[str, Any]],
    page_count: int,
    category: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Validate field provenance, missing fields, unsupported values, and arithmetic/date consistency."""
    full_text_norm = _normalize_text(f"{plain_text}\n{markdown}")
    page_texts_norm = {
        int(p["page_number"]): _normalize_text(p.get("text", ""))
        for p in pages
        if p.get("page_number") is not None
    }

    validated: dict[str, Any] = {}
    issues: list[dict[str, Any]] = []
    counts = {
        ValidationStatus.VERIFIED.value: 0,
        ValidationStatus.UNVERIFIED.value: 0,
        ValidationStatus.MISSING.value: 0,
        ValidationStatus.CONFLICTING.value: 0,
        ValidationStatus.HUMAN_REVIEWED.value: 0,
    }

    for field_name, raw_entry in extracted_fields.items():
        if isinstance(raw_entry, dict) and "value" in raw_entry:
            entry = dict(raw_entry)
        else:
            entry = {
                "value": raw_entry,
                "source_excerpt": None,
                "page_number": None,
                "validation_status": ValidationStatus.UNVERIFIED.value,
                "validation_note": "",
            }

        val = entry.get("value")
        existing_status = entry.get("validation_status")
        page_no = entry.get("page_number")

        # Validate page provenance bounds
        if page_no is not None:
            try:
                p_int = int(page_no)
                if p_int < 1 or (page_count > 0 and p_int > page_count):
                    issues.append(
                        {
                            "field": field_name,
                            "severity": "warning",
                            "type": "invalid_page_provenance",
                            "message": f"Page number {p_int} is outside document range (1..{page_count}).",
                        }
                    )
                    page_no = None
                    entry["page_number"] = None
            except (TypeError, ValueError):
                page_no = None
                entry["page_number"] = None

        if existing_status == ValidationStatus.HUMAN_REVIEWED.value:
            entry["validation_status"] = ValidationStatus.HUMAN_REVIEWED.value
            validated[field_name] = entry
            continue

        if _value_is_empty(val):
            entry["value"] = None
            entry["validation_status"] = ValidationStatus.MISSING.value
            entry["validation_note"] = "Missing in document or not extracted."
            issues.append(
                {
                    "field": field_name,
                    "severity": "info",
                    "type": "missing_field",
                    "message": f"Required/schema field '{field_name}' is missing.",
                }
            )
            validated[field_name] = entry
            continue

        excerpt_ok, excerpt_note = _verify_excerpt_in_text(
            entry.get("source_excerpt"),
            full_text_norm,
            page_texts_norm,
            page_no,
        )

        # Also check if scalar value appears in text when excerpt is missing/unverified
        value_supported = excerpt_ok
        if not value_supported and isinstance(val, (str, int, float)):
            val_norm = _normalize_text(str(val))
            if len(val_norm) >= 2 and val_norm in full_text_norm:
                value_supported = True
                excerpt_note = "Value matched in document text, but source excerpt could not be verified."

        if excerpt_ok:
            entry["validation_status"] = ValidationStatus.VERIFIED.value
            entry["validation_note"] = excerpt_note
        elif value_supported:
            entry["validation_status"] = ValidationStatus.UNVERIFIED.value
            entry["validation_note"] = excerpt_note
            issues.append(
                {
                    "field": field_name,
                    "severity": "warning",
                    "type": "unverified_excerpt",
                    "message": f"Field '{field_name}': {excerpt_note}",
                }
            )
        else:
            entry["validation_status"] = ValidationStatus.UNVERIFIED.value
            entry["validation_note"] = "Unsupported value: neither excerpt nor value found in document text."
            issues.append(
                {
                    "field": field_name,
                    "severity": "warning",
                    "type": "unsupported_value",
                    "message": f"Field '{field_name}' value could not be grounded in document text.",
                }
            )

        validated[field_name] = entry

    # Category-specific consistency checks
    if category == DocumentCategory.INVOICE.value:
        _check_invoice_consistency(validated, issues)
    elif category == DocumentCategory.CONTRACT.value:
        _check_contract_consistency(validated, issues)
    elif category == DocumentCategory.FINANCIAL_REPORT.value:
        _check_financial_consistency(validated, issues)

    # Recount final statuses
    for entry in validated.values():
        st = entry.get("validation_status", ValidationStatus.UNVERIFIED.value)
        counts[st] = counts.get(st, 0) + 1

    has_conflicts = counts[ValidationStatus.CONFLICTING.value] > 0
    total_fields = len(validated)
    missing_count = counts[ValidationStatus.MISSING.value]

    if has_conflicts:
        recommended_status = "needs_review"
    elif total_fields > 0 and missing_count == total_fields:
        recommended_status = "partially_completed"
    elif missing_count > 0 or counts[ValidationStatus.UNVERIFIED.value] > 0:
        recommended_status = "needs_review"
    else:
        recommended_status = "completed"

    summary = {
        "counts": counts,
        "total_fields": total_fields,
        "issues": issues,
        "recommended_status": recommended_status,
    }
    return validated, summary


def _flag_conflict(validated: dict[str, Any], field_name: str, message: str, issues: list[dict[str, Any]]) -> None:
    if field_name in validated and validated[field_name].get("validation_status") != ValidationStatus.HUMAN_REVIEWED.value:
        validated[field_name]["validation_status"] = ValidationStatus.CONFLICTING.value
        validated[field_name]["validation_note"] = message
    issues.append(
        {
            "field": field_name,
            "severity": "error",
            "type": "consistency_conflict",
            "message": message,
        }
    )


def _check_invoice_consistency(validated: dict[str, Any], issues: list[dict[str, Any]]) -> None:
    subtotal = _parse_number(validated.get("subtotal", {}).get("value"))
    tax = _parse_number(validated.get("tax", {}).get("value"))
    total = _parse_number(validated.get("total", {}).get("value"))
    line_items = validated.get("line_items", {}).get("value")

    if isinstance(line_items, list) and line_items:
        line_sum = 0.0
        has_amounts = False
        seen_descriptions: set[str] = set()
        for idx, item in enumerate(line_items):
            if not isinstance(item, dict):
                continue
            desc = str(item.get("description", "")).strip().lower()
            if desc and desc in seen_descriptions:
                issues.append(
                    {
                        "field": "line_items",
                        "severity": "warning",
                        "type": "duplicate_line_item",
                        "message": f"Possible duplicate line item detected: '{item.get('description')}'.",
                    }
                )
            if desc:
                seen_descriptions.add(desc)

            qty = _parse_number(item.get("quantity"))
            price = _parse_number(item.get("unit_price"))
            amt = _parse_number(item.get("amount"))
            if qty is not None and price is not None and amt is not None:
                expected = round(qty * price, 2)
                if abs(expected - amt) > 0.05:
                    _flag_conflict(
                        validated,
                        "line_items",
                        f"Line item {idx + 1} arithmetic mismatch: {qty} * {price} = {expected}, got {amt}.",
                        issues,
                    )
            if amt is not None:
                line_sum += amt
                has_amounts = True

        if has_amounts and subtotal is not None:
            if abs(round(line_sum, 2) - subtotal) > 0.05:
                _flag_conflict(
                    validated,
                    "subtotal",
                    f"Line items sum ({line_sum:.2f}) does not match subtotal ({subtotal:.2f}).",
                    issues,
                )

    if subtotal is not None and tax is not None and total is not None:
        expected_total = round(subtotal + tax, 2)
        if abs(expected_total - total) > 0.05:
            _flag_conflict(
                validated,
                "total",
                f"Invoice arithmetic mismatch: subtotal ({subtotal:.2f}) + tax ({tax:.2f}) = {expected_total:.2f}, got total {total:.2f}.",
                issues,
            )

    inv_date = _parse_date(validated.get("invoice_date", {}).get("value"))
    due_date = _parse_date(validated.get("due_date", {}).get("value"))
    if inv_date and due_date and due_date < inv_date:
        _flag_conflict(
            validated,
            "due_date",
            "Due date is earlier than invoice date.",
            issues,
        )

    currency = str(validated.get("currency", {}).get("value") or "").strip().upper()
    if currency and len(currency) not in (1, 3):
        issues.append(
            {
                "field": "currency",
                "severity": "warning",
                "type": "currency_format",
                "message": f"Non-standard currency identifier: '{currency}'.",
            }
        )


def _check_contract_consistency(validated: dict[str, Any], issues: list[dict[str, Any]]) -> None:
    agg_date = _parse_date(validated.get("agreement_date", {}).get("value"))
    eff_date = _parse_date(validated.get("effective_date", {}).get("value"))
    exp_date = _parse_date(validated.get("expiration_date", {}).get("value"))

    if eff_date and exp_date and exp_date < eff_date:
        _flag_conflict(
            validated,
            "expiration_date",
            "Contract expiration date is earlier than effective date.",
            issues,
        )
    if agg_date and exp_date and exp_date < agg_date:
        _flag_conflict(
            validated,
            "expiration_date",
            "Contract expiration date is earlier than agreement date.",
            issues,
        )


def _check_financial_consistency(validated: dict[str, Any], issues: list[dict[str, Any]]) -> None:
    rev = _parse_number(validated.get("revenue", {}).get("value"))
    exp = _parse_number(validated.get("expenses", {}).get("value"))
    prof = _parse_number(validated.get("profit", {}).get("value"))
    if rev is not None and exp is not None and prof is not None:
        expected_prof = round(rev - exp, 2)
        if abs(expected_prof - prof) > max(1.0, abs(rev) * 0.02):
            issues.append(
                {
                    "field": "profit",
                    "severity": "warning",
                    "type": "profit_reconciliation",
                    "message": f"Reported profit ({prof}) differs from revenue - expenses ({expected_prof}); check taxes/non-operating items.",
                }
            )
