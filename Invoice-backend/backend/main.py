"""FastAPI backend for Corrigo Invoice Automation."""
from __future__ import annotations

import base64
import binascii
import json
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .corrigo_service import execute_corrigo_transfer, upload_pdf_with_retry
from . import database
from .mysql_connection import check_mysql
from .excel_service import (
    delete_excel_records_by_po,
    find_excel_record_by_po,
    list_excel_records,
    merge_excel_records,
    update_excel_record,
)
from .models import (
    ALBExcelRecord,
    ExtractedInvoiceData,
    SOPStatus,
    SubmitInvoiceRequest,
    SubmitInvoiceResponse,
    UploadTargetStatus,
    ValidateAndPrepareRequest,
    ValidationReport,
)
from .pdf_extractor import (
    extract_invoice_from_pdf,
    render_pdf_page_png,
)
from .validator import validate_and_build_payload

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "Invoice-database"
ALB_PDF_DIR = DATA_DIR / "alb_pdfs"
UPLOADED_PDF_DIR = DATA_DIR / "uploads"
UPLOADED_EXCEL_DIR = UPLOADED_PDF_DIR / "excel"
ALB_EXCEL_PATH = DATA_DIR / "alb_tracker.xlsx"
FRONTEND_DIR = ROOT_DIR / "Invoice-frontend"
FRONTEND_DIST_DIR = FRONTEND_DIR / "dist"

UPLOADED_PDF_DIR.mkdir(parents=True, exist_ok=True)
UPLOADED_EXCEL_DIR.mkdir(parents=True, exist_ok=True)
ALB_PDF_DIR.mkdir(parents=True, exist_ok=True)

# In-memory registry mapping pdf_id -> Path for fast page rendering
PDF_REGISTRY: dict[str, Path] = {}
PDF_EXTRACTION_CACHE: dict[str, tuple[float, ExtractedInvoiceData]] = {}

app = FastAPI(title="Corrigo Invoice Automation API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class UploadPDFRequest(BaseModel):
    filename: str
    content_base64: str
    po_number: Optional[str] = None
    replace_previous_uploads: bool = False


class UploadExcelRequest(BaseModel):
    filename: str
    content_base64: str


class AutoSaveInvoiceRequest(BaseModel):
    extracted: dict
    excel_record: Optional[dict] = None
    corrigo: dict
    confirmations: dict
    repair_category_override: str = ""
    agent_name: str = "Universal Agent"


class DeleteInvoiceRequest(BaseModel):
    po_number: str


class BulkDeleteInvoicesRequest(BaseModel):
    po_numbers: list[str]


class RetryUploadRequest(BaseModel):
    pdf_id: str
    target: str
    simulated_failures: int = 0


class LookupResponse(BaseModel):
    po_number: str
    excel_record: Optional[ALBExcelRecord] = None
    extracted: Optional[ExtractedInvoiceData] = None
    available_pdfs: list[ExtractedInvoiceData] = Field(default_factory=list)
    lookup_warnings: list[str] = Field(default_factory=list)
    saved_draft: Optional[dict] = None
    duplicate_po: Optional[dict] = None


def _register_pdf(extracted: ExtractedInvoiceData) -> None:
    PDF_REGISTRY[extracted.pdf_id] = Path(extracted.pdf_path)


def _extract_and_register(pdf_path: Path) -> ExtractedInvoiceData:
    cache_key = str(pdf_path.resolve())
    modified = pdf_path.stat().st_mtime
    cached = PDF_EXTRACTION_CACHE.get(cache_key)
    if cached and cached[0] == modified:
        extracted = cached[1]
    else:
        extracted = extract_invoice_from_pdf(pdf_path)
        PDF_EXTRACTION_CACHE[cache_key] = (modified, extracted)
    _register_pdf(extracted)
    return extracted


def _remove_previous_uploaded_pdfs(except_path: Path) -> None:
    keep_path = except_path.resolve()
    for pdf_path in UPLOADED_PDF_DIR.glob("*.pdf"):
        previous_path = pdf_path.resolve()
        if previous_path == keep_path:
            continue
        try:
            pdf_path.unlink()
        except OSError as exc:
            raise HTTPException(
                status_code=500,
                detail=f"Could not replace previous uploaded PDF '{pdf_path.name}': {exc}",
            ) from exc

        PDF_EXTRACTION_CACHE.pop(str(previous_path), None)
        for pdf_id, registered_path in list(PDF_REGISTRY.items()):
            if registered_path.resolve() == previous_path:
                PDF_REGISTRY.pop(pdf_id, None)


def _resolve_pdf_path(pdf_id: str) -> Optional[Path]:
    if pdf_id in PDF_REGISTRY and PDF_REGISTRY[pdf_id].exists():
        return PDF_REGISTRY[pdf_id]
    for folder in (ALB_PDF_DIR, UPLOADED_PDF_DIR):
        for pdf in folder.glob("*.pdf"):
            ext = _extract_and_register(pdf)
            if ext.pdf_id == pdf_id:
                return pdf
    return None


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "excel_path": str(ALB_EXCEL_PATH), "alb_pdf_dir": str(ALB_PDF_DIR)}


