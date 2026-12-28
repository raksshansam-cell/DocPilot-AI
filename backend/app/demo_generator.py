"""Synthetic demonstration dataset generator with known ground truth."""

import json
from pathlib import Path
from typing import Any

from docx import Document as DocxDocument
from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _get_font(size: int = 24) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in (
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/consola.ttf",
        "C:/Windows/Fonts/calibri.ttf",
    ):
        if Path(candidate).exists():
            try:
                return ImageFont.truetype(candidate, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _make_pdf_from_flowables(out_path: Path, story: list[Any]) -> None:
    doc = SimpleDocTemplate(str(out_path), pagesize=LETTER, topMargin=54, bottomMargin=54)
    doc.build(story)


def _create_digital_invoice_1(out_path: Path) -> dict[str, Any]:
    styles = getSampleStyleSheet()
    story = [
        Paragraph("<b>INVOICE</b>", styles["Title"]),
        Spacer(1, 8),
        Paragraph("<b>Vendor:</b> Northstar Cloud Systems Inc.", styles["Normal"]),
        Paragraph("<b>Customer:</b> Apex Retail Holdings LLC", styles["Normal"]),
        Paragraph("<b>Invoice Number:</b> INV-2026-1042", styles["Normal"]),
        Paragraph("<b>Invoice Date:</b> 2026-10-01", styles["Normal"]),
        Paragraph("<b>Due Date:</b> 2026-10-31", styles["Normal"]),
        Paragraph("<b>Currency:</b> USD", styles["Normal"]),
        Spacer(1, 14),
    ]
    data = [
        ["Description", "Quantity", "Unit Price", "Amount"],
        ["Managed Kubernetes Cluster", "2", "1200.00", "2400.00"],
        ["Object Storage Tier (TB)", "10", "45.00", "450.00"],
        ["24/7 Enterprise Support", "1", "650.00", "650.00"],
    ]
    tbl = Table(data, colWidths=[3.0 * inch, 1.0 * inch, 1.2 * inch, 1.2 * inch])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ]
        )
    )
    story.extend(
        [
            tbl,
            Spacer(1, 14),
            Paragraph("<b>Subtotal:</b> 3500.00 USD", styles["Normal"]),
            Paragraph("<b>Tax:</b> 280.00 USD", styles["Normal"]),
            Paragraph("<b>Total:</b> 3780.00 USD", styles["Normal"]),
        ]
    )
    _make_pdf_from_flowables(out_path, story)
    return {
        "filename": out_path.name,
        "category": "invoice",
        "is_scanned": False,
        "expected_fields": {
            "invoice_number": "INV-2026-1042",
            "vendor_name": "Northstar Cloud Systems Inc.",
            "customer_name": "Apex Retail Holdings LLC",
            "invoice_date": "2026-10-01",
            "due_date": "2026-10-31",
            "subtotal": "3500.00",
            "tax": "280.00",
            "total": "3780.00",
            "currency": "USD",
        },
        "expected_tables": [data],
    }


