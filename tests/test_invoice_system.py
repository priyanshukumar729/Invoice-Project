"""Automated tests for PDF extraction, validation rules, Corrigo dual upload, Excel logging, and FastAPI endpoints."""
from __future__ import annotations

import base64
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "Invoice-backend"))

from backend import database
from backend.corrigo_service import execute_corrigo_transfer
from backend.excel_service import find_excel_record_by_po, list_excel_records, update_excel_record
from backend.main import (
    DeleteInvoiceRequest,
    UploadExcelRequest,
    UploadPDFRequest,
    delete_invoice_history,
    download_excel,
    get_excel_records,
    get_pdf_page_image,
    health,
    list_uploaded_pdfs,
    lookup_by_po,
    upload_excel,
    upload_pdf,
    validate_invoice,
)
from backend.models import ConfirmationFlags, CorrigoContext, SOPStatus, ValidateAndPrepareRequest
from backend.pdf_extractor import (
    classify_corrigo_bucket,
    extract_invoice_from_pdf,
    find_pdf_in_alb_folder,
    render_pdf_page_png,
)
from backend.validator import validate_and_build_payload

DATA_DIR = ROOT / "Invoice-database"
ALB_PDF_DIR = DATA_DIR / "alb_pdfs"
ALB_EXCEL = DATA_DIR / "alb_tracker.xlsx"