@app.get("/api/admin/mysql")
def mysql_status() -> dict:
    """Check configured MySQL connectivity without changing stored data."""
    return check_mysql()


@app.get("/admin", include_in_schema=False)
def admin_refresh_redirect() -> RedirectResponse:
    return RedirectResponse(url="/", status_code=302)


@app.post("/api/invoices/autosave")
def autosave_invoice(req: AutoSaveInvoiceRequest) -> dict:
    extracted = req.extracted
    pdf_id = str(extracted.get("pdf_id") or "")
    if not pdf_id:
        raise HTTPException(status_code=400, detail="Invoice PDF id is required.")
    po = extracted.get("po_number") or {}
    po_number = str(po.get("value") or "") if isinstance(po, dict) else str(po)
    database.save_invoice(
        pdf_id, str(extracted.get("pdf_filename") or ""), po_number, req.agent_name,
        {"extracted": extracted, "excel_record": req.excel_record, "corrigo": req.corrigo,
         "confirmations": req.confirmations, "repair_category_override": req.repair_category_override},
    )
    return {"status": "saved", "updated_at": datetime.now().isoformat(timespec="seconds")}


@app.get("/api/admin/invoices")
def admin_invoices() -> dict:
    return {
        "pos": database.list_admin_pos(),
        "recently_deleted": database.list_recently_deleted_pos(10),
    }


@app.post("/api/admin/invoices/delete")
@app.delete("/api/admin/invoices/delete")
def delete_invoice_history(req: DeleteInvoiceRequest) -> dict:
    po_number = req.po_number.strip()
    if not po_number:
        raise HTTPException(status_code=400, detail="PO number is required.")
    deleted = database.delete_invoices_by_po(po_number)
    excel_deleted = delete_excel_records_by_po(ALB_EXCEL_PATH, po_number)
    if not deleted and not excel_deleted:
        raise HTTPException(status_code=404, detail=f"No saved invoice history found for PO '{po_number}'.")
    return {"po_number": po_number, "deleted": deleted, "excel_rows_deleted": excel_deleted}


@app.post("/api/admin/invoices/delete-bulk")
def delete_invoice_history_bulk(req: BulkDeleteInvoicesRequest) -> dict:
    po_numbers = list(dict.fromkeys(po.strip() for po in req.po_numbers if po.strip()))
    if not po_numbers:
        raise HTTPException(status_code=400, detail="Enter at least one PO number.")
    if len(po_numbers) > 1000:
        raise HTTPException(status_code=400, detail="A maximum of 1000 PO numbers can be deleted at once.")
    deleted, missing = [], []
    for po in po_numbers:
        count = database.delete_invoices_by_po(po)
        excel_count = delete_excel_records_by_po(ALB_EXCEL_PATH, po)
        item = {"po_number": po, "deleted": count, "excel_rows_deleted": excel_count}
        (deleted if count or excel_count else missing).append(item)
    return {"requested": len(po_numbers), "deleted": deleted, "missing": missing}


@app.get("/api/excel/records")
def get_excel_records() -> dict:
    records = list_excel_records(ALB_EXCEL_PATH)
    return {"records": [r.model_dump() for r in records], "excel_path": str(ALB_EXCEL_PATH)}


