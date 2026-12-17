"""Generates realistic sample ALB Excel tracker and invoice PDFs for testing and demo."""
from __future__ import annotations

from pathlib import Path
import fitz
import openpyxl
from openpyxl.styles import Font, PatternFill

BASE_DIR = Path(__file__).resolve().parent
ALB_PDF_DIR = BASE_DIR / "alb_pdfs"
ALB_EXCEL_PATH = BASE_DIR / "alb_tracker.xlsx"


def _create_invoice_pdf(
    file_path: Path,
    *,
    vendor_name: str,
    po_number: str,
    wo_number: str,
    invoice_number: str,
    service_date: str,
    invoice_date: str,
    work_description: str,
    labor_lines: list[tuple[str, float, float, float]],
    material_lines: list[tuple[str, float, float, float]],
    trip_charge: float,
    freight: float,
    maintenance_fee: float,
    tax: float | None,
    invoice_total: float,
) -> None:
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)

    # Header
    page.insert_text((45, 50), vendor_name, fontsize=16, fontname="helv")
    page.insert_text((45, 70), "COMMERCIAL FACILITY SERVICES INVOICE", fontsize=10, fontname="helv")

    # Right metadata block
    meta_y = 50
    meta_lines = [
        f"Invoice Number: {invoice_number}",
        f"Invoice Date: {invoice_date}",
        f"Service Date: {service_date}",
        f"PO Number: {po_number}",
        f"Work Order: {wo_number}",
    ]
    for line in meta_lines:
        page.insert_text((340, meta_y), line, fontsize=10, fontname="helv")
        meta_y += 16

    # Work description
    page.draw_line((45, 145), (565, 145))
    page.insert_text((45, 165), "Work Description:", fontsize=11, fontname="helv")
    page.insert_text((45, 183), work_description, fontsize=10, fontname="helv")

    y = 220
    # Labor section
    page.insert_text((45, y), "LABOR", fontsize=11, fontname="helv")
    y += 18
    page.insert_text((45, y), "Description", fontsize=9, fontname="helv")
    page.insert_text((310, y), "Hours", fontsize=9, fontname="helv")
    page.insert_text((390, y), "Rate", fontsize=9, fontname="helv")
    page.insert_text((480, y), "Amount", fontsize=9, fontname="helv")
    y += 6
    page.draw_line((45, y), (565, y))
    y += 15
    for desc, hrs, rate, amt in labor_lines:
        page.insert_text((45, y), desc, fontsize=9.5, fontname="helv")
        page.insert_text((310, y), f"{hrs:.2f}", fontsize=9.5, fontname="helv")
        page.insert_text((390, y), f"${rate:.2f}", fontsize=9.5, fontname="helv")
        page.insert_text((480, y), f"${amt:.2f}", fontsize=9.5, fontname="helv")
        y += 16

    y += 12
    # Materials section
    page.insert_text((45, y), "MATERIALS", fontsize=11, fontname="helv")
    y += 18
    page.insert_text((45, y), "Item Description", fontsize=9, fontname="helv")
    page.insert_text((310, y), "Qty", fontsize=9, fontname="helv")
    page.insert_text((390, y), "Unit Rate", fontsize=9, fontname="helv")
    page.insert_text((480, y), "Amount", fontsize=9, fontname="helv")
    y += 6
    page.draw_line((45, y), (565, y))
    y += 15
    for desc, qty, rate, amt in material_lines:
        page.insert_text((45, y), desc, fontsize=9.5, fontname="helv")
        page.insert_text((310, y), f"{qty:.2f}", fontsize=9.5, fontname="helv")
        page.insert_text((390, y), f"${rate:.2f}", fontsize=9.5, fontname="helv")
        page.insert_text((480, y), f"${amt:.2f}", fontsize=9.5, fontname="helv")
        y += 16

    y += 20
    page.draw_line((320, y), (565, y))
    y += 18
    charges = [
        ("Trip Charge:", f"${trip_charge:.2f}"),
        ("Freight:", f"${freight:.2f}"),
        ("Maintenance Fee:", f"${maintenance_fee:.2f}"),
    ]
    if tax is not None:
        charges.append(("Tax:", f"${tax:.2f}"))
    charges.append(("Invoice Total:", f"${invoice_total:.2f}"))

    for label, val in charges:
        size = 11 if label == "Invoice Total:" else 10
        page.insert_text((330, y), label, fontsize=size, fontname="helv")
        page.insert_text((480, y), val, fontsize=size, fontname="helv")
        y += 18

    file_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(file_path)
    doc.close()


