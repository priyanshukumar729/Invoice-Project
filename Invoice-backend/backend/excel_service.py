"""ALB Excel workbook reader, PO reconciler, and SOP status / audit logger."""
from __future__ import annotations

import csv
import re
from datetime import datetime
from pathlib import Path
from typing import Optional

import openpyxl
from openpyxl.styles import PatternFill

from .models import ALBExcelRecord, SOPStatus


HEADER_MAP = {
    "po number": "po_number",
    "po #": "po_number",
    "po no": "po_number",
    "po no.": "po_number",
    "po": "po_number",
    "purchase order": "po_number",
    "purchase order number": "po_number",
    "purchase order #": "po_number",
    "job #": "work_order_number",
    "job number": "work_order_number",
    "work order number": "work_order_number",
    "invoice number": "invoice_number",
    "invoice #": "invoice_number",
    "invoice no": "invoice_number",
    "invoice no.": "invoice_number",
    "repair category": "repair_category",
    "invoice amount": "invoice_amount",
    "amount": "invoice_amount",
    "pdf filename": "pdf_filename",
    "invoice link": "invoice_link",
    "submission status": "submission_status",
    "agent name": "agent_name",
    "timestamp": "timestamp",
    "validation results": "validation_results",
    "extracted data summary": "extracted_data_summary",
}
FIELD_LABELS = {
    "po_number": "PO Number",
    "work_order_number": "Work Order Number",
    "invoice_number": "Invoice Number",
    "repair_category": "Repair Category",
    "invoice_amount": "Invoice Amount",
    "pdf_filename": "PDF Filename",
    "invoice_link": "Invoice Link",
    "submission_status": "Submission Status",
    "agent_name": "Agent Name",
    "timestamp": "Timestamp",
    "validation_results": "Validation Results",
    "extracted_data_summary": "Extracted Data Summary",
}

STATUS_FILLS = {
    SOPStatus.SUBMITTED.value: PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid"),
    SOPStatus.PENDING_ALREADY_DONE.value: PatternFill(start_color="E0F2FE", end_color="E0F2FE", fill_type="solid"),
    SOPStatus.PENDING_DUPLICATE_INVOICE.value: PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid"),
    SOPStatus.PENDING_LIMIT_EXCEED.value: PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid"),
    SOPStatus.MANUAL_VERIFICATION_REQUIRED.value: PatternFill(start_color="FEF9C3", end_color="FEF9C3", fill_type="solid"),
    SOPStatus.VALIDATION_FAILED.value: PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid"),
    SOPStatus.PDF_EXTRACTION_FAILED.value: PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid"),
}


def _normalize_header(value: object) -> str:
    """Normalize header spacing so names map consistently regardless of column position."""
    header = str(value).replace("\u00a0", " ").strip().casefold()
    header = re.sub(r"[_\s]+", " ", header)
    header = re.sub(r"\s*#\s*", " #", header)
    return header.strip()


def _to_float(val) -> Optional[float]:
    if val is None or val == "":
        return None
    try:
        return round(float(str(val).replace("$", "").replace(",", "").strip()), 2)
    except ValueError:
        return None


def _get_col_indices(ws) -> dict[str, int]:
    col_indices: dict[str, int] = {}
    for col_idx in range(1, ws.max_column + 1):
        raw = ws.cell(row=1, column=col_idx).value
        if raw is None:
            continue
        key = HEADER_MAP.get(_normalize_header(raw))
        if key:
            col_indices[key] = col_idx
    return col_indices


def _read_csv_records(uploaded_path: Path, encoding: str) -> tuple[list[str], list[dict]]:
    with uploaded_path.open("r", encoding=encoding, newline="") as source_file:
        reader = csv.DictReader(source_file)
        recognized_cols = {}
        for header in reader.fieldnames or []:
            if header:
                field = HEADER_MAP.get(_normalize_header(header))
                if field:
                    recognized_cols[field] = header

        if "po_number" not in recognized_cols:
            raise ValueError("The uploaded CSV must contain a PO Number or PO # column.")
        if "repair_category" not in recognized_cols:
            raise ValueError("The uploaded CSV must contain a Repair Category column.")

        # The uploaded ALB file contributes only the PO-to-Repair-Category mapping.
        source_cols = {
            field: recognized_cols[field]
            for field in ("po_number", "repair_category")
        }

        imported_rows = [
            {
                field: (row.get(header) or "").strip()
                for field, header in source_cols.items()
            }
            for row in reader
            if (row.get(source_cols["po_number"]) or "").strip()
        ]
    return list(source_cols), imported_rows