def _create_digital_invoice_2(out_path: Path) -> dict[str, Any]:
    styles = getSampleStyleSheet()
    story = [
        Paragraph("<b>COMMERCIAL INVOICE</b>", styles["Title"]),
        Spacer(1, 8),
        Paragraph("<b>Vendor:</b> BlueCrest Logistics Ltd.", styles["Normal"]),
        Paragraph("<b>Customer:</b> Meridian BioLabs Corp.", styles["Normal"]),
        Paragraph("<b>Invoice Number:</b> BC-88219", styles["Normal"]),
        Paragraph("<b>Invoice Date:</b> 2026-11-05", styles["Normal"]),
        Paragraph("<b>Due Date:</b> 2026-12-05", styles["Normal"]),
        Paragraph("<b>Currency:</b> EUR", styles["Normal"]),
        Spacer(1, 14),
    ]
    data = [
        ["Description", "Quantity", "Unit Price", "Amount"],
        ["Cold-Chain Air Freight", "3", "900.00", "2700.00"],
        ["Customs Brokerage Fee", "1", "300.00", "300.00"],
    ]
    tbl = Table(data, colWidths=[3.0 * inch, 1.0 * inch, 1.2 * inch, 1.2 * inch])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ]
        )
    )
    story.extend(
        [
            tbl,
            Spacer(1, 14),
            Paragraph("<b>Subtotal:</b> 3000.00 EUR", styles["Normal"]),
            Paragraph("<b>Tax:</b> 600.00 EUR", styles["Normal"]),
            Paragraph("<b>Total:</b> 3600.00 EUR", styles["Normal"]),
        ]
    )
    _make_pdf_from_flowables(out_path, story)
    return {
        "filename": out_path.name,
        "category": "invoice",
        "is_scanned": False,
        "expected_fields": {
            "invoice_number": "BC-88219",
            "vendor_name": "BlueCrest Logistics Ltd.",
            "customer_name": "Meridian BioLabs Corp.",
            "invoice_date": "2026-11-05",
            "due_date": "2026-12-05",
            "subtotal": "3000.00",
            "tax": "600.00",
            "total": "3600.00",
            "currency": "EUR",
        },
        "expected_tables": [data],
    }


def _create_scanned_invoice_pdf(out_path: Path) -> dict[str, Any]:
    """Render an invoice onto a raster image and save as an image-only PDF (no text layer)."""
    lines = [
        "VERIDIAN INDUSTRIAL SUPPLY",
        "INVOICE: VRD-2026-771",
        "Bill To: Summit Manufacturing Co.",
        "Invoice Date: 2026-09-15",
        "Due Date: 2026-10-15",
        "Currency: USD",
        "",
        "Item: Precision Bearing Kit   Qty: 5   Unit: 120.00   Amount: 600.00",
        "Item: Hydraulic Seal Pack     Qty: 4   Unit: 50.00    Amount: 200.00",
        "",
        "Subtotal: 800.00",
        "Tax: 64.00",
        "Total: 864.00",
    ]
    img = Image.new("RGB", (1240, 1600), "white")
    draw = ImageDraw.Draw(img)
    font_title = _get_font(36)
    font_body = _get_font(26)
    y = 90
    for idx, line in enumerate(lines):
        draw.text((80, y), line, fill="black", font=font_title if idx == 0 else font_body)
        y += 65 if line else 35

    img.save(str(out_path), "PDF", resolution=150.0)
    return {
        "filename": out_path.name,
        "category": "invoice",
        "is_scanned": True,
        "expected_ocr_text": "\n".join(line for line in lines if line),
        "expected_fields": {
            "invoice_number": "VRD-2026-771",
            "vendor_name": "VERIDIAN INDUSTRIAL SUPPLY",
            "customer_name": "Summit Manufacturing Co.",
            "invoice_date": "2026-09-15",
            "due_date": "2026-10-15",
            "subtotal": "800.00",
            "tax": "64.00",
            "total": "864.00",
            "currency": "USD",
        },
        "expected_tables": [],
    }


def _create_scanned_image_png(out_path: Path) -> dict[str, Any]:
    lines = [
        "PURCHASE RECEIPT - CASCADE OFFICE DEPOT",
        "Receipt ID: RCP-9941",
        "Date: 2026-10-12",
        "Ergonomic Desk Chair x 2 = 540.00 USD",
        "USB-C Docking Station x 1 = 160.00 USD",
        "Total Paid: 700.00 USD",
    ]
    img = Image.new("RGB", (1100, 750), "white")
    draw = ImageDraw.Draw(img)
    font_title = _get_font(30)
    font_body = _get_font(24)
    y = 70
    for idx, line in enumerate(lines):
        draw.text((60, y), line, fill="black", font=font_title if idx == 0 else font_body)
        y += 70
    img.save(str(out_path), "PNG")
    return {
        "filename": out_path.name,
        "category": "invoice",
        "is_scanned": True,
        "expected_ocr_text": "\n".join(lines),
        "expected_fields": {
            "invoice_number": "RCP-9941",
            "vendor_name": "CASCADE OFFICE DEPOT",
            "invoice_date": "2026-10-12",
            "total": "700.00",
            "currency": "USD",
        },
        "expected_tables": [],
    }