@app.get("/api/excel/download")
def download_excel():
    if not ALB_EXCEL_PATH.exists():
        raise HTTPException(status_code=404, detail="ALB Excel tracker not found.")
    return FileResponse(
        path=ALB_EXCEL_PATH,
        filename=ALB_EXCEL_PATH.name,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.get("/api/alb-pdfs")
def list_alb_pdfs() -> dict:
    files = sorted(p.name for p in ALB_PDF_DIR.glob("*.pdf"))
    return {"files": files, "folder": str(ALB_PDF_DIR)}


@app.get("/api/uploaded-pdfs")
def list_uploaded_pdfs() -> dict:
    files: list[ExtractedInvoiceData] = []
    warnings: list[str] = []
    for pdf_path in sorted(UPLOADED_PDF_DIR.glob("*.pdf")):
        try:
            files.append(_extract_and_register(pdf_path))
        except Exception as exc:
            warnings.append(f"Could not read uploaded PDF '{pdf_path.name}': {exc}")
    return {"files": [item.model_dump() for item in files], "warnings": warnings}


@app.get("/api/lookup", response_model=LookupResponse)
def lookup_by_po(po_number: str) -> LookupResponse:
    po_clean = po_number.strip()
    if not po_clean:
        raise HTTPException(status_code=400, detail="PO number is required.")
    if database.is_po_deleted(po_clean):
        return LookupResponse(
            po_number=po_clean,
            lookup_warnings=[f"PO '{po_clean}' not found. This PO was deleted."],
        )
    prior_po_open = database.find_prior_po_open(po_clean)
    database.record_po_opened(po_clean)

    excel_rec = find_excel_record_by_po(ALB_EXCEL_PATH, po_clean)
    matched: list[ExtractedInvoiceData] = []
    warnings: list[str] = []
    target = po_clean.casefold()
    # PO search uses PDFs uploaded through the application. ALB/sample folders
    # are intentionally excluded so agents never need developer-managed files.
    for pdf_path in sorted(UPLOADED_PDF_DIR.glob("*.pdf")):
        try:
            item = _extract_and_register(pdf_path)
        except Exception as exc:
            warnings.append(f"Could not read uploaded PDF '{pdf_path.name}': {exc}")
            continue
        filename_match = target in pdf_path.stem.casefold()
        extracted_po = str(item.po_number.value or "").strip().casefold()
        if filename_match or extracted_po == target:
            matched.append(item)

    # For a repeated PO, open the newest matching PDF first. A saved draft for
    # an older PDF must not replace the data from a newly uploaded invoice.
    matched.sort(
        key=lambda item: (Path(item.pdf_path).stat().st_mtime, item.pdf_filename.casefold()),
        reverse=True,
    )
    extracted = matched[0] if matched else None
    if not matched:
        warnings.append(f"No uploaded PDF found for PO '{po_clean}'. Upload the invoice PDF in the app or check the PO number.")

    return LookupResponse(
        po_number=po_clean,
        excel_record=excel_rec,
        extracted=extracted,
        available_pdfs=matched,
        lookup_warnings=warnings,
        saved_draft=database.get_invoice(extracted.pdf_id) if extracted else None,
        duplicate_po=(
            {"updated_at": prior_po_open["opened_at"], "pdf_filename": "Previously opened in this website"}
            if prior_po_open else database.find_prior_po_invoice(po_clean, extracted.pdf_id if extracted else "")
        ),
    )


@app.post("/api/upload-excel")
def upload_excel(req: UploadExcelRequest) -> dict:
    safe_name = Path(req.filename).name
    if Path(safe_name).suffix.lower() not in (".xlsx", ".csv"):
        raise HTTPException(status_code=400, detail="Please upload a .csv or .xlsx ALB workbook.")
    raw_b64 = req.content_base64.split(",", 1)[-1]
    try:
        workbook_bytes = base64.b64decode(raw_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=400, detail="Invalid Excel upload payload.") from exc

    UPLOADED_EXCEL_DIR.mkdir(parents=True, exist_ok=True)
    uploaded_path = UPLOADED_EXCEL_DIR / safe_name
    if uploaded_path.exists():
        uploaded_path = UPLOADED_EXCEL_DIR / (
            f"{uploaded_path.stem}-{datetime.now().strftime('%Y%m%d%H%M%S%f')}{uploaded_path.suffix}"
        )
    uploaded_path.write_bytes(workbook_bytes)
    try:
        database.save_document(uploaded_path.name, "excel", workbook_bytes)
        records_added, records_updated = merge_excel_records(ALB_EXCEL_PATH, uploaded_path)
    except Exception as exc:
        uploaded_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"Could not import this Excel workbook: {exc}") from exc
    return {
        "status": "ok",
        "filename": uploaded_path.name,
        "records_added": records_added,
        "records_updated": records_updated,
        "records": len(list_excel_records(ALB_EXCEL_PATH)),
    }