def _create_unified_albertsons_pdf(
    file_path: Path,
    *,
    po_number: str,
    wo_number: str,
    invoice_number: str,
    service_date: str,
    invoice_date: str,
    work_description: str,
    line_items: list[tuple[str, float, float, float]],
    tax: float,
    invoice_total: float,
) -> None:
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)

    page.insert_text((45, 50), "National Lighting & Facility Solutions", fontsize=15, fontname="helv")
    page.insert_text((45, 70), "ALBERTSONS T&M LIGHTING INVOICE", fontsize=10, fontname="helv")

    meta_y = 50
    for line in [
        f"Invoice Number: {invoice_number}",
        f"Invoice Date: {invoice_date}",
        f"Service Date: {service_date}",
        f"PO Number: {po_number}",
        f"Work Order: {wo_number}",
    ]:
        page.insert_text((340, meta_y), line, fontsize=10, fontname="helv")
        meta_y += 16

    page.draw_line((45, 145), (565, 145))
    page.insert_text((45, 165), "Work Description:", fontsize=11, fontname="helv")
    page.insert_text((45, 183), work_description, fontsize=10, fontname="helv")

    y = 220
    page.insert_text((45, y), "LINE ITEMS", fontsize=11, fontname="helv")
    y += 18
    page.insert_text((45, y), "Description", fontsize=9, fontname="helv")
    page.insert_text((325, y), "Qty", fontsize=9, fontname="helv")
    page.insert_text((395, y), "Rate", fontsize=9, fontname="helv")
    page.insert_text((480, y), "Amount", fontsize=9, fontname="helv")
    y += 6
    page.draw_line((45, y), (565, y))
    y += 16
    for desc, qty, rate, amt in line_items:
        page.insert_text((45, y), desc, fontsize=9.2, fontname="helv")
        page.insert_text((325, y), f"{qty:.2f}", fontsize=9.2, fontname="helv")
        page.insert_text((395, y), f"${rate:.2f}", fontsize=9.2, fontname="helv")
        page.insert_text((480, y), f"${amt:.2f}", fontsize=9.2, fontname="helv")
        y += 18

    y += 16
    page.draw_line((320, y), (565, y))
    y += 20
    page.insert_text((330, y), "Tax:", fontsize=10, fontname="helv")
    page.insert_text((480, y), f"${tax:.2f}", fontsize=10, fontname="helv")
    y += 20
    page.insert_text((330, y), "Invoice Total:", fontsize=11, fontname="helv")
    page.insert_text((480, y), f"${invoice_total:.2f}", fontsize=11, fontname="helv")

    file_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(file_path)
    doc.close()


