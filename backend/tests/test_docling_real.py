"""Integration tests for real CPU-based Docling conversion, OCR, and table extraction."""

from pathlib import Path

import pytest
from backend.app.config import Settings
from backend.app.demo_generator import generate_demo_dataset
from backend.app.docling_engine import DoclingEngine, DoclingProcessingOptions


@pytest.fixture(scope="module")
def demo_and_engine(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, DoclingEngine]:
    tmp = tmp_path_factory.mktemp("docling_real")
    demo_dir = tmp / "demo"
    generate_demo_dataset(demo_dir)
    settings = Settings(
        DOCPILOT_DATA_DIR=tmp / "runtime",
        DOCPILOT_UPLOAD_DIR=tmp / "uploads",
        DOCPILOT_EXPORT_DIR=tmp / "exports",
        DOCPILOT_MODEL_CACHE_DIR=Path("data/model_cache"),
        DOCPILOT_DB_PATH=tmp / "runtime" / "test.db",
    )
    settings.ensure_directories()
    engine = DoclingEngine(settings)
    return demo_dir, engine


def test_real_digital_pdf_conversion(demo_and_engine: tuple[Path, DoclingEngine]) -> None:
    demo_dir, engine = demo_and_engine
    pdf_path = demo_dir / "documents" / "invoice_01_northstar_cloud.pdf"
    res = engine.convert_file(pdf_path, DoclingProcessingOptions(ocr_enabled=False, table_extraction_enabled=True))
    assert res.success is True
    assert res.page_count == 1
    assert "INV-2026-1042" in res.markdown
    assert "Northstar Cloud Systems" in res.plain_text
    assert len(res.tables) >= 1


def test_real_scanned_pdf_ocr(demo_and_engine: tuple[Path, DoclingEngine]) -> None:
    demo_dir, engine = demo_and_engine
    pdf_path = demo_dir / "documents" / "invoice_03_scanned_veridian.pdf"
    res = engine.convert_file(pdf_path, DoclingProcessingOptions(ocr_enabled=True, ocr_language="en"))
    assert res.success is True
    assert res.ocr_used is True
    combined = (res.plain_text + "\n" + res.markdown).lower()
    assert "veridian" in combined
    assert "864.00" in combined or "864" in combined


def test_real_png_ocr(demo_and_engine: tuple[Path, DoclingEngine]) -> None:
    demo_dir, engine = demo_and_engine
    png_path = demo_dir / "documents" / "scanned_receipt_note.png"
    res = engine.convert_file(png_path, DoclingProcessingOptions(ocr_enabled=True, ocr_language="en"))
    assert res.success is True
    assert res.ocr_used is True
    combined = (res.plain_text + "\n" + res.markdown).lower()
    assert "cascade" in combined or "rcp-9941" in combined


def test_real_docx_and_pptx_and_xlsx_conversion(demo_and_engine: tuple[Path, DoclingEngine]) -> None:
    demo_dir, engine = demo_and_engine

    docx_res = engine.convert_file(demo_dir / "documents" / "resume_elena_vance.docx")
    assert docx_res.success is True
    assert "Elena Vance" in docx_res.markdown

    pptx_res = engine.convert_file(demo_dir / "documents" / "quarterly_ops_deck.pptx")
    assert pptx_res.success is True
    assert "Operations Intelligence" in pptx_res.markdown

    xlsx_res = engine.convert_file(demo_dir / "documents" / "purchase_order_aurora_4419.xlsx")
    assert xlsx_res.success is True
    assert "PO-2026-4419" in xlsx_res.markdown or "Aurora" in xlsx_res.markdown


def test_real_complex_table_extraction(demo_and_engine: tuple[Path, DoclingEngine]) -> None:
    demo_dir, engine = demo_and_engine
    pdf_path = demo_dir / "documents" / "complex_tables_benchmark.pdf"
    res = engine.convert_file(pdf_path, DoclingProcessingOptions(ocr_enabled=False, table_extraction_enabled=True))
    assert res.success is True
    assert len(res.tables) >= 2
    all_cells = " ".join(
        " ".join(row) for tbl in res.tables for row in tbl.get("rows", [])
    )
    assert "WH-SEA-01" in all_cells
    assert "490" in all_cells


def test_unsupported_format_rejected(demo_and_engine: tuple[Path, DoclingEngine], tmp_path: Path) -> None:
    _, engine = demo_and_engine
    bad_file = tmp_path / "notes.xyz"
    bad_file.write_text("hello", encoding="utf-8")
    res = engine.convert_file(bad_file)
    assert res.success is False
    assert "Unsupported" in res.error_message


def test_ocr_enabled_vs_performed_and_bbox_provenance(
    demo_and_engine: tuple[Path, DoclingEngine],
) -> None:
    demo_dir, engine = demo_and_engine
    # Digital PDF with ocr_enabled=True should NOT report ocr_used=True
    digital_res = engine.convert_file(
        demo_dir / "documents" / "invoice_01_northstar_cloud.pdf",
        DoclingProcessingOptions(ocr_enabled=True, table_extraction_enabled=True),
    )
    assert digital_res.success is True
    assert digital_res.ocr_used is False
    assert digital_res.pages and digital_res.pages[0]["width"] is not None
    assert digital_res.pages[0]["height"] is not None
    boxed_items = [it for it in digital_res.layout_items if it.get("bbox")]
    assert len(boxed_items) > 0
    assert "coord_origin" in boxed_items[0]["bbox"]

    # Scanned image-only PDF with ocr_enabled=True MUST report ocr_used=True
    scanned_res = engine.convert_file(
        demo_dir / "documents" / "invoice_03_scanned_veridian.pdf",
        DoclingProcessingOptions(ocr_enabled=True),
    )
    assert scanned_res.success is True
    assert scanned_res.ocr_used is True