def list_excel_records(excel_path: Path) -> list[ALBExcelRecord]:
    if not excel_path.exists():
        return []

    wb = openpyxl.load_workbook(excel_path, data_only=True)
    ws = wb.active
    cols = _get_col_indices(ws)
    if "po_number" not in cols:
        wb.close()
        raise ValueError("The tracker must contain a PO Number, PO #, or Purchase Order header in the first row.")
    records: list[ALBExcelRecord] = []

    for row_idx in range(2, ws.max_row + 1):
        po_val = ws.cell(row=row_idx, column=cols["po_number"]).value
        if po_val is None or str(po_val).strip() == "":
            continue

        def get_str(field_key: str) -> str:
            c = cols.get(field_key)
            if not c:
                return ""
            v = ws.cell(row=row_idx, column=c).value
            return "" if v is None else str(v).strip()

        amt_col = cols.get("invoice_amount")
        amt_val = _to_float(ws.cell(row=row_idx, column=amt_col).value) if amt_col else None

        records.append(
            ALBExcelRecord(
                row_index=row_idx,
                po_number=str(po_val).strip(),
                work_order_number=get_str("work_order_number"),
                invoice_number=get_str("invoice_number"),
                repair_category=get_str("repair_category"),
                invoice_amount=amt_val,
                pdf_filename=get_str("pdf_filename"),
                invoice_link=get_str("invoice_link"),
                submission_status=get_str("submission_status"),
                agent_name=get_str("agent_name"),
                timestamp=get_str("timestamp"),
                validation_results=get_str("validation_results"),
                extracted_data_summary=get_str("extracted_data_summary"),
            )
        )

    wb.close()
    return records


def merge_excel_records(excel_path: Path, uploaded_path: Path) -> tuple[int, int]:
    """Merge imported PO rows into the persistent tracker without clearing existing data."""
    if uploaded_path.suffix.lower() == ".csv":
        try:
            source_fields, imported_rows = _read_csv_records(uploaded_path, "utf-8-sig")
        except UnicodeDecodeError:
            source_fields, imported_rows = _read_csv_records(uploaded_path, "cp1252")
    elif uploaded_path.suffix.lower() == ".xlsx":
        source_wb = openpyxl.load_workbook(uploaded_path, data_only=True)
        try:
            source_cols_by_sheet = [(ws, _get_col_indices(ws)) for ws in source_wb.worksheets]
            usable_sheets = [
                (ws, cols) for ws, cols in source_cols_by_sheet
                if "po_number" in cols and "repair_category" in cols
            ]
            if not any("po_number" in cols for _, cols in source_cols_by_sheet):
                raise ValueError("The uploaded Excel must contain a 'PO Number' column.")
            if not usable_sheets:
                raise ValueError("The uploaded Excel must contain a 'Repair Category' column.")

            imported_rows = []
            # Resolve each field from its exact normalized header on every sheet,
            # so moving REPAIR CATEGORY to any column does not change the mapping.
            for source_ws, recognized_cols in usable_sheets:
                source_cols = {
                    field: recognized_cols[field]
                    for field in ("po_number", "repair_category")
                }
                for row_idx in range(2, source_ws.max_row + 1):
                    values = {
                        key: source_ws.cell(row=row_idx, column=col_idx).value
                        for key, col_idx in source_cols.items()
                    }
                    po_value = values.get("po_number")
                    if po_value is not None and str(po_value).strip():
                        imported_rows.append(values)
        finally:
            source_wb.close()
        source_fields = ["po_number", "repair_category"]
    else:
        raise ValueError("The uploaded file must be a .csv or .xlsx workbook.")

    if not imported_rows:
        raise ValueError("The uploaded file contains no PO records.")

    if not excel_path.exists():
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append([FIELD_LABELS[field] for field in source_fields])
        for values in imported_rows:
            ws.append([values.get(field) for field in source_fields])
        wb.save(excel_path)
        wb.close()
        return len(imported_rows), 0

    wb = openpyxl.load_workbook(excel_path)
    try:
        ws = wb.active
        dest_cols = _get_col_indices(ws)
        if "po_number" not in dest_cols:
            raise ValueError("The existing tracker must contain a 'PO Number' column.")

        for key in source_fields:
            if key not in dest_cols:
                new_col = ws.max_column + 1
                ws.cell(row=1, column=new_col, value=FIELD_LABELS[key])
                dest_cols[key] = new_col

        row_by_po = {}
        for row_idx in range(2, ws.max_row + 1):
            po_value = ws.cell(row=row_idx, column=dest_cols["po_number"]).value
            if po_value is not None and str(po_value).strip():
                row_by_po[str(po_value).strip().casefold()] = row_idx

        added = 0
        updated = 0
        for values in imported_rows:
            po_number = str(values["po_number"]).strip()
            key = po_number.casefold()
            target_row = row_by_po.get(key)
            if target_row is None:
                target_row = ws.max_row + 1
                row_by_po[key] = target_row
                added += 1
            else:
                updated += 1

            for field, value in values.items():
                if value is not None and str(value).strip():
                    ws.cell(row=target_row, column=dest_cols[field], value=value)

        wb.save(excel_path)
        return added, updated
    finally:
        wb.close()


