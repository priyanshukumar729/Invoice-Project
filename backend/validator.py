"""Validation engine, auto-corrections, Excel reconciliation, and SOP status mapper."""
from __future__ import annotations

from typing import Optional

from .models import (
    ALBExcelRecord,
    ConfirmationFlags,
    CorrigoContext,
    CorrigoPayload,
    ExtractedInvoiceData,
    SOPStatus,
    TotalsComparison,
    ValidationItem,
    ValidationReport,
    ValidationSeverity,
)
from .pdf_extractor import filename_contains_wo

LOW_CONFIDENCE_THRESHOLD = 0.85


def _safe_float(val, default: float = 0.0) -> float:
    if val is None or val == "":
        return default
    try:
        return round(float(val), 2)
    except (TypeError, ValueError):
        return default


def validate_and_build_payload(
    *,
    extracted: Optional[ExtractedInvoiceData],
    excel_record: Optional[ALBExcelRecord],
    corrigo: CorrigoContext,
    confirmations: ConfirmationFlags,
    repair_category_override: Optional[str] = None,
) -> tuple[ValidationReport, Optional[CorrigoPayload]]:
    """
    Execute all 12 SOP validation rules, Excel reconciliation, confidence checks,
    and automatic Corrigo corrections. Returns (ValidationReport, CorrigoPayload | None).
    """
    items: list[ValidationItem] = []
    auto_corrections: dict[str, str] = {}

    # Rule: Required PDF missing -> Block submission
    if extracted is None:
        items.append(
            ValidationItem(
                code="REQUIRED_PDF_MISSING",
                severity=ValidationSeverity.BLOCK,
                title="Required PDF Missing",
                message="No matching PDF was found or uploaded for this work order/PO.",
                field="pdf_filename",
            )
        )
        empty_totals = TotalsComparison(
            labor_sum=0.0,
            materials_sum=0.0,
            trip_charge=0.0,
            freight=0.0,
            maintenance_fee=0.0,
            tax=0.0,
            calculated_line_item_total=0.0,
            excel_invoice_amount=excel_record.invoice_amount if excel_record else None,
            corrigo_total=corrigo.existing_corrigo_total,
        )
        return (
            ValidationReport(
                can_submit=False,
                has_blocks=True,
                has_unconfirmed_warnings=False,
                suggested_sop_status=SOPStatus.VALIDATION_FAILED,
                items=items,
                auto_corrections=auto_corrections,
                totals=empty_totals,
            ),
            None,
        )

    # Portal short-circuit states: Invoice already completed / Duplicated / Rejected / Limit Exceeded
    if corrigo.portal_state == "already_completed":
        items.append(
            ValidationItem(
                code="INVOICE_ALREADY_COMPLETED",
                severity=ValidationSeverity.INFO,
                title="Invoice Already Completed",
                message="Corrigo shows this invoice is already completed. Do not re-enter; save link and SOP status.",
            )
        )
    elif corrigo.portal_state in ("duplicate_invoice", "rejected_invoice"):
        items.append(
            ValidationItem(
                code="INVOICE_DUPLICATED_OR_REJECTED",
                severity=ValidationSeverity.WARNING,
                title="Invoice Number Duplicated or Rejected",
                message="Corrigo rejected/flagged the invoice number as duplicate. Save link and map SOP status.",
                field="invoice_number",
                resolved=True,
            )
        )
    elif corrigo.portal_state == "limit_exceeded":
        items.append(
            ValidationItem(
                code="INVOICE_LIMIT_EXCEEDED",
                severity=ValidationSeverity.WARNING,
                title="Invoice Limit Exceeded",
                message="Corrigo indicates the invoice amount exceeds the work order NTE/limit.",
                field="invoice_total",
                resolved=True,
            )
        )

    # Rule: PDF filename contains WO -> Warning; require confirmation
    if filename_contains_wo(extracted.pdf_filename):
        confirmed = confirmations.confirm_wo_filename
        items.append(
            ValidationItem(
                code="PDF_FILENAME_CONTAINS_WO",
                severity=ValidationSeverity.WARNING,
                title="PDF Filename Contains 'WO'",
                message=(
                    f"Selected PDF '{extracted.pdf_filename}' contains 'WO' in its filename. "
                    "Confirm this is the final vendor invoice and not a work order sheet."
                ),
                field="pdf_filename",
                requires_confirmation=True,
                resolved=confirmed,
            )
        )

    # Rule: Repair category -> Use Excel's Repair Category value instead of manual lookup; block if missing
    resolved_repair_category = (
        (excel_record.repair_category.strip() if excel_record and excel_record.repair_category else "")
        or (repair_category_override.strip() if repair_category_override else "")
    )
    if not resolved_repair_category:
        items.append(
            ValidationItem(
                code="MISSING_REPAIR_CATEGORY",
                severity=ValidationSeverity.BLOCK,
                title="Missing Repair Category",
                message="Repair Category is missing in the ALB Excel record (and no override provided).",
                field="repair_category",
            )
        )

    # Compute line-item totals vs PDF total vs Excel vs Corrigo
    labor_sum = (
        round(sum(e.amount for e in extracted.labor_entries), 2)
        if extracted.labor_entries
        else _safe_float(extracted.labor_total.value, 0.0)
    )
    materials_sum = (
        round(sum(e.amount for e in extracted.material_entries), 2)
        if extracted.material_entries
        else _safe_float(extracted.materials_total.value, 0.0)
    )
    trip_charge = _safe_float(extracted.trip_charge.value, 0.0)
    freight = _safe_float(extracted.freight.value, 0.0)
    maintenance_fee = _safe_float(extracted.maintenance_fee.value, 0.0)

    misc_sum = (
        round(sum(e.amount for e in extracted.misc_entries), 2)
        if extracted.misc_entries
        else round(trip_charge + freight, 2)
    )
    services_sum = (
        round(sum(e.amount for e in extracted.services_entries), 2)
        if extracted.services_entries
        else maintenance_fee
    )

    # Rule: Missing tax -> Confirm whether tax is absent or 0.00
    tax_missing = extracted.tax.value is None or extracted.tax.value == ""
    if tax_missing:
        items.append(
            ValidationItem(
                code="MISSING_TAX",
                severity=ValidationSeverity.WARNING,
                title="Missing Tax Field",
                message="Tax was not detected on the PDF. Confirm whether tax is absent or 0.00 before proceeding.",
                field="tax",
                requires_confirmation=True,
                resolved=confirmations.confirm_tax_absent_or_zero,
            )
        )
    tax_val = _safe_float(extracted.tax.value, 0.0)

    calculated_total = round(
        labor_sum + materials_sum + misc_sum + services_sum + tax_val, 2
    )
    pdf_total = (
        _safe_float(extracted.invoice_total.value)
        if extracted.invoice_total.value not in (None, "")
        else None
    )
    excel_amount = excel_record.invoice_amount if excel_record else None
    corrigo_total = corrigo.existing_corrigo_total

    line_vs_pdf_diff = round(pdf_total - calculated_total, 2) if pdf_total is not None else None
    pdf_vs_corrigo_diff = (
        round(pdf_total - corrigo_total, 2)
        if (pdf_total is not None and corrigo_total is not None)
        else None
    )
    pdf_vs_excel_diff = (
        round(pdf_total - excel_amount, 2)
        if (pdf_total is not None and excel_amount is not None)
        else None
    )

    totals = TotalsComparison(
        labor_sum=labor_sum,
        materials_sum=materials_sum,
        misc_sum=misc_sum,
        services_sum=services_sum,
        trip_charge=trip_charge,
        freight=freight,
        maintenance_fee=maintenance_fee,
        tax=tax_val,
        calculated_line_item_total=calculated_total,
        pdf_invoice_total=pdf_total,
        excel_invoice_amount=excel_amount,
        corrigo_total=corrigo_total,
        line_item_vs_pdf_diff=line_vs_pdf_diff,
        pdf_vs_corrigo_diff=pdf_vs_corrigo_diff,
        pdf_vs_excel_diff=pdf_vs_excel_diff,
    )

    # Rule: PDF invoice total differs from extracted line-item total -> Block submission and highlight
    if pdf_total is None:
        items.append(
            ValidationItem(
                code="MISSING_PDF_TOTAL",
                severity=ValidationSeverity.BLOCK,
                title="Missing PDF Invoice Total",
                message="Could not extract Invoice Total from PDF.",
                field="invoice_total",
            )
        )
    elif line_vs_pdf_diff is not None and abs(line_vs_pdf_diff) > 0.01:
        items.append(
            ValidationItem(
                code="PDF_TOTAL_MISMATCH_LINE_ITEMS",
                severity=ValidationSeverity.BLOCK,
                title="PDF Total Differs From Line-Item Total",
                message=(
                    f"Extracted line items sum to ${calculated_total:.2f}, "
                    f"but PDF Invoice Total is ${pdf_total:.2f} (difference ${line_vs_pdf_diff:+.2f})."
                ),
                field="invoice_total",
            )
        )

    # Rule: Invoice total differs from Corrigo total -> Block submission
    if pdf_vs_corrigo_diff is not None and abs(pdf_vs_corrigo_diff) > 0.01:
        items.append(
            ValidationItem(
                code="INVOICE_TOTAL_DIFFERS_FROM_CORRIGO",
                severity=ValidationSeverity.BLOCK,
                title="Invoice Total Differs From Corrigo Total",
                message=(
                    f"PDF Invoice Total (${pdf_total:.2f}) differs from Corrigo total "
                    f"(${corrigo_total:.2f}) by ${pdf_vs_corrigo_diff:+.2f}."
                ),
                field="invoice_total",
            )
        )

    # Rule: Invoice total exceeds NTE -> Warning / Limit Exceed check
    if (
        pdf_total is not None
        and corrigo.nte_amount is not None
        and pdf_total > corrigo.nte_amount + 0.01
    ):
        items.append(
            ValidationItem(
                code="INVOICE_EXCEEDS_NTE",
                severity=ValidationSeverity.BLOCK,
                title="Invoice Total Exceeds NTE Limit",
                message=(
                    f"PDF Invoice Total (${pdf_total:.2f}) exceeds Corrigo NTE "
                    f"(${corrigo.nte_amount:.2f}) by ${pdf_total - corrigo.nte_amount:.2f}."
                ),
                field="invoice_total",
            )
        )

    # Excel reconciliation checks (PO, Invoice Number, Work Order, Invoice Amount)
    if excel_record is not None:
        ext_po = str(extracted.po_number.value or "").strip()
        if ext_po and ext_po.lower() != excel_record.po_number.strip().lower():
            items.append(
                ValidationItem(
                    code="EXCEL_PO_MISMATCH",
                    severity=ValidationSeverity.WARNING,
                    title="PO Number Mismatch With Excel",
                    message=f"PDF PO '{ext_po}' differs from ALB Excel PO '{excel_record.po_number}'.",
                    field="po_number",
                    requires_confirmation=True,
                    resolved="po_number" in confirmations.confirmed_low_confidence_fields,
                )
            )
        ext_inv = str(extracted.invoice_number.value or "").strip()
        if excel_record.invoice_number and ext_inv and ext_inv.lower() != excel_record.invoice_number.strip().lower():
            items.append(
                ValidationItem(
                    code="EXCEL_INVOICE_NUMBER_MISMATCH",
                    severity=ValidationSeverity.WARNING,
                    title="Invoice Number Mismatch With Excel",
                    message=f"PDF Invoice # '{ext_inv}' differs from ALB Excel '{excel_record.invoice_number}'.",
                    field="invoice_number",
                    requires_confirmation=True,
                    resolved="invoice_number" in confirmations.confirmed_low_confidence_fields,
                )
            )
        ext_wo = str(extracted.work_order_number.value or "").strip()
        if excel_record.work_order_number and ext_wo and ext_wo.lower() != excel_record.work_order_number.strip().lower():
            items.append(
                ValidationItem(
                    code="EXCEL_WO_MISMATCH",
                    severity=ValidationSeverity.WARNING,
                    title="Work Order Number Mismatch With Excel",
                    message=f"PDF WO '{ext_wo}' differs from ALB Excel '{excel_record.work_order_number}'.",
                    field="work_order_number",
                    requires_confirmation=True,
                    resolved="work_order_number" in confirmations.confirmed_low_confidence_fields,
                )
            )
        if pdf_vs_excel_diff is not None and abs(pdf_vs_excel_diff) > 0.01:
            items.append(
                ValidationItem(
                    code="EXCEL_AMOUNT_MISMATCH",
                    severity=ValidationSeverity.WARNING,
                    title="Invoice Amount Differs From ALB Excel",
                    message=(
                        f"PDF total (${pdf_total:.2f}) differs from ALB Excel amount "
                        f"(${excel_amount:.2f}) by ${pdf_vs_excel_diff:+.2f}."
                    ),
                    field="invoice_total",
                    requires_confirmation=True,
                    resolved="invoice_total" in confirmations.confirmed_low_confidence_fields,
                )
            )

    # Low-confidence field checks -> require manual confirmation
    confidence_fields = {
        "po_number": extracted.po_number,
        "work_order_number": extracted.work_order_number,
        "job_service_date": extracted.job_service_date,
        "invoice_date": extracted.invoice_date,
        "invoice_number": extracted.invoice_number,
        "work_description": extracted.work_description,
        "invoice_total": extracted.invoice_total,
    }
    for fname, field_obj in confidence_fields.items():
        # Skip work_description low-confidence warning when Create action preserves existing value
        if (
            fname == "work_description"
            and corrigo.action == "Create"
            and not str(field_obj.value or "").strip()
            and corrigo.existing_work_description.strip()
        ):
            continue
        if field_obj.confidence < LOW_CONFIDENCE_THRESHOLD:
            confirmed = field_obj.confirmed or (fname in confirmations.confirmed_low_confidence_fields)
            items.append(
                ValidationItem(
                    code=f"LOW_CONFIDENCE_{fname.upper()}",
                    severity=ValidationSeverity.WARNING,
                    title=f"Low Confidence: {fname.replace('_', ' ').title()}",
                    message=(
                        f"Field '{fname}' has confidence {int(field_obj.confidence * 100)}%. "
                        "Please verify against the highlighted PDF source."
                    ),
                    field=fname,
                    requires_confirmation=True,
                    resolved=confirmed,
                )
            )

    # Auto-Correction 1: Technician count is not 1 -> Correct automatically
    final_tech_count = corrigo.technician_count
    if corrigo.technician_count != 1:
        final_tech_count = 1
        auto_corrections["technician_count"] = f"{corrigo.technician_count} -> 1"
        items.append(
            ValidationItem(
                code="AUTO_CORRECT_TECHNICIAN_COUNT",
                severity=ValidationSeverity.AUTO_CORRECTED,
                title="Technician Count Auto-Corrected",
                message=f"Technician count was {corrigo.technician_count}; automatically corrected to 1.",
                field="technician_count",
                resolved=True,
            )
        )

    # Auto-Correction 2: Refrigerant is not NO -> Correct automatically
    final_refrigerant = corrigo.refrigerant
    if str(corrigo.refrigerant).strip().upper() != "NO":
        final_refrigerant = "NO"
        auto_corrections["refrigerant"] = f"{corrigo.refrigerant} -> NO"
        items.append(
            ValidationItem(
                code="AUTO_CORRECT_REFRIGERANT",
                severity=ValidationSeverity.AUTO_CORRECTED,
                title="Refrigerant Auto-Corrected",
                message=f"Refrigerant was '{corrigo.refrigerant}'; automatically corrected to 'NO'.",
                field="refrigerant",
                resolved=True,
            )
        )

    # Auto-Correction 3: Work description is empty with Create action -> Preserve existing value
    raw_work_desc = str(extracted.work_description.value or "").strip()
    final_work_desc = raw_work_desc
    if corrigo.action == "Create" and not raw_work_desc and corrigo.existing_work_description.strip():
        final_work_desc = corrigo.existing_work_description.strip()
        auto_corrections["work_description"] = "Preserved existing Corrigo Work Description"
        items.append(
            ValidationItem(
                code="PRESERVE_EXISTING_WORK_DESCRIPTION",
                severity=ValidationSeverity.AUTO_CORRECTED,
                title="Preserved Existing Work Description",
                message="Extracted Work Description is empty with Create action; preserved existing Corrigo value.",
                field="work_description",
                resolved=True,
            )
        )

    has_blocks = any(it.severity == ValidationSeverity.BLOCK for it in items)
    has_unconfirmed = any(
        it.severity == ValidationSeverity.WARNING and it.requires_confirmation and not it.resolved
        for it in items
    )

    # Determine suggested SOP status
    if corrigo.portal_state == "already_completed":
        suggested_status = SOPStatus.PENDING_ALREADY_DONE
    elif corrigo.portal_state in ("duplicate_invoice", "rejected_invoice"):
        suggested_status = SOPStatus.PENDING_DUPLICATE_INVOICE
    elif corrigo.portal_state == "limit_exceeded":
        suggested_status = SOPStatus.PENDING_LIMIT_EXCEED
    elif has_blocks:
        suggested_status = SOPStatus.VALIDATION_FAILED
    elif has_unconfirmed:
        suggested_status = SOPStatus.MANUAL_VERIFICATION_REQUIRED
    else:
        suggested_status = SOPStatus.SUBMITTED

    # In portal short-circuit states, agent shouldn't re-enter/submit; they record link & SOP status
    can_submit = (
        not has_blocks
        and not has_unconfirmed
        and corrigo.portal_state == "ready"
    )

    subtotal_val = round(labor_sum + materials_sum + misc_sum + services_sum, 2)
    payload = CorrigoPayload(
        po_number=str(extracted.po_number.value or (excel_record.po_number if excel_record else "")),
        work_order_number=str(
            extracted.work_order_number.value or (excel_record.work_order_number if excel_record else "")
        ),
        customer_name=str(extracted.customer_name.value or ""),
        service_location=str(extracted.service_location.value or ""),
        terms=str(extracted.terms.value or ""),
        repair_category=resolved_repair_category,
        repair_code=corrigo.repair_code.strip(),
        service_date=str(extracted.job_service_date.value or ""),
        invoice_date=str(extracted.invoice_date.value or ""),
        invoice_number=str(extracted.invoice_number.value or ""),
        work_description=final_work_desc,
        labor_total=labor_sum,
        materials_total=materials_sum,
        misc_total=misc_sum,
        services_total=services_sum,
        trip_charge=trip_charge,
        freight=freight,
        maintenance_fee=maintenance_fee,
        subtotal=subtotal_val,
        tax=tax_val,
        invoice_total=pdf_total if pdf_total is not None else calculated_total,
        technician_count=final_tech_count,
        refrigerant=final_refrigerant,
        action=corrigo.action,
        labor_entries=extracted.labor_entries,
        material_entries=extracted.material_entries,
        misc_entries=extracted.misc_entries,
        services_entries=extracted.services_entries,
    )

    report = ValidationReport(
        can_submit=can_submit,
        has_blocks=has_blocks,
        has_unconfirmed_warnings=has_unconfirmed,
        suggested_sop_status=suggested_status,
        items=items,
        auto_corrections=auto_corrections,
        totals=totals,
    )
    return report, payload
