from __future__ import annotations

from enum import Enum
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class SOPStatus(str, Enum):
    PENDING_ALREADY_DONE = "Pending - already done"
    PENDING_DUPLICATE_INVOICE = "Pending - Invoice Number must be unique."
    PENDING_LIMIT_EXCEED = "Pending - Invoice Limit Exceed"
    SUBMITTED = "Submitted"
    PDF_EXTRACTION_FAILED = "PDF extraction failed"
    MANUAL_VERIFICATION_REQUIRED = "Manual verification required"
    VALIDATION_FAILED = "Validation failed"


class BoundingBox(BaseModel):
    page: int = 1
    x0: float
    y0: float
    x1: float
    y1: float
    page_width: float
    page_height: float


class ExtractedField(BaseModel):
    value: Any = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    bbox: Optional[BoundingBox] = None
    source_text: Optional[str] = None
    confirmed: bool = False
    auto_corrected: bool = False
    note: Optional[str] = None


class LaborEntry(BaseModel):
    description: str = "Labor"
    hours: float = 0.0
    rate: float = 0.0
    amount: float = 0.0
    confidence: float = 0.9
    bbox: Optional[BoundingBox] = None


class MaterialEntry(BaseModel):
    description: str = ""
    quantity: float = 1.0
    rate: float = 0.0
    amount: float = 0.0
    confidence: float = 0.9
    bbox: Optional[BoundingBox] = None


class CorrigoLineItem(BaseModel):
    bucket: Literal["Labor", "Materials", "Misc", "Services"]
    description: str
    quantity: float = 1.0
    rate: float = 0.0
    amount: float = 0.0
    confidence: float = 0.9
    bbox: Optional[BoundingBox] = None


class ExtractedInvoiceData(BaseModel):
    pdf_id: str
    pdf_filename: str
    pdf_path: str
    page_count: int = 1
    customer_name: ExtractedField = Field(default_factory=ExtractedField)
    service_location: ExtractedField = Field(default_factory=ExtractedField)
    terms: ExtractedField = Field(default_factory=ExtractedField)
    po_number: ExtractedField = Field(default_factory=ExtractedField)
    work_order_number: ExtractedField = Field(default_factory=ExtractedField)
    job_service_date: ExtractedField = Field(default_factory=ExtractedField)
    invoice_date: ExtractedField = Field(default_factory=ExtractedField)
    invoice_number: ExtractedField = Field(default_factory=ExtractedField)
    work_description: ExtractedField = Field(default_factory=ExtractedField)
    completion_notes: ExtractedField = Field(default_factory=ExtractedField)
    labor_entries: list[LaborEntry] = Field(default_factory=list)
    material_entries: list[MaterialEntry] = Field(default_factory=list)
    misc_entries: list[CorrigoLineItem] = Field(default_factory=list)
    services_entries: list[CorrigoLineItem] = Field(default_factory=list)
    labor_total: ExtractedField = Field(default_factory=ExtractedField)
    materials_total: ExtractedField = Field(default_factory=ExtractedField)
    misc_total: ExtractedField = Field(default_factory=ExtractedField)
    services_total: ExtractedField = Field(default_factory=ExtractedField)
    trip_charge: ExtractedField = Field(default_factory=ExtractedField)
    freight: ExtractedField = Field(default_factory=ExtractedField)
    maintenance_fee: ExtractedField = Field(default_factory=ExtractedField)
    subtotal: ExtractedField = Field(default_factory=ExtractedField)
    tax: ExtractedField = Field(default_factory=ExtractedField)
    invoice_total: ExtractedField = Field(default_factory=ExtractedField)
    tax_explicit_zero_or_absent: bool = False
    extraction_warnings: list[str] = Field(default_factory=list)


class ALBExcelRecord(BaseModel):
    row_index: int
    po_number: str
    work_order_number: str = ""
    invoice_number: str = ""
    repair_category: str = ""
    invoice_amount: Optional[float] = None
    pdf_filename: str = ""
    invoice_link: str = ""
    submission_status: str = ""
    agent_name: str = ""
    timestamp: str = ""
    validation_results: str = ""
    extracted_data_summary: str = ""