def _create_resume_docx(out_path: Path) -> dict[str, Any]:
    doc = DocxDocument()
    doc.add_heading("Elena Vance", level=1)
    doc.add_paragraph("Email: elena.vance@example.org | Phone: +1-555-0194 | Seattle, WA")
    doc.add_heading("Education", level=2)
    doc.add_paragraph("M.S. in Computer Science, Pacific Northwest University (2021)")
    doc.add_heading("Technical Skills", level=2)
    doc.add_paragraph("Python, FastAPI, TypeScript, React, PyTorch, SQLite, Docker")
    doc.add_heading("Work Experience", level=2)
    doc.add_paragraph("Senior ML Engineer, Silverline Analytics (2022 - Present)")
    doc.add_heading("Certifications", level=2)
    doc.add_paragraph("AWS Certified Machine Learning - Specialty")
    doc.add_heading("Projects", level=2)
    doc.add_paragraph("OpenTableParser: Automated financial table extraction pipeline")
    doc.save(str(out_path))
    return {
        "filename": out_path.name,
        "category": "resume",
        "is_scanned": False,
        "expected_fields": {
            "candidate_name": "Elena Vance",
            "contact_fields": "elena.vance@example.org",
            "education": "M.S. in Computer Science, Pacific Northwest University (2021)",
            "technical_skills": "Python, FastAPI, TypeScript, React, PyTorch, SQLite, Docker",
            "work_experience": "Senior ML Engineer, Silverline Analytics (2022 - Present)",
            "certifications": "AWS Certified Machine Learning - Specialty",
            "projects": "OpenTableParser: Automated financial table extraction pipeline",
        },
        "expected_tables": [],
    }


def _create_contract_pdf(out_path: Path) -> dict[str, Any]:
    styles = getSampleStyleSheet()
    story = [
        Paragraph("<b>MASTER SERVICES AGREEMENT</b>", styles["Title"]),
        Spacer(1, 10),
        Paragraph("<b>Parties:</b> Horizon Robotics Inc. (Provider) and Harborview Logistics (Client).", styles["Normal"]),
        Paragraph("<b>Agreement Date:</b> 2026-01-10", styles["Normal"]),
        Paragraph("<b>Effective Date:</b> 2026-02-01", styles["Normal"]),
        Paragraph("<b>Expiration Date:</b> 2028-01-31", styles["Normal"]),
        Spacer(1, 10),
        Paragraph("<b>Payment Terms:</b> Net 30 days from invoice date, 15,000 USD monthly retainer.", styles["Normal"]),
        Paragraph("<b>Obligations:</b> Provider shall maintain 99.9% platform uptime and deliver monthly telemetry audits.", styles["Normal"]),
        Paragraph("<b>Renewal and Termination Clauses:</b> Auto-renews annually unless written notice is provided 60 days prior to expiration.", styles["Normal"]),
    ]
    _make_pdf_from_flowables(out_path, story)
    return {
        "filename": out_path.name,
        "category": "contract",
        "is_scanned": False,
        "expected_fields": {
            "parties": "Horizon Robotics Inc. and Harborview Logistics",
            "agreement_date": "2026-01-10",
            "effective_date": "2026-02-01",
            "expiration_date": "2028-01-31",
            "payment_terms": "Net 30 days from invoice date, 15,000 USD monthly retainer",
            "obligations": "Maintain 99.9% platform uptime and deliver monthly telemetry audits",
            "renewal_and_termination_clauses": "Auto-renews annually unless written notice is provided 60 days prior to expiration",
        },
        "expected_tables": [],
    }


