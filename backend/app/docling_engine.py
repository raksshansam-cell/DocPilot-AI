"""Docling-based document conversion, OCR, layout, and table extraction engine."""

import logging
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from backend.app.config import Settings
from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions
from docling.datamodel.base_models import ConversionStatus, InputFormat
from docling.datamodel.pipeline_options import (
    OcrMode,
    PdfPipelineOptions,
    RapidOcrOptions,
    TableStructureOptions,
)
from docling.datamodel.settings import DEFAULT_PAGE_RANGE
from docling.document_converter import DocumentConverter, ImageFormatOption, PdfFormatOption

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSION_TO_FORMAT: dict[str, InputFormat] = {
    ".pdf": InputFormat.PDF,
    ".docx": InputFormat.DOCX,
    ".pptx": InputFormat.PPTX,
    ".xlsx": InputFormat.XLSX,
    ".png": InputFormat.IMAGE,
    ".jpg": InputFormat.IMAGE,
    ".jpeg": InputFormat.IMAGE,
}


@dataclass
class DoclingProcessingOptions:
    ocr_enabled: bool = True
    ocr_language: str = "en"
    table_extraction_enabled: bool = True
    page_start: int | None = None
    page_end: int | None = None
    force_full_page_ocr: bool = False


@dataclass
class DoclingConversionOutput:
    success: bool
    partial: bool = False
    format_name: str = ""
    page_count: int = 0
    ocr_used: bool = False
    markdown: str = ""
    plain_text: str = ""
    docling_json: dict[str, Any] = field(default_factory=dict)
    layout_items: list[dict[str, Any]] = field(default_factory=list)
    tables: list[dict[str, Any]] = field(default_factory=list)
    figures: list[dict[str, Any]] = field(default_factory=list)
    pages: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    error_message: str = ""
    duration_ms: float = 0.0


