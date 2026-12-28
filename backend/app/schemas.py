"""Pydantic schemas for document processing, extraction, validation, and API models."""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class DocumentCategory(StrEnum):
    INVOICE = "invoice"
    RESUME = "resume"
    CONTRACT = "contract"
    FINANCIAL_REPORT = "financial_report"
    TECHNICAL_REPORT = "technical_report"
    PURCHASE_ORDER = "purchase_order"
    OTHER = "other"


class DocumentStatus(StrEnum):
    UPLOADED = "uploaded"
    PROCESSING = "processing"
    COMPLETED = "completed"
    PARTIALLY_COMPLETED = "partially_completed"
    NEEDS_REVIEW = "needs_review"
    FAILED = "failed"


class ValidationStatus(StrEnum):
    VERIFIED = "verified"
    UNVERIFIED = "unverified"
    MISSING = "missing"
    CONFLICTING = "conflicting"
    HUMAN_REVIEWED = "human_reviewed"


class ProvenanceRef(BaseModel):
    page_number: int | None = None
    bbox: dict[str, float] | None = None
    element_type: str | None = None


class ExtractedFieldValue(BaseModel):
    """Represents a single extracted field with provenance and validation status."""

    value: Any = None
    source_excerpt: str | None = None
    page_number: int | None = None
    provenance: ProvenanceRef | None = None
    validation_status: ValidationStatus = ValidationStatus.MISSING
    validation_note: str = ""
    original_value: Any = None


class InvoiceLineItem(BaseModel):
    description: str | None = None
    quantity: float | None = None
    unit_price: float | None = None
    amount: float | None = None
    source_excerpt: str | None = None
    page_number: int | None = None


class InvoiceSchema(BaseModel):
    invoice_number: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    vendor_name: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    customer_name: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    invoice_date: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    due_date: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    line_items: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    subtotal: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    tax: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    total: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    currency: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)


class ResumeSchema(BaseModel):
    candidate_name: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    contact_fields: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    education: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    technical_skills: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    work_experience: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    certifications: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    projects: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)


class ContractSchema(BaseModel):
    parties: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    agreement_date: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    effective_date: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    expiration_date: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    payment_terms: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    obligations: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    renewal_and_termination_clauses: ExtractedFieldValue = Field(
        default_factory=ExtractedFieldValue
    )


class FinancialReportSchema(BaseModel):
    reporting_period: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    revenue: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    expenses: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    profit: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    financial_metrics: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    currency: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)


class PurchaseOrderSchema(BaseModel):
    order_number: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    supplier: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    buyer: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    order_date: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    items: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    quantities: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    prices: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    total_amount: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)


class TechnicalReportSchema(BaseModel):
    title: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    objectives: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    methodology: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    findings: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)
    recommendations: ExtractedFieldValue = Field(default_factory=ExtractedFieldValue)


SCHEMA_FIELDS_BY_CATEGORY: dict[str, list[str]] = {
    DocumentCategory.INVOICE.value: [
        "invoice_number",
        "vendor_name",
        "customer_name",
        "invoice_date",
        "due_date",
        "line_items",
        "subtotal",
        "tax",
        "total",
        "currency",
    ],
    DocumentCategory.RESUME.value: [
        "candidate_name",
        "contact_fields",
        "education",
        "technical_skills",
        "work_experience",
        "certifications",
        "projects",
    ],
    DocumentCategory.CONTRACT.value: [
        "parties",
        "agreement_date",
        "effective_date",
        "expiration_date",
        "payment_terms",
        "obligations",
        "renewal_and_termination_clauses",
    ],
    DocumentCategory.FINANCIAL_REPORT.value: [
        "reporting_period",
        "revenue",
        "expenses",
        "profit",
        "financial_metrics",
        "currency",
    ],
    DocumentCategory.PURCHASE_ORDER.value: [
        "order_number",
        "supplier",
        "buyer",
        "order_date",
        "items",
        "quantities",
        "prices",
        "total_amount",
    ],
    DocumentCategory.TECHNICAL_REPORT.value: [
        "title",
        "objectives",
        "methodology",
        "findings",
        "recommendations",
    ],
    DocumentCategory.OTHER.value: [
        "title",
        "summary",
        "key_entities",
        "dates",
        "amounts",
    ],
}


class CustomFieldSpec(BaseModel):
    name: str = Field(..., min_length=1, max_length=64)
    description: str = Field(default="", max_length=300)
    required: bool = True


class ExtractionRequest(BaseModel):
    provider: str | None = None
    schema_override: str | None = None
    custom_fields: list[CustomFieldSpec] | None = None


class CorrectionRequest(BaseModel):
    field_path: str
    corrected_value: Any
    reviewer_note: str = ""


class ReprocessRequest(BaseModel):
    ocr_enabled: bool = True
    ocr_language: str = "en"
    table_extraction_enabled: bool = True
    page_start: int | None = None
    page_end: int | None = None


class SettingsUpdateRequest(BaseModel):
    ai_consent_granted: bool | None = None
    default_ocr_enabled: bool | None = None
    default_ocr_language: str | None = None
    default_table_extraction: bool | None = None
    default_provider: str | None = None
    groq_model: str | None = None
    gemini_model: str | None = None