def _create_financial_report_pdf(out_path: Path) -> dict[str, Any]:
    styles = getSampleStyleSheet()
    data = [
        ["Metric", "Q4 2026 (USD)", "Q4 2025 (USD)"],
        ["Revenue", "12400000", "10800000"],
        ["Expenses", "8900000", "8100000"],
        ["Net Profit", "3500000", "2700000"],
        ["Operating Margin", "28.2%", "25.0%"],
    ]
    tbl = Table(data, colWidths=[2.4 * inch, 1.8 * inch, 1.8 * inch])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ]
        )
    )
    story = [
        Paragraph("<b>SOLARIS ENERGY CORP - Q4 2026 FINANCIAL REPORT</b>", styles["Title"]),
        Spacer(1, 8),
        Paragraph("<b>Reporting Period:</b> Q4 2026", styles["Normal"]),
        Paragraph("<b>Currency:</b> USD", styles["Normal"]),
        Spacer(1, 12),
        tbl,
    ]
    _make_pdf_from_flowables(out_path, story)
    return {
        "filename": out_path.name,
        "category": "financial_report",
        "is_scanned": False,
        "expected_fields": {
            "reporting_period": "Q4 2026",
            "revenue": "12400000",
            "expenses": "8900000",
            "profit": "3500000",
            "financial_metrics": "Operating Margin 28.2%",
            "currency": "USD",
        },
        "expected_tables": [data],
    }


def _create_technical_report_pdf(out_path: Path) -> dict[str, Any]:
    styles = getSampleStyleSheet()
    story = [
        Paragraph("<b>Acoustic Vibration Analysis of Wind Turbine Gearbox V2</b>", styles["Title"]),
        Spacer(1, 10),
        Paragraph("<b>Objectives:</b> Evaluate bearing wear signatures under variable wind loads.", styles["Normal"]),
        Paragraph("<b>Methodology:</b> Collected 10 kHz accelerometer telemetry across 48 operating hours using FFT spectral analysis.", styles["Normal"]),
        Paragraph("<b>Findings:</b> Harmonic peaks at 420 Hz correlated with early stage outer-race pitting.", styles["Normal"]),
        Paragraph("<b>Recommendations:</b> Deploy continuous edge vibration alerts and schedule lubrication inspection every 90 days.", styles["Normal"]),
    ]
    _make_pdf_from_flowables(out_path, story)
    return {
        "filename": out_path.name,
        "category": "technical_report",
        "is_scanned": False,
        "expected_fields": {
            "title": "Acoustic Vibration Analysis of Wind Turbine Gearbox V2",
            "objectives": "Evaluate bearing wear signatures under variable wind loads.",
            "methodology": "Collected 10 kHz accelerometer telemetry across 48 operating hours using FFT spectral analysis.",
            "findings": "Harmonic peaks at 420 Hz correlated with early stage outer-race pitting.",
            "recommendations": "Deploy continuous edge vibration alerts and schedule lubrication inspection every 90 days.",
        },
        "expected_tables": [],
    }


def _create_purchase_order_xlsx(out_path: Path) -> dict[str, Any]:
    wb = Workbook()
    ws = wb.active
    ws.title = "PurchaseOrder"
    rows = [
        ["PURCHASE ORDER", "PO-2026-4419", "", ""],
        ["Supplier", "Aurora Semiconductor Supply", "Buyer", "Kestrel Hardware Labs"],
        ["Order Date", "2026-10-20", "Total Amount", "4250.00"],
        ["Item", "Quantity", "Unit Price", "Line Total"],
        ["ARM Cortex-M7 MCU", 100, 22.50, 2250.00],
        ["Industrial Temp Sensor", 200, 10.00, 2000.00],
    ]
    for r in rows:
        ws.append(r)
    wb.save(str(out_path))
    return {
        "filename": out_path.name,
        "category": "purchase_order",
        "is_scanned": False,
        "expected_fields": {
            "order_number": "PO-2026-4419",
            "supplier": "Aurora Semiconductor Supply",
            "buyer": "Kestrel Hardware Labs",
            "order_date": "2026-10-20",
            "total_amount": "4250.00",
        },
        "expected_tables": [rows],
    }