def find_excel_record_by_po(excel_path: Path, po_number: str) -> Optional[ALBExcelRecord]:
    target = po_number.strip().lower()
    if not target:
        return None
    for rec in list_excel_records(excel_path):
        if rec.po_number.strip().lower() == target:
            return rec
    return None


def delete_excel_records_by_po(excel_path: Path, po_number: str) -> int:
    """Delete matching PO rows from every worksheet in the tracker workbook."""
    target = po_number.strip().casefold()
    if not target or not excel_path.exists():
        return 0
    wb = openpyxl.load_workbook(excel_path)
    deleted = 0
    try:
        for ws in wb.worksheets:
            cols = _get_col_indices(ws)
            po_col = cols.get("po_number")
            if not po_col:
                continue
            for row_idx in range(ws.max_row, 1, -1):
                value = ws.cell(row=row_idx, column=po_col).value
                if value is not None and str(value).strip().casefold() == target:
                    ws.delete_rows(row_idx, 1)
                    deleted += 1
        if deleted:
            wb.save(excel_path)
        return deleted
    finally:
        wb.close()


def update_excel_record(
    excel_path: Path,
    *,
    po_number: str,
    invoice_link: str,
    submission_status: SOPStatus,
    agent_name: str,
    validation_results: str,
    extracted_data_summary: str,
    work_order_number: str = "",
    invoice_number: str = "",
    repair_category: str = "",
    invoice_amount: Optional[float] = None,
    pdf_filename: str = "",
    timestamp: Optional[str] = None,
) -> bool:
    """Update the matching PO row in the ALB Excel workbook (or append if PO is new)."""
    if not excel_path.exists():
        return False

    wb = openpyxl.load_workbook(excel_path)
    ws = wb.active
    cols = _get_col_indices(ws)

    # Ensure required audit columns exist even if a custom Excel file omitted them
    required_headers = [
        ("po_number", "PO Number"),
        ("work_order_number", "Work Order Number"),
        ("invoice_number", "Invoice Number"),
        ("repair_category", "Repair Category"),
        ("invoice_amount", "Invoice Amount"),
        ("pdf_filename", "PDF Filename"),
        ("invoice_link", "Invoice Link"),
        ("submission_status", "Submission Status"),
        ("agent_name", "Agent Name"),
        ("timestamp", "Timestamp"),
        ("validation_results", "Validation Results"),
        ("extracted_data_summary", "Extracted Data Summary"),
    ]
    for key, label in required_headers:
        if key not in cols:
            new_col = ws.max_column + 1
            ws.cell(row=1, column=new_col, value=label)
            cols[key] = new_col

    target_row: Optional[int] = None
    po_clean = po_number.strip().lower()
    for r in range(2, ws.max_row + 1):
        val = ws.cell(row=r, column=cols["po_number"]).value
        if val is not None and str(val).strip().lower() == po_clean:
            target_row = r
            break

    if target_row is None:
        target_row = ws.max_row + 1
        ws.cell(row=target_row, column=cols["po_number"], value=po_number)
        if work_order_number:
            ws.cell(row=target_row, column=cols["work_order_number"], value=work_order_number)
        if invoice_number:
            ws.cell(row=target_row, column=cols["invoice_number"], value=invoice_number)
        if repair_category:
            ws.cell(row=target_row, column=cols["repair_category"], value=repair_category)
        if invoice_amount is not None:
            ws.cell(row=target_row, column=cols["invoice_amount"], value=invoice_amount)
        if pdf_filename:
            ws.cell(row=target_row, column=cols["pdf_filename"], value=pdf_filename)

    ts = timestamp or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ws.cell(row=target_row, column=cols["invoice_link"], value=invoice_link)
    status_cell = ws.cell(row=target_row, column=cols["submission_status"], value=submission_status.value)
    if submission_status.value in STATUS_FILLS:
        status_cell.fill = STATUS_FILLS[submission_status.value]
    ws.cell(row=target_row, column=cols["agent_name"], value=agent_name)
    ws.cell(row=target_row, column=cols["timestamp"], value=ts)
    ws.cell(row=target_row, column=cols["validation_results"], value=validation_results)
    ws.cell(row=target_row, column=cols["extracted_data_summary"], value=extracted_data_summary)

    wb.save(excel_path)
    wb.close()
    return True