class TestInvoiceAutomation(unittest.TestCase):
    def test_wo_exclusion_picks_clean_pdf_when_both_exist(self):
        pdf_path, warnings = find_pdf_in_alb_folder(ALB_PDF_DIR, "PO-100452")
        self.assertIsNotNone(pdf_path)
        self.assertEqual(pdf_path.name, "INV-PO-100452.pdf")
        self.assertTrue(any("Excluded" in w for w in warnings))

    def test_clean_invoice_extraction_and_validation_passes(self):
        pdf_path, _ = find_pdf_in_alb_folder(ALB_PDF_DIR, "PO-100451")
        self.assertIsNotNone(pdf_path)
        extracted = extract_invoice_from_pdf(pdf_path)
        excel_rec = find_excel_record_by_po(ALB_EXCEL, "PO-100451")

        self.assertEqual(extracted.invoice_number.value, "INV-90451")
        self.assertEqual(len(extracted.labor_entries), 2)
        self.assertEqual(len(extracted.material_entries), 2)
        self.assertAlmostEqual(extracted.invoice_total.value, 777.60, places=2)
        self.assertIsNotNone(extracted.invoice_total.bbox)

        report, payload = validate_and_build_payload(
            extracted=extracted,
            excel_record=excel_rec,
            corrigo=CorrigoContext(),
            confirmations=ConfirmationFlags(),
        )
        self.assertTrue(report.can_submit)
        self.assertEqual(report.suggested_sop_status, SOPStatus.SUBMITTED)
        self.assertEqual(payload.repair_category, "HVAC")

    def test_wo_only_and_missing_tax_require_confirmation(self):
        pdf_path, _ = find_pdf_in_alb_folder(ALB_PDF_DIR, "PO-100453")
        extracted = extract_invoice_from_pdf(pdf_path)
        excel_rec = find_excel_record_by_po(ALB_EXCEL, "PO-100453")

        report1, _ = validate_and_build_payload(
            extracted=extracted,
            excel_record=excel_rec,
            corrigo=CorrigoContext(),
            confirmations=ConfirmationFlags(),
        )
        codes = {it.code for it in report1.items}
        self.assertIn("PDF_FILENAME_CONTAINS_WO", codes)
        self.assertIn("MISSING_TAX", codes)
        self.assertFalse(report1.can_submit)
        self.assertEqual(report1.suggested_sop_status, SOPStatus.MANUAL_VERIFICATION_REQUIRED)

        report2, _ = validate_and_build_payload(
            extracted=extracted,
            excel_record=excel_rec,
            corrigo=CorrigoContext(),
            confirmations=ConfirmationFlags(
                confirm_wo_filename=True,
                confirm_tax_absent_or_zero=True,
            ),
        )
        self.assertTrue(report2.can_submit)
        self.assertEqual(report2.suggested_sop_status, SOPStatus.SUBMITTED)

    def test_line_item_mismatch_and_missing_repair_category_block(self):
        pdf_path, _ = find_pdf_in_alb_folder(ALB_PDF_DIR, "PO-100454")
        extracted = extract_invoice_from_pdf(pdf_path)
        excel_rec = find_excel_record_by_po(ALB_EXCEL, "PO-100454")

        report, _ = validate_and_build_payload(
            extracted=extracted,
            excel_record=excel_rec,
            corrigo=CorrigoContext(),
            confirmations=ConfirmationFlags(),
        )
        codes = {it.code for it in report.items}
        self.assertIn("MISSING_REPAIR_CATEGORY", codes)
        self.assertIn("PDF_TOTAL_MISMATCH_LINE_ITEMS", codes)
        self.assertTrue(report.has_blocks)
        self.assertFalse(report.can_submit)
        self.assertEqual(report.suggested_sop_status, SOPStatus.VALIDATION_FAILED)

    def test_missing_pdf_and_corrigo_total_mismatch_block(self):
        excel_rec_missing = find_excel_record_by_po(ALB_EXCEL, "PO-100455")
        report_missing, _ = validate_and_build_payload(
            extracted=None,
            excel_record=excel_rec_missing,
            corrigo=CorrigoContext(),
            confirmations=ConfirmationFlags(),
        )
        self.assertTrue(report_missing.has_blocks)
        self.assertEqual(report_missing.items[0].code, "REQUIRED_PDF_MISSING")

        pdf_path, _ = find_pdf_in_alb_folder(ALB_PDF_DIR, "PO-100451")
        extracted = extract_invoice_from_pdf(pdf_path)
        excel_rec = find_excel_record_by_po(ALB_EXCEL, "PO-100451")
        report_corrigo, _ = validate_and_build_payload(
            extracted=extracted,
            excel_record=excel_rec,
            corrigo=CorrigoContext(existing_corrigo_total=500.00),
            confirmations=ConfirmationFlags(),
        )
        self.assertTrue(report_corrigo.has_blocks)
        self.assertIn("INVOICE_TOTAL_DIFFERS_FROM_CORRIGO", {i.code for i in report_corrigo.items})

    def test_auto_corrections_and_work_description_preservation(self):
        pdf_path, _ = find_pdf_in_alb_folder(ALB_PDF_DIR, "PO-100451")
        extracted = extract_invoice_from_pdf(pdf_path)
        extracted.work_description.value = ""
        extracted.work_description.confidence = 0.0
        excel_rec = find_excel_record_by_po(ALB_EXCEL, "PO-100451")

        report, payload = validate_and_build_payload(
            extracted=extracted,
            excel_record=excel_rec,
            corrigo=CorrigoContext(
                action="Create",
                existing_work_description="Existing Corrigo Scope",
                technician_count=3,
                refrigerant="YES",
            ),
            confirmations=ConfirmationFlags(),
        )
        self.assertEqual(payload.technician_count, 1)
        self.assertEqual(payload.refrigerant, "NO")
        self.assertEqual(payload.work_description, "Existing Corrigo Scope")
        self.assertIn("technician_count", report.auto_corrections)
        self.assertIn("refrigerant", report.auto_corrections)
        self.assertIn("work_description", report.auto_corrections)

    def test_portal_statuses_and_upload_retry(self):
        pdf_path, _ = find_pdf_in_alb_folder(ALB_PDF_DIR, "PO-100451")
        extracted = extract_invoice_from_pdf(pdf_path)
        excel_rec = find_excel_record_by_po(ALB_EXCEL, "PO-100451")

        for portal_state, expected_status in [
            ("already_completed", SOPStatus.PENDING_ALREADY_DONE),
            ("duplicate_invoice", SOPStatus.PENDING_DUPLICATE_INVOICE),
            ("limit_exceeded", SOPStatus.PENDING_LIMIT_EXCEED),
        ]:
            ctx = CorrigoContext(portal_state=portal_state)
            report, payload = validate_and_build_payload(
                extracted=extracted,
                excel_record=excel_rec,
                corrigo=ctx,
                confirmations=ConfirmationFlags(),
            )
            self.assertEqual(report.suggested_sop_status, expected_status)
            sop, _, _, _ = execute_corrigo_transfer(payload=payload, corrigo=ctx, pdf_path=pdf_path)
            self.assertEqual(sop, expected_status)

        # Transient failure (2 fails then success on 3rd attempt)
        _, payload_ok = validate_and_build_payload(
            extracted=extracted,
            excel_record=excel_rec,
            corrigo=CorrigoContext(),
            confirmations=ConfirmationFlags(),
        )
        sop, _, uploads, _ = execute_corrigo_transfer(
            payload=payload_ok,
            corrigo=CorrigoContext(),
            pdf_path=pdf_path,
            simulate_invoicing_fail_attempts=2,
        )
        self.assertEqual(sop, SOPStatus.SUBMITTED)
        self.assertEqual(uploads[0].attempts, 3)
        self.assertEqual(uploads[0].status, "success")

        # Hard upload fail after 3 attempts
        sop_fail, _, uploads_fail, _ = execute_corrigo_transfer(
            payload=payload_ok,
            corrigo=CorrigoContext(),
            pdf_path=pdf_path,
            simulate_invoicing_fail_attempts=5,
        )
        self.assertEqual(sop_fail, SOPStatus.MANUAL_VERIFICATION_REQUIRED)
        self.assertEqual(uploads_fail[0].status, "failed")

    def test_excel_update_on_copy_and_pdf_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_xlsx = Path(tmp) / "tracker.xlsx"
            shutil.copy(ALB_EXCEL, tmp_xlsx)
            ok = update_excel_record(
                tmp_xlsx,
                po_number="PO-100451",
                invoice_link="https://corrigo.portal/inv/90451",
                submission_status=SOPStatus.SUBMITTED,
                agent_name="Priyanshu",
                validation_results="Passed",
                extracted_data_summary='{"total": 777.60}',
            )
            self.assertTrue(ok)
            updated = find_excel_record_by_po(tmp_xlsx, "PO-100451")
            self.assertEqual(updated.submission_status, "Submitted")
            self.assertEqual(updated.agent_name, "Priyanshu")
            self.assertEqual(updated.invoice_link, "https://corrigo.portal/inv/90451")

        pdf_path, _ = find_pdf_in_alb_folder(ALB_PDF_DIR, "PO-100451")
        png = render_pdf_page_png(pdf_path, page_num=1)
        self.assertTrue(png.startswith(b"\x89PNG"))


    def test_albertsons_corrigo_bucket_routing(self):
        self.assertEqual(classify_corrigo_bucket("Freight"), "Misc")
        self.assertEqual(classify_corrigo_bucket("Trip Charge-Interior"), "Misc")
        self.assertEqual(classify_corrigo_bucket("Maintenance Fee"), "Services")
        self.assertEqual(classify_corrigo_bucket("Labor Hours Interior Lighting"), "Labor")
        self.assertEqual(classify_corrigo_bucket("ICN4P16-TLED-N - Albertsons T&M"), "Materials")
        self.assertEqual(classify_corrigo_bucket("13T8 LED/48-3500 IF DIM - Albertsons"), "Materials")
        self.assertEqual(classify_corrigo_bucket("Extra Wire Connectors & Mounting Clips"), "Materials")

        pdf_path, _ = find_pdf_in_alb_folder(ALB_PDF_DIR, "PO-100456")
        self.assertIsNotNone(pdf_path)
        extracted = extract_invoice_from_pdf(pdf_path)
        excel_rec = find_excel_record_by_po(ALB_EXCEL, "PO-100456")

        self.assertEqual(len(extracted.labor_entries), 1)
        self.assertEqual(len(extracted.material_entries), 3)
        self.assertEqual(len(extracted.misc_entries), 2)
        self.assertEqual(len(extracted.services_entries), 1)

        report, payload = validate_and_build_payload(
            extracted=extracted,
            excel_record=excel_rec,
            corrigo=CorrigoContext(),
            confirmations=ConfirmationFlags(),
        )
        self.assertTrue(report.can_submit)
        self.assertAlmostEqual(payload.labor_total, 285.00, places=2)
        self.assertAlmostEqual(payload.materials_total, 327.00, places=2)
        self.assertAlmostEqual(payload.misc_total, 89.00, places=2)
        self.assertAlmostEqual(payload.services_total, 15.00, places=2)
        self.assertAlmostEqual(payload.tax, 48.50, places=2)
        self.assertAlmostEqual(payload.invoice_total, 764.50, places=2)