def seed_all(force: bool = False) -> dict[str, str]:
    ALB_PDF_DIR.mkdir(parents=True, exist_ok=True)

    if ALB_EXCEL_PATH.exists() and not force:
        return {"status": "already_exists", "excel": str(ALB_EXCEL_PATH), "pdf_dir": str(ALB_PDF_DIR)}

    # 1. Clean PDF matching PO-100451
    _create_invoice_pdf(
        ALB_PDF_DIR / "INV-PO-100451.pdf",
        vendor_name="Apex HVAC & Mechanical LLC",
        po_number="PO-100451",
        wo_number="WO-88210",
        invoice_number="INV-90451",
        service_date="2026-12-02",
        invoice_date="2026-12-05",
        work_description="Replaced rooftop unit condenser fan motor and tested cooling cycle.",
        labor_lines=[
            ("HVAC Technician Regular Labor", 3.0, 95.0, 285.0),
            ("System Diagnostics & Testing", 1.0, 85.0, 85.0),
        ],
        material_lines=[
            ("Condenser Fan Motor 1/2 HP", 1.0, 210.0, 210.0),
            ("Dual Run Capacitor 45/5 MFD", 2.0, 22.5, 45.0),
        ],
        trip_charge=65.0,
        freight=18.0,
        maintenance_fee=12.0,
        tax=57.60,
        invoice_total=777.60,
    )

    # 2. Both WO-* and INV-* exist for PO-100452 (auto-lookup must skip WO-* and pick INV-*)
    _create_invoice_pdf(
        ALB_PDF_DIR / "WO-88211-PO-100452.pdf",
        vendor_name="Metro Electrical Services",
        po_number="PO-100452",
        wo_number="WO-88211",
        invoice_number="INV-90452-DRAFT",
        service_date="2026-12-03",
        invoice_date="2026-12-06",
        work_description="Work order draft attachment - do not bill.",
        labor_lines=[("Draft Labor", 1.0, 100.0, 100.0)],
        material_lines=[],
        trip_charge=0.0,
        freight=0.0,
        maintenance_fee=0.0,
        tax=0.0,
        invoice_total=100.0,
    )
    _create_invoice_pdf(
        ALB_PDF_DIR / "INV-PO-100452.pdf",
        vendor_name="Metro Electrical Services",
        po_number="PO-100452",
        wo_number="WO-88211",
        invoice_number="INV-90452",
        service_date="2026-12-03",
        invoice_date="2026-12-06",
        work_description="Replaced faulty 20A circuit breaker and inspected main distribution panel.",
        labor_lines=[("Licensed Electrician Labor", 2.5, 110.0, 275.0)],
        material_lines=[("20A Commercial Circuit Breaker", 2.0, 42.5, 85.0)],
        trip_charge=55.0,
        freight=10.0,
        maintenance_fee=0.0,
        tax=34.0,
        invoice_total=459.0,
    )

    # 3. Only WO filename exists + Missing Tax line (tests WO warning & Missing Tax confirmation)
    _create_invoice_pdf(
        ALB_PDF_DIR / "WO-88212-PO-100453.pdf",
        vendor_name="Rapid Plumbing Pros",
        po_number="PO-100453",
        wo_number="WO-88212",
        invoice_number="INV-90453",
        service_date="2026-12-04",
        invoice_date="2026-12-07",
        work_description="Cleared main restroom drain line and replaced P-trap assembly.",
        labor_lines=[("Master Plumber Labor", 2.0, 120.0, 240.0)],
        material_lines=[("1.5in Brass P-Trap Assembly", 1.0, 48.0, 48.0)],
        trip_charge=50.0,
        freight=0.0,
        maintenance_fee=15.0,
        tax=None,
        invoice_total=353.0,
    )

    # 4. Line item mismatch + missing repair category in Excel (tests Hard Block rules)
    _create_invoice_pdf(
        ALB_PDF_DIR / "INV-PO-100454.pdf",
        vendor_name="Summit Doors & Glass",
        po_number="PO-100454",
        wo_number="WO-88213",
        invoice_number="INV-90454",
        service_date="2026-12-05",
        invoice_date="2026-12-08",
        work_description="Adjusted automatic entrance door closer and replaced weather stripping.",
        labor_lines=[("Door Tech Labor", 2.0, 90.0, 180.0)],
        material_lines=[("Heavy Duty Door Closer", 1.0, 145.0, 145.0)],
        trip_charge=45.0,
        freight=15.0,
        maintenance_fee=0.0,
        tax=30.80,
        invoice_total=440.80,  # Intentional $25 mismatch vs line-item sum 415.80
    )

    # 5. Unified Albertsons Lighting T&M PDF matching Corrigo 4-bucket rules (PO-100456)
    _create_unified_albertsons_pdf(
        ALB_PDF_DIR / "INV-PO-100456.pdf",
        po_number="PO-100456",
        wo_number="WO-88215",
        invoice_number="INV-90456",
        service_date="2026-12-09",
        invoice_date="2026-12-10",
        work_description="Interior lighting retrofit: replaced ballasts and TLED tubes in main aisle.",
        line_items=[
            ("Labor Hours Interior Lighting", 3.0, 95.0, 285.0),
            ("ICN4P16-TLED-N - Albertsons T&M", 4.0, 32.0, 128.0),
            ("13T8 LED/48-3500 IF DIM - Albertsons", 12.0, 14.5, 174.0),
            ("Extra Wire Connectors & Mounting Clips", 2.0, 12.5, 25.0),
            ("Trip Charge-Interior", 1.0, 65.0, 65.0),
            ("Freight", 1.0, 24.0, 24.0),
            ("Maintenance Fee", 1.0, 15.0, 15.0),
        ],
        tax=48.50,
        invoice_total=764.50,
    )

    # Build ALB Excel workbook
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "ALB_Invoices"

    headers = [
        "PO Number",
        "Work Order Number",
        "Invoice Number",
        "Repair Category",
        "Invoice Amount",
        "PDF Filename",
        "Invoice Link",
        "Submission Status",
        "Agent Name",
        "Timestamp",
        "Validation Results",
        "Extracted Data Summary",
    ]
    ws.append(headers)

    header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font

    rows = [
        ["PO-100451", "WO-88210", "INV-90451", "HVAC", 777.60, "INV-PO-100451.pdf", "", "", "", "", "", ""],
        ["PO-100452", "WO-88211", "INV-90452", "Electrical", 459.00, "INV-PO-100452.pdf", "", "", "", "", "", ""],
        ["PO-100453", "WO-88212", "INV-90453", "Plumbing", 353.00, "WO-88212-PO-100453.pdf", "", "", "", "", "", ""],
        ["PO-100454", "WO-88213", "INV-90454", "", 415.80, "INV-PO-100454.pdf", "", "", "", "", "", ""],
        ["PO-100455", "WO-88214", "INV-90455", "General Maintenance", 295.00, "INV-PO-100455.pdf", "", "", "", "", "", ""],
        ["PO-100456", "WO-88215", "INV-90456", "Lighting - Interior", 764.50, "INV-PO-100456.pdf", "", "", "", "", "", ""],
    ]
    for r in rows:
        ws.append(r)

    widths = [15, 18, 16, 20, 15, 26, 36, 32, 16, 22, 42, 48]
    for idx, width in enumerate(widths, start=1):
        col_letter = openpyxl.utils.get_column_letter(idx)
        ws.column_dimensions[col_letter].width = width

    wb.save(ALB_EXCEL_PATH)
    return {"status": "seeded", "excel": str(ALB_EXCEL_PATH), "pdf_dir": str(ALB_PDF_DIR)}


if __name__ == "__main__":
    print(seed_all(force=True))