def _configure_model_cache(cache_dir: Path) -> None:
    """Configure HuggingFace / Torch / RapidOCR local cache directories."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    hf_dir = cache_dir / "huggingface"
    torch_dir = cache_dir / "torch"
    hf_dir.mkdir(parents=True, exist_ok=True)
    torch_dir.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("HF_HOME", str(hf_dir))
    os.environ.setdefault("TORCH_HOME", str(torch_dir))


def _extract_bbox(prov_item: Any) -> dict[str, Any] | None:
    bbox = getattr(prov_item, "bbox", None)
    if bbox is None:
        return None
    try:
        origin = getattr(bbox, "coord_origin", None)
        origin_str = str(getattr(origin, "value", origin)) if origin is not None else "BOTTOMLEFT"
        return {
            "l": round(float(bbox.l), 2),
            "t": round(float(bbox.t), 2),
            "r": round(float(bbox.r), 2),
            "b": round(float(bbox.b), 2),
            "coord_origin": origin_str,
        }
    except Exception:
        return None


def render_pdf_page_png(file_path: Path, page_number: int, scale: float = 2.0) -> bytes:
    """Render a 1-indexed PDF page to PNG bytes using pypdfium2."""
    import io

    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(str(file_path))
    try:
        if page_number < 1 or page_number > len(pdf):
            raise ValueError(f"Page {page_number} out of range (1..{len(pdf)}).")
        page = pdf[page_number - 1]
        bitmap = page.render(scale=scale)
        pil_img = bitmap.to_pil()
        buf = io.BytesIO()
        pil_img.save(buf, format="PNG")
        page.close()
        return buf.getvalue()
    finally:
        pdf.close()


def _build_pdf_pipeline_options(options: DoclingProcessingOptions) -> PdfPipelineOptions:
    pipeline_options = PdfPipelineOptions()
    pipeline_options.do_ocr = options.ocr_enabled
    pipeline_options.do_table_structure = options.table_extraction_enabled
    pipeline_options.accelerator_options = AcceleratorOptions(
        num_threads=4,
        device=AcceleratorDevice.CPU,
    )
    if options.table_extraction_enabled:
        pipeline_options.table_structure_options = TableStructureOptions(do_cell_matching=True)

    if options.ocr_enabled:
        lang_list = [lang.strip() for lang in options.ocr_language.split(",") if lang.strip()] or ["en"]
        ocr_mode = OcrMode.FULL_PAGE if options.force_full_page_ocr else OcrMode.DEFAULT
        pipeline_options.ocr_options = RapidOcrOptions(
            lang=lang_list,
            mode=ocr_mode,
        )
    return pipeline_options


def _detect_if_pdf_needs_full_page_ocr(file_path: Path) -> bool:
    """Inspect PDF text layer via pypdfium2 to detect image-only / scanned PDFs."""
    try:
        import pypdfium2 as pdfium

        pdf = pdfium.PdfDocument(str(file_path))
        total_chars = 0
        pages_checked = min(len(pdf), 3)
        for idx in range(pages_checked):
            page = pdf[idx]
            textpage = page.get_textpage()
            total_chars += len(textpage.get_text_range().strip())
            textpage.close()
            page.close()
        pdf.close()
        return pages_checked > 0 and total_chars < 20
    except Exception:
        return False


class DoclingEngine:
    """Wraps Docling DocumentConverter with local caching and provenance extraction."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        _configure_model_cache(settings.model_cache_dir)

    def convert_file(
        self,
        file_path: Path,
        options: DoclingProcessingOptions | None = None,
    ) -> DoclingConversionOutput:
        """Convert a document synchronously on CPU and return structured Docling output."""
        opts = options or DoclingProcessingOptions()
        ext = file_path.suffix.lower()
        if ext not in SUPPORTED_EXTENSION_TO_FORMAT:
            return DoclingConversionOutput(
                success=False,
                format_name=ext.lstrip("."),
                error_message=f"Unsupported document format: {ext}",
            )

        start_time = time.perf_counter()
        warnings_list: list[str] = []

        if ext == ".pdf" and opts.ocr_enabled and not opts.force_full_page_ocr:
            if _detect_if_pdf_needs_full_page_ocr(file_path):
                opts.force_full_page_ocr = True
                warnings_list.append(
                    "Detected minimal embedded PDF text; enabled full-page OCR."
                )

        pdf_opts = _build_pdf_pipeline_options(opts)
        img_opts = _build_pdf_pipeline_options(
            DoclingProcessingOptions(
                ocr_enabled=opts.ocr_enabled,
                ocr_language=opts.ocr_language,
                table_extraction_enabled=opts.table_extraction_enabled,
                force_full_page_ocr=True,
            )
        )

        converter = DocumentConverter(
            format_options={
                InputFormat.PDF: PdfFormatOption(pipeline_options=pdf_opts),
                InputFormat.IMAGE: ImageFormatOption(pipeline_options=img_opts),
            }
        )

        page_range = DEFAULT_PAGE_RANGE
        if opts.page_start is not None or opts.page_end is not None:
            p_start = max(1, opts.page_start or 1)
            p_end = min(self.settings.max_pages, opts.page_end or self.settings.max_pages)
            if p_end < p_start:
                p_end = p_start
            page_range = (p_start, p_end)

        try:
            conv_res = converter.convert(
                source=file_path,
                raises_on_error=False,
                max_num_pages=self.settings.max_pages,
                page_range=page_range,
            )
        except Exception as exc:
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
            return DoclingConversionOutput(
                success=False,
                format_name=ext.lstrip("."),
                error_message=f"Docling conversion failed: {exc}",
                duration_ms=duration_ms,
            )

        duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
        for err in getattr(conv_res, "errors", []) or []:
            warnings_list.append(str(getattr(err, "error_message", err)))

        if conv_res.status == ConversionStatus.FAILURE or conv_res.document is None:
            return DoclingConversionOutput(
                success=False,
                format_name=ext.lstrip("."),
                warnings=warnings_list,
                error_message="; ".join(warnings_list) or "Document conversion failed.",
                duration_ms=duration_ms,
            )

        doc = conv_res.document
        partial = conv_res.status == ConversionStatus.PARTIAL_SUCCESS

        markdown = doc.export_to_markdown()
        try:
            plain_text = doc.export_to_text()
        except Exception:
            plain_text = markdown

        try:
            docling_json = doc.export_to_dict()
        except Exception:
            docling_json = {}

        # Extract reading-order layout items with page & bbox provenance
        layout_items: list[dict[str, Any]] = []
        pages_text_map: dict[int, list[str]] = {}
        for idx, item in enumerate(getattr(doc, "texts", []) or []):
            text_val = getattr(item, "text", "") or ""
            label = str(getattr(item, "label", "text"))
            if hasattr(item.label, "value"):
                label = item.label.value
            prov_list = getattr(item, "prov", []) or []
            page_no = None
            bbox = None
            if prov_list:
                page_no = getattr(prov_list[0], "page_no", None)
                bbox = _extract_bbox(prov_list[0])
            if page_no is not None and text_val:
                pages_text_map.setdefault(int(page_no), []).append(text_val)
            layout_items.append(
                {
                    "order": idx,
                    "label": label,
                    "text": text_val,
                    "page_number": page_no,
                    "bbox": bbox,
                }
            )

        # Extract tables using actual Docling TableItem.export_to_dataframe
        tables_out: list[dict[str, Any]] = []
        for t_idx, table in enumerate(getattr(doc, "tables", []) or []):
            prov_list = getattr(table, "prov", []) or []
            page_no = getattr(prov_list[0], "page_no", None) if prov_list else None
            bbox = _extract_bbox(prov_list[0]) if prov_list else None
            headers: list[str] = []
            rows: list[list[str]] = []
            table_md = ""
            try:
                df = table.export_to_dataframe(doc=doc)
                headers = [str(c) for c in df.columns.tolist()]
                rows = [[str(cell) for cell in row] for row in df.values.tolist()]
                table_md = df.to_markdown(index=False)
            except Exception as exc:
                warnings_list.append(f"Table {t_idx + 1} dataframe export warning: {exc}")
            tables_out.append(
                {
                    "table_index": t_idx,
                    "page_number": page_no,
                    "bbox": bbox,
                    "headers": headers,
                    "rows": rows,
                    "row_count": len(rows),
                    "col_count": len(headers),
                    "markdown": table_md,
                }
            )

        # Extract figures & captions
        figures_out: list[dict[str, Any]] = []
        for f_idx, pic in enumerate(getattr(doc, "pictures", []) or []):
            prov_list = getattr(pic, "prov", []) or []
            page_no = getattr(prov_list[0], "page_no", None) if prov_list else None
            bbox = _extract_bbox(prov_list[0]) if prov_list else None
            caption = ""
            try:
                caption = pic.caption_text(doc=doc) or ""
            except Exception:
                caption = ""
            figures_out.append(
                {
                    "figure_index": f_idx,
                    "page_number": page_no,
                    "bbox": bbox,
                    "caption": caption,
                }
            )

        doc_pages = getattr(doc, "pages", {}) or {}
        page_count = len(doc_pages) if doc_pages else max(pages_text_map.keys(), default=1)
        pages_out = []
        for p_no in range(1, page_count + 1):
            p_text = "\n".join(pages_text_map.get(p_no, []))
            if not p_text and page_count == 1:
                p_text = plain_text
            page_obj = doc_pages.get(p_no) if isinstance(doc_pages, dict) else None
            page_size = getattr(page_obj, "size", None)
            p_width = round(float(page_size.width), 2) if page_size else None
            p_height = round(float(page_size.height), 2) if page_size else None
            pages_out.append(
                {
                    "page_number": p_no,
                    "text": p_text,
                    "width": p_width,
                    "height": p_height,
                }
            )

        if ext in {".png", ".jpg", ".jpeg"}:
            ocr_used = bool(opts.ocr_enabled)
        elif ext == ".pdf":
            ocr_used = bool(opts.ocr_enabled and opts.force_full_page_ocr)
        else:
            ocr_used = False

        return DoclingConversionOutput(
            success=True,
            partial=partial,
            format_name=ext.lstrip("."),
            page_count=page_count,
            ocr_used=ocr_used,
            markdown=markdown,
            plain_text=plain_text,
            docling_json=docling_json,
            layout_items=layout_items,
            tables=tables_out,
            figures=figures_out,
            pages=pages_out,
            warnings=warnings_list,
            duration_ms=duration_ms,
        )