@app.post("/api/upload-pdf", response_model=LookupResponse)
def upload_pdf(req: UploadPDFRequest) -> LookupResponse:
    safe_name = Path(req.filename).name
    if not safe_name.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    raw_b64 = req.content_base64
    if "," in raw_b64:
        raw_b64 = raw_b64.split(",", 1)[1]
    try:
        pdf_bytes = base64.b64decode(raw_b64)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid base64 PDF payload: {exc}") from exc

    UPLOADED_PDF_DIR.mkdir(parents=True, exist_ok=True)
    dest_path = UPLOADED_PDF_DIR / safe_name
    if dest_path.exists():
        dest_path = UPLOADED_PDF_DIR / f"{dest_path.stem}-{datetime.now().strftime('%Y%m%d%H%M%S%f')}{dest_path.suffix}"
    dest_path.write_bytes(pdf_bytes)
    database.save_document(dest_path.name, "pdf", pdf_bytes)

    try:
        extracted = _extract_and_register(dest_path)
    except Exception as exc:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=f"PDF extraction failed: {exc}") from exc

    # Keep uploaded source PDFs permanently in both the uploads folder and database archive.

    effective_po = (req.po_number or str(extracted.po_number.value or "")).strip()
    excel_rec = find_excel_record_by_po(ALB_EXCEL_PATH, effective_po) if effective_po else None

    prior_po_open = database.find_prior_po_open(effective_po)
    database.record_po_opened(effective_po)
    return LookupResponse(
        po_number=effective_po,
        excel_record=excel_rec,
        extracted=extracted,
        available_pdfs=[extracted],
        lookup_warnings=extracted.extraction_warnings,
        duplicate_po=(
            {"updated_at": prior_po_open["opened_at"], "pdf_filename": "Previously opened in this website"}
            if prior_po_open else database.find_prior_po_invoice(effective_po, extracted.pdf_id)
        ),
    )


@app.get("/api/pdfs/{pdf_id}/page/{page_num}")
def get_pdf_page_image(pdf_id: str, page_num: int = 1):
    pdf_path = _resolve_pdf_path(pdf_id)
    if pdf_path is None:
        raise HTTPException(status_code=404, detail="PDF not found.")
    try:
        png_bytes = render_pdf_page_png(pdf_path, page_num=page_num, zoom=2.0)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(content=png_bytes, media_type="image/png")


@app.post("/api/validate")
def validate_invoice(req: ValidateAndPrepareRequest) -> dict:
    report, payload = validate_and_build_payload(
        extracted=req.extracted,
        excel_record=req.excel_record,
        corrigo=req.corrigo,
        confirmations=req.confirmations,
        repair_category_override=req.repair_category_override,
    )
    return {
        "validation": report.model_dump(),
        "corrigo_payload": payload.model_dump() if payload else None,
    }


@app.post("/api/retry-upload", response_model=UploadTargetStatus)
def retry_upload(req: RetryUploadRequest) -> UploadTargetStatus:
    if req.target not in ("Invoicing", "Service Chat"):
        raise HTTPException(status_code=400, detail="Target must be 'Invoicing' or 'Service Chat'.")
    pdf_path = _resolve_pdf_path(req.pdf_id)
    if pdf_path is None:
        raise HTTPException(status_code=404, detail="PDF not found for retry.")
    return upload_pdf_with_retry(
        target=req.target,  # type: ignore[arg-type]
        pdf_path=pdf_path,
        simulated_failures=req.simulated_failures,
    )