class CorrigoContext(BaseModel):
    action: Literal["Create", "Update"] = "Create"
    existing_work_description: str = ""
    existing_corrigo_total: Optional[float] = None
    nte_amount: Optional[float] = None
    repair_code: str = ""
    technician_count: int = 1
    refrigerant: str = "NO"
    portal_state: Literal[
        "ready",
        "already_completed",
        "duplicate_invoice",
        "rejected_invoice",
        "limit_exceeded",
    ] = "ready"
    existing_invoice_link: str = ""
    simulate_upload_failure_once: bool = False


class ValidationSeverity(str, Enum):
    BLOCK = "block"
    WARNING = "warning"
    AUTO_CORRECTED = "auto_corrected"
    INFO = "info"


class ValidationItem(BaseModel):
    code: str
    severity: ValidationSeverity
    title: str
    message: str
    field: Optional[str] = None
    resolved: bool = False
    requires_confirmation: bool = False


class ConfirmationFlags(BaseModel):
    confirm_wo_filename: bool = False
    confirm_tax_absent_or_zero: bool = False
    confirmed_low_confidence_fields: list[str] = Field(default_factory=list)


class TotalsComparison(BaseModel):
    labor_sum: float
    materials_sum: float
    misc_sum: float = 0.0
    services_sum: float = 0.0
    trip_charge: float
    freight: float
    maintenance_fee: float
    tax: float
    calculated_line_item_total: float
    pdf_invoice_total: Optional[float] = None
    excel_invoice_amount: Optional[float] = None
    corrigo_total: Optional[float] = None
    line_item_vs_pdf_diff: Optional[float] = None
    pdf_vs_corrigo_diff: Optional[float] = None
    pdf_vs_excel_diff: Optional[float] = None


class ValidationReport(BaseModel):
    can_submit: bool
    has_blocks: bool
    has_unconfirmed_warnings: bool
    suggested_sop_status: SOPStatus
    items: list[ValidationItem] = Field(default_factory=list)
    auto_corrections: dict[str, Any] = Field(default_factory=dict)
    totals: TotalsComparison


class CorrigoPayload(BaseModel):
    po_number: str
    work_order_number: str
    customer_name: str = ""
    service_location: str = ""
    terms: str = ""
    repair_category: str
    repair_code: str = ""
    service_date: str
    invoice_date: str
    invoice_number: str
    work_description: str
    labor_total: float
    materials_total: float
    misc_total: float = 0.0
    services_total: float = 0.0
    trip_charge: float
    freight: float
    maintenance_fee: float
    subtotal: float = 0.0
    tax: float
    invoice_total: float
    technician_count: int = 1
    refrigerant: str = "NO"
    action: str = "Create"
    labor_entries: list[LaborEntry] = Field(default_factory=list)
    material_entries: list[MaterialEntry] = Field(default_factory=list)
    misc_entries: list[CorrigoLineItem] = Field(default_factory=list)
    services_entries: list[CorrigoLineItem] = Field(default_factory=list)


class ValidateAndPrepareRequest(BaseModel):
    agent_name: str = "Agent"
    extracted: ExtractedInvoiceData
    excel_record: Optional[ALBExcelRecord] = None
    corrigo: CorrigoContext = Field(default_factory=CorrigoContext)
    confirmations: ConfirmationFlags = Field(default_factory=ConfirmationFlags)
    repair_category_override: Optional[str] = None


class UploadTargetStatus(BaseModel):
    target: Literal["Invoicing", "Service Chat"]
    status: Literal["pending", "success", "failed", "retrying"]
    attempts: int = 0
    message: str = ""


class SubmitInvoiceRequest(ValidateAndPrepareRequest):
    simulate_invoicing_upload_fail_attempts: int = 0
    simulate_chat_upload_fail_attempts: int = 0


class SubmitInvoiceResponse(BaseModel):
    submitted: bool
    sop_status: SOPStatus
    invoice_link: str = ""
    validation: ValidationReport
    corrigo_payload: CorrigoPayload
    uploads: list[UploadTargetStatus] = Field(default_factory=list)
    excel_updated: bool = False
    timestamp: str
    message: str