def _create_complex_tables_pdf(out_path: Path) -> dict[str, Any]:
    styles = getSampleStyleSheet()
    t1_data = [
        ["Region", "Warehouse", "SKU Count", "Fill Rate", "Backorders"],
        ["North", "WH-SEA-01", "1420", "98.4%", "12"],
        ["South", "WH-DAL-02", "1180", "96.9%", "27"],
        ["East", "WH-BOS-03", "1650", "99.1%", "6"],
    ]
    t2_data = [
        ["Quarter", "Inbound Shipments", "Outbound Shipments", "Damage Rate"],
        ["Q1", "410", "398", "0.3%"],
        ["Q2", "445", "432", "0.2%"],
        ["Q3", "490", "481", "0.2%"],
    ]
    t1 = Table(t1_data, colWidths=[1.1 * inch, 1.4 * inch, 1.1 * inch, 1.1 * inch, 1.1 * inch])
    t1.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black), ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey)]))
    t2 = Table(t2_data, colWidths=[1.2 * inch, 1.6 * inch, 1.6 * inch, 1.4 * inch])
    t2.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black), ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey)]))

    story = [
        Paragraph("<b>Regional Fulfillment & Shipment Summary</b>", styles["Title"]),
        Spacer(1, 10),
        Paragraph("Table 1: Warehouse Inventory & Fill Rate", styles["Heading2"]),
        t1,
        Spacer(1, 18),
        Paragraph("Table 2: Quarterly Shipment Throughput", styles["Heading2"]),
        t2,
    ]
    _make_pdf_from_flowables(out_path, story)
    return {
        "filename": out_path.name,
        "category": "technical_report",
        "is_scanned": False,
        "expected_fields": {"title": "Regional Fulfillment & Shipment Summary"},
        "expected_tables": [t1_data, t2_data],
    }


def _create_presentation_pptx(out_path: Path) -> dict[str, Any]:
    prs = Presentation()
    slide1 = prs.slides.add_slide(prs.slide_layouts[1])
    slide1.shapes.title.text = "Q4 Operations Intelligence Review"
    slide1.placeholders[1].text = "Prepared by Orion Systems Operations\nTarget Latency: < 2.5s per document"

    slide2 = prs.slides.add_slide(prs.slide_layouts[1])
    slide2.shapes.title.text = "Key Operational Recommendations"
    slide2.placeholders[1].text = "1. Automate invoice arithmetic checks\n2. Enable RapidOCR fallback for scanned PDFs"
    prs.save(str(out_path))
    return {
        "filename": out_path.name,
        "category": "technical_report",
        "is_scanned": False,
        "expected_fields": {"title": "Q4 Operations Intelligence Review"},
        "expected_tables": [],
    }


def generate_demo_dataset(demo_dir: Path) -> dict[str, Any]:
    """Generate all 11 synthetic demo documents and ground_truth.json."""
    docs_dir = demo_dir / "documents"
    docs_dir.mkdir(parents=True, exist_ok=True)

    entries = [
        _create_digital_invoice_1(docs_dir / "invoice_01_northstar_cloud.pdf"),
        _create_digital_invoice_2(docs_dir / "invoice_02_bluecrest_logistics.pdf"),
        _create_scanned_invoice_pdf(docs_dir / "invoice_03_scanned_veridian.pdf"),
        _create_scanned_image_png(docs_dir / "scanned_receipt_note.png"),
        _create_resume_docx(docs_dir / "resume_elena_vance.docx"),
        _create_contract_pdf(docs_dir / "contract_horizon_msa.pdf"),
        _create_financial_report_pdf(docs_dir / "financial_report_q4_solaris.pdf"),
        _create_technical_report_pdf(docs_dir / "technical_report_turbine_v2.pdf"),
        _create_purchase_order_xlsx(docs_dir / "purchase_order_aurora_4419.xlsx"),
        _create_complex_tables_pdf(docs_dir / "complex_tables_benchmark.pdf"),
        _create_presentation_pptx(docs_dir / "quarterly_ops_deck.pptx"),
    ]

    gt = {"dataset_version": "1.0.0", "documents": entries}
    gt_path = demo_dir / "ground_truth.json"
    gt_path.write_text(json.dumps(gt, indent=2), encoding="utf-8")
    return gt