class TestFastAPIEndpoints(unittest.TestCase):
    def test_delete_invoice_history_by_po_keeps_documents_and_other_pos(self):
        import sqlite3
        from fastapi import HTTPException

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "invoice_history.sqlite3"
            with patch("backend.database.DB_PATH", db_path):
                database.initialize()
                database.save_document("one.pdf", "pdf", b"one")
                database.save_document("two.pdf", "pdf", b"two")
                database.save_document("three.pdf", "pdf", b"three")
                database.save_document("tracker.xlsx", "excel", b"tracker")
                database.save_invoice("pdf-1", "one.pdf", "PO-DELETE", "Agent", {})
                database.save_invoice("pdf-2", "two.pdf", "PO-DELETE", "Agent", {})
                database.save_invoice("pdf-3", "three.pdf", "PO-KEEP", "Agent", {})

                result = delete_invoice_history(DeleteInvoiceRequest(po_number=" po-delete "))
                self.assertEqual(result["deleted"], 2)
                self.assertEqual([row["po_number"] for row in database.list_invoices()], ["PO-KEEP"])

                conn = sqlite3.connect(db_path)
                try:
                    remaining_documents = conn.execute(
                        "SELECT filename, kind FROM documents ORDER BY filename"
                    ).fetchall()
                finally:
                    conn.close()
                self.assertEqual(remaining_documents, [("three.pdf", "pdf"), ("tracker.xlsx", "excel")])

                with self.assertRaises(HTTPException) as error:
                    delete_invoice_history(DeleteInvoiceRequest(po_number="PO-DELETE"))
                self.assertEqual(error.exception.status_code, 404)

    def test_excel_upload_merges_and_po_lookup_returns_all_uploaded_pdfs(self):
        import fitz
        import openpyxl
        from io import BytesIO

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            tracker_path = tmp_path / "alb_tracker.xlsx"
            uploaded_pdf_dir = tmp_path / "uploads"
            uploaded_excel_dir = tmp_path / "uploads" / "excel"
            alb_pdf_dir = tmp_path / "alb_pdfs"
            uploaded_pdf_dir.mkdir()
            uploaded_excel_dir.mkdir()
            alb_pdf_dir.mkdir()

            existing_wb = openpyxl.Workbook()
            existing_ws = existing_wb.active
            existing_ws.append(["PO Number", "Repair Category", "Invoice Link"])
            existing_ws.append(["PO-KEEP", "Old Category", "keep-link"])
            existing_ws.append(["PO-ARCHIVE", "Archive Category", "archive-link"])
            existing_wb.save(tracker_path)
            existing_wb.close()

            imported_wb = openpyxl.Workbook()
            imported_ws = imported_wb.active
            imported_ws.append(["PO Number", "Repair Category"])
            imported_ws.append(["PO-KEEP", "Updated Category"])
            imported_ws.append(["PO-100456", "Lighting - Interior"])
            imported_ws.append(["PO-NEW", "HVAC"])
            workbook_buffer = BytesIO()
            imported_wb.save(workbook_buffer)
            imported_wb.close()

            source_pdf = ALB_PDF_DIR / "INV-PO-100456.pdf"
            first_pdf_bytes = source_pdf.read_bytes()
            second_pdf = tmp_path / "second-copy.pdf"
            second_doc = fitz.open(stream=first_pdf_bytes, filetype="pdf")
            metadata = second_doc.metadata
            metadata["title"] = "Second PO-100456 PDF"
            second_doc.set_metadata(metadata)
            second_doc.save(second_pdf)
            second_doc.close()

            with (
                patch("backend.main.ALB_EXCEL_PATH", tracker_path),
                patch("backend.main.ALB_PDF_DIR", alb_pdf_dir),
                patch("backend.main.UPLOADED_PDF_DIR", uploaded_pdf_dir),
                patch("backend.main.UPLOADED_EXCEL_DIR", uploaded_excel_dir),
            ):
                excel_result = upload_excel(
                    UploadExcelRequest(
                        filename="alb-upload.xlsx",
                        content_base64=base64.b64encode(workbook_buffer.getvalue()).decode("ascii"),
                    )
                )
                self.assertEqual(excel_result["records_added"], 2)
                self.assertEqual(excel_result["records_updated"], 1)
                self.assertTrue((uploaded_excel_dir / "alb-upload.xlsx").exists())

                for filename, pdf_bytes in (
                    ("invoice-one.pdf", first_pdf_bytes),
                    ("invoice-two.pdf", second_pdf.read_bytes()),
                ):
                    upload_pdf(
                        UploadPDFRequest(
                            filename=filename,
                            content_base64=base64.b64encode(pdf_bytes).decode("ascii"),
                        )
                    )

                lookup = lookup_by_po("PO-100456")
                self.assertEqual(lookup.excel_record.repair_category, "Lighting - Interior")
                self.assertEqual(len(lookup.available_pdfs), 2)
                self.assertEqual(
                    {item.pdf_filename for item in lookup.available_pdfs},
                    {"invoice-one.pdf", "invoice-two.pdf"},
                )
                uploaded_pdfs = list_uploaded_pdfs()
                self.assertEqual(
                    {item["pdf_filename"] for item in uploaded_pdfs["files"]},
                    {"invoice-one.pdf", "invoice-two.pdf"},
                )

                upload_pdf(
                    UploadPDFRequest(
                        filename="invoice-current-batch.pdf",
                        content_base64=base64.b64encode(first_pdf_bytes).decode("ascii"),
                        replace_previous_uploads=True,
                    )
                )
                current_uploads = list_uploaded_pdfs()
                self.assertEqual(
                    {item["pdf_filename"] for item in current_uploads["files"]},
                    {"invoice-one.pdf", "invoice-two.pdf", "invoice-current-batch.pdf"},
                )
                self.assertEqual(len(lookup_by_po("PO-100456").available_pdfs), 3)
                self.assertTrue((uploaded_excel_dir / "alb-upload.xlsx").exists())

            records = {record.po_number: record for record in list_excel_records(tracker_path)}
            self.assertEqual(records["PO-KEEP"].repair_category, "Updated Category")
            self.assertEqual(records["PO-KEEP"].invoice_link, "keep-link")
            self.assertEqual(records["PO-ARCHIVE"].repair_category, "Archive Category")
            self.assertEqual(records["PO-NEW"].repair_category, "HVAC")

    def test_alb_csv_upload_preserves_repair_categories_and_leading_zero_po(self):
        import openpyxl

        csv_content = (
            "NAME,SITE NAME,JOB #,PO #,INVOICE #,AMOUNT ,INVOICE DATE,REPAIR CATEGORY,SOLIS NOTES,DIVISION ,\n"
            'Albertsons,Store 1,1101,01662439,155802,"$1,985.26",12.8.2026,REPLACED,,West,\n'
            "Albertsons,Store 2,1102,01662440,155803,$216.94,12.8.2026,PM,,East,\n"
            "Albertsons,Store 3,1103,01662441,155804,$571.71,12.8.2026,REPAIRED,,North,\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            tracker_path = tmp_path / "alb_tracker.xlsx"
            uploaded_excel_dir = tmp_path / "uploads" / "excel"
            uploaded_excel_dir.mkdir(parents=True)

            wb = openpyxl.Workbook()
            ws = wb.active
            ws.append(["PO Number", "Repair Category"])
            ws.append(["00999999", "Keep Existing"])
            wb.save(tracker_path)
            wb.close()

            with (
                patch("backend.main.ALB_EXCEL_PATH", tracker_path),
                patch("backend.main.UPLOADED_EXCEL_DIR", uploaded_excel_dir),
            ):
                result = upload_excel(
                    UploadExcelRequest(
                        filename="ALB-12.3.csv",
                        content_base64=base64.b64encode(csv_content.encode("utf-8")).decode("ascii"),
                    )
                )

            records = {record.po_number: record for record in list_excel_records(tracker_path)}
            self.assertEqual(result["records_added"], 3)
            self.assertEqual(records["01662439"].repair_category, "REPLACED")
            self.assertEqual(records["01662439"].work_order_number, "1101")
            self.assertEqual(records["01662439"].invoice_number, "155802")
            self.assertAlmostEqual(records["01662439"].invoice_amount, 1985.26, places=2)
            self.assertEqual(records["01662440"].repair_category, "PM")
            self.assertEqual(records["01662441"].repair_category, "REPAIRED")
            self.assertEqual(records["00999999"].repair_category, "Keep Existing")
            self.assertTrue((uploaded_excel_dir / "ALB-12.3.csv").exists())

    def test_end_to_end_fastapi_routes_and_frontend_assets(self):
        self.assertEqual(health()["status"], "ok")

        frontend_dir = ROOT / "Invoice-frontend"
        self.assertTrue((frontend_dir / "package.json").exists())
        self.assertTrue((frontend_dir / "index.html").exists())
        self.assertTrue((frontend_dir / "src" / "App.jsx").exists())
        self.assertTrue((frontend_dir / "src" / "styles.css").exists())
        self.assertTrue((frontend_dir / "dist" / "index.html").exists())

        lookup_res = lookup_by_po("PO-100456")
        self.assertEqual(lookup_res.excel_record.repair_category, "Lighting - Interior")
        self.assertIsNotNone(lookup_res.extracted)
        pdf_id = lookup_res.extracted.pdf_id

        img_resp = get_pdf_page_image(pdf_id, page_num=1)
        self.assertEqual(img_resp.media_type, "image/png")
        self.assertTrue(img_resp.body.startswith(b"\x89PNG"))

        val_res = validate_invoice(
            ValidateAndPrepareRequest(
                agent_name="Priyanshu",
                extracted=lookup_res.extracted,
                excel_record=lookup_res.excel_record,
                corrigo=CorrigoContext(action="Create", technician_count=2, refrigerant="YES"),
                confirmations=ConfirmationFlags(),
            )
        )
        self.assertTrue(val_res["validation"]["can_submit"])
        self.assertEqual(val_res["corrigo_payload"]["technician_count"], 1)
        self.assertEqual(val_res["corrigo_payload"]["refrigerant"], "NO")

        pdf_bytes = (ALB_PDF_DIR / "INV-PO-100452.pdf").read_bytes()
        up_res = upload_pdf(
            UploadPDFRequest(
                filename="INV-PO-100452.pdf",
                content_base64=base64.b64encode(pdf_bytes).decode("ascii"),
            )
        )
        self.assertEqual(up_res.extracted.invoice_number.value, "INV-90452")

        records_res = get_excel_records()
        self.assertGreaterEqual(len(records_res["records"]), 6)

        dl_res = download_excel()
        self.assertTrue(Path(dl_res.path).exists())

    def test_solis_layout_wrapped_lines_and_nte_validation(self):
        import fitz

        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = Path(tmp) / "ALB.0148_invoice_155839_01482990.pdf"
            doc = fitz.open()
            page = doc.new_page(width=640, height=820)
            page.insert_text((422, 75), "DATE\n12/09/2026", fontsize=10, fontname="helv")
            page.insert_text((394, 102), "INVOICE NUMBER\n155839", fontsize=10, fontname="helv")
            page.insert_text((418, 128), "TERMS\nNET 60", fontsize=10, fontname="helv")
            page.insert_text((144, 170), "BILL TO", fontsize=10, fontname="helv")
            page.insert_text((106, 205), "Albertsons Companies, Inc.", fontsize=10, fontname="helv")
            page.insert_text((443, 170), "SERVICE LOCATION", fontsize=10, fontname="helv")
            page.insert_text((441, 196), "Albertsons #0148\n15200 Rosecrans Ave", fontsize=10, fontname="helv")
            page.insert_text((35, 283), "JOB#", fontsize=10, fontname="helv")
            page.insert_text((120, 283), "JOB DATE", fontsize=10, fontname="helv")
            page.insert_text((210, 283), "PO", fontsize=10, fontname="helv")
            page.insert_text((373, 283), "DESCRIPTION", fontsize=10, fontname="helv")
            page.insert_text((35, 305), "1102298988", fontsize=10, fontname="helv")
            page.insert_text((120, 305), "11/30/2026", fontsize=10, fontname="helv")
            page.insert_text((210, 305), "01482990", fontsize=10, fontname="helv")
            page.insert_text((373, 305), "Job Description: To check-in/check-out using the IVR, call 8664180757 and enter code 940627625.", fontsize=10, fontname="helv")
            page.insert_text(
                (373, 344),
                "MAIN SALES FLOOR > Lighting\nLED Lights Out\nWe need around thirty ceiling lights changed and three lights in the Deli hot case replaced. Also, two Office lights replaced. (Different size bulb)",
                fontsize=10,
                fontname="helv",
            )
            page.insert_text((373, 390), "Completion Notes: Replaced LED driver in butcher block.", fontsize=10, fontname="helv")
            page.insert_text((35, 458), "Description", fontsize=10, fontname="helv")
            page.insert_text((325, 458), "Qty", fontsize=10, fontname="helv")
            page.insert_text((391, 458), "Rate", fontsize=10, fontname="helv")
            page.insert_text((480, 458), "Total", fontsize=10, fontname="helv")

            page.insert_text((35, 485), "Labor Hours Interior Lighting", fontsize=10, fontname="helv")
            page.insert_text((325, 485), "1.26", fontsize=10, fontname="helv")
            page.insert_text((391, 485), "$75.00", fontsize=10, fontname="helv")
            page.insert_text((480, 485), "$94.50", fontsize=10, fontname="helv")

            page.insert_text((35, 515), "Trip Charge-Interior", fontsize=10, fontname="helv")
            page.insert_text((325, 515), "1.00", fontsize=10, fontname="helv")
            page.insert_text((391, 515), "$135.00", fontsize=10, fontname="helv")
            page.insert_text((480, 515), "$135.00", fontsize=10, fontname="helv")

            page.insert_text((35, 545), "XI100C410V024FNS1M 100W 4.1A 24V FIX INT -S LED\nDriver-T&M Albertsons", fontsize=10, fontname="helv")
            page.insert_text((325, 545), "1.00", fontsize=10, fontname="helv")
            page.insert_text((391, 545), "$123.40", fontsize=10, fontname="helv")
            page.insert_text((480, 545), "$123.40", fontsize=10, fontname="helv")

            page.insert_text((35, 585), "Labor Hours Interior Lighting", fontsize=10, fontname="helv")
            page.insert_text((325, 585), "1.15", fontsize=10, fontname="helv")
            page.insert_text((391, 585), "$75.00", fontsize=10, fontname="helv")
            page.insert_text((480, 585), "$86.25", fontsize=10, fontname="helv")
            page.insert_text((295, 720), "Subtotal:\n$439.15\nTaxes:\n$35.35\nInvoice Total:\n$474.50", fontsize=10, fontname="helv")
            doc.save(pdf_path)
            doc.close()

            ext = extract_invoice_from_pdf(pdf_path)
            self.assertEqual(ext.customer_name.value, "Albertsons Companies, Inc.")
            self.assertIn("Albertsons #0148", ext.service_location.value)
            self.assertEqual(ext.terms.value, "NET 60")
            self.assertEqual(ext.po_number.value, "01482990")
            self.assertEqual(ext.work_order_number.value, "1102298988")
            self.assertEqual(ext.invoice_number.value, "155839")
            self.assertEqual(ext.work_description.value, "Replaced LED driver in butcher block.")
            self.assertEqual(ext.completion_notes.value, "Replaced LED driver in butcher block.")
            self.assertEqual(len(ext.labor_entries), 2)
            self.assertEqual(len(ext.material_entries), 1)
            self.assertEqual(len(ext.misc_entries), 1)
            self.assertAlmostEqual(ext.tax.value, 35.35, places=2)
            self.assertAlmostEqual(ext.invoice_total.value, 474.50, places=2)
            self.assertEqual(SOPStatus.PENDING_DUPLICATE_INVOICE.value, "Pending - Invoice Number must be unique.")

            report_nte, _ = validate_and_build_payload(
                extracted=ext,
                excel_record=None,
                corrigo=CorrigoContext(nte_amount=400.00),
                confirmations=ConfirmationFlags(),
                repair_category_override="Replaced",
            )
            self.assertIn("INVOICE_EXCEEDS_NTE", {it.code for it in report_nte.items})
            self.assertFalse(report_nte.can_submit)


if __name__ == "__main__":
    unittest.main()