@app.post("/api/submit", response_model=SubmitInvoiceResponse)
def submit_invoice(req: SubmitInvoiceRequest) -> SubmitInvoiceResponse:
    report, payload = validate_and_build_payload(
        extracted=req.extracted,
        excel_record=req.excel_record,
        corrigo=req.corrigo,
        confirmations=req.confirmations,
        repair_category_override=req.repair_category_override,
    )
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    assert payload is not None
    database.save_invoice(
        req.extracted.pdf_id, req.extracted.pdf_filename,
        str(req.extracted.po_number.value or ""), req.agent_name,
        {"extracted": req.extracted.model_dump(),
         "excel_record": req.excel_record.model_dump() if req.excel_record else None,
         "corrigo": req.corrigo.model_dump(), "confirmations": req.confirmations.model_dump(),
         "repair_category_override": req.repair_category_override,
         "validation": report.model_dump(), "corrigo_payload": payload.model_dump()},
    )

    pdf_path = Path(req.extracted.pdf_path)
    summary_dict = {
        "invoice_number": payload.invoice_number,
        "customer_name": payload.customer_name,
        "service_location": payload.service_location,
        "terms": payload.terms,
        "service_date": payload.service_date,
        "invoice_date": payload.invoice_date,
        "labor": payload.labor_total,
        "materials": payload.materials_total,
        "misc": payload.misc_total,
        "services": payload.services_total,
        "trip": payload.trip_charge,
        "freight": payload.freight,
        "maintenance": payload.maintenance_fee,
        "subtotal": payload.subtotal,
        "tax": payload.tax,
        "total": payload.invoice_total,
        "repair_category": payload.repair_category,
        "repair_code": payload.repair_code,
    }
    validation_summary = "; ".join(f"[{it.severity.value}] {it.title}" for it in report.items) or "All checks passed"

    # Portal short-circuit states save link & SOP status directly to Excel without re-entering
    if req.corrigo.portal_state in ("already_completed", "duplicate_invoice", "rejected_invoice", "limit_exceeded"):
        sop_status, link, uploads, msg = execute_corrigo_transfer(
            payload=payload,
            corrigo=req.corrigo,
            pdf_path=pdf_path,
        )
        excel_ok = update_excel_record(
            ALB_EXCEL_PATH,
            po_number=payload.po_number,
            invoice_link=link,
            submission_status=sop_status,
            agent_name=req.agent_name,
            validation_results=validation_summary,
            extracted_data_summary=json.dumps(summary_dict),
            work_order_number=payload.work_order_number,
            invoice_number=payload.invoice_number,
            repair_category=payload.repair_category,
            invoice_amount=payload.invoice_total,
            pdf_filename=req.extracted.pdf_filename,
            timestamp=ts,
        )
        database.set_invoice_status(req.extracted.pdf_id, str(sop_status.value if hasattr(sop_status, "value") else sop_status))
        return SubmitInvoiceResponse(
            submitted=False,
            sop_status=sop_status,
            invoice_link=link,
            validation=report,
            corrigo_payload=payload,
            uploads=uploads,
            excel_updated=excel_ok,
            timestamp=ts,
            message=msg,
        )

    # Normal path: block if hard blocks or unconfirmed warnings remain
    if not report.can_submit:
        excel_ok = update_excel_record(
            ALB_EXCEL_PATH,
            po_number=payload.po_number,
            invoice_link="",
            submission_status=report.suggested_sop_status,
            agent_name=req.agent_name,
            validation_results=validation_summary,
            extracted_data_summary=json.dumps(summary_dict),
            work_order_number=payload.work_order_number,
            invoice_number=payload.invoice_number,
            repair_category=payload.repair_category,
            invoice_amount=payload.invoice_total,
            pdf_filename=req.extracted.pdf_filename,
            timestamp=ts,
        )
        database.set_invoice_status(req.extracted.pdf_id, str(report.suggested_sop_status.value))
        return SubmitInvoiceResponse(
            submitted=False,
            sop_status=report.suggested_sop_status,
            invoice_link="",
            validation=report,
            corrigo_payload=payload,
            uploads=[],
            excel_updated=excel_ok,
            timestamp=ts,
            message="Submission blocked due to unresolved validation errors or required confirmations.",
        )

    sop_status, link, uploads, msg = execute_corrigo_transfer(
        payload=payload,
        corrigo=req.corrigo,
        pdf_path=pdf_path,
        simulate_invoicing_fail_attempts=req.simulate_invoicing_upload_fail_attempts,
        simulate_chat_fail_attempts=req.simulate_chat_upload_fail_attempts,
    )
    excel_ok = update_excel_record(
        ALB_EXCEL_PATH,
        po_number=payload.po_number,
        invoice_link=link,
        submission_status=sop_status,
        agent_name=req.agent_name,
        validation_results=validation_summary,
        extracted_data_summary=json.dumps(summary_dict),
        work_order_number=payload.work_order_number,
        invoice_number=payload.invoice_number,
        repair_category=payload.repair_category,
        invoice_amount=payload.invoice_total,
        pdf_filename=req.extracted.pdf_filename,
        timestamp=ts,
    )
    database.set_invoice_status(req.extracted.pdf_id, str(sop_status.value if hasattr(sop_status, "value") else sop_status))

    return SubmitInvoiceResponse(
        submitted=(sop_status == SOPStatus.SUBMITTED),
        sop_status=sop_status,
        invoice_link=link,
        validation=report,
        corrigo_payload=payload,
        uploads=uploads,
        excel_updated=excel_ok,
        timestamp=ts,
        message=msg,
    )


STATIC_FRONTEND_DIR = FRONTEND_DIST_DIR if (FRONTEND_DIST_DIR / "index.html").exists() else FRONTEND_DIR
if STATIC_FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(STATIC_FRONTEND_DIR), html=True), name="frontend")
