"""Controlled Corrigo portal adapter & dual-location PDF upload with retry logic."""
from __future__ import annotations

from pathlib import Path
from typing import Literal

from .models import (
    CorrigoContext,
    CorrigoPayload,
    SOPStatus,
    UploadTargetStatus,
)


MAX_UPLOAD_RETRIES = 3


def upload_pdf_with_retry(
    *,
    target: Literal["Invoicing", "Service Chat"],
    pdf_path: Path,
    simulated_failures: int = 0,
) -> UploadTargetStatus:
    """
    Upload the invoice PDF to a Corrigo target ('Invoicing' or 'Service Chat')
    with automatic retry on transient failure.
    """
    if not pdf_path.exists():
        return UploadTargetStatus(
            target=target,
            status="failed",
            attempts=1,
            message=f"PDF file missing at {pdf_path}",
        )

    attempts = 0
    while attempts < MAX_UPLOAD_RETRIES:
        attempts += 1
        if attempts <= simulated_failures:
            # Transient failure simulated; retry unless max attempts reached
            if attempts == MAX_UPLOAD_RETRIES:
                return UploadTargetStatus(
                    target=target,
                    status="failed",
                    attempts=attempts,
                    message=f"{target} upload failed after {attempts} attempt(s). Click Retry to re-attempt.",
                )
            continue
        return UploadTargetStatus(
            target=target,
            status="success",
            attempts=attempts,
            message=f"Uploaded '{pdf_path.name}' to {target} (attempt {attempts}/{MAX_UPLOAD_RETRIES}).",
        )

    return UploadTargetStatus(
        target=target,
        status="failed",
        attempts=attempts,
        message=f"{target} upload failed.",
    )


def execute_corrigo_transfer(
    *,
    payload: CorrigoPayload,
    corrigo: CorrigoContext,
    pdf_path: Path,
    simulate_invoicing_fail_attempts: int = 0,
    simulate_chat_fail_attempts: int = 0,
) -> tuple[SOPStatus, str, list[UploadTargetStatus], str]:
    """
    Execute controlled transfer into Corrigo:
    - If already completed / duplicate / rejected / limit exceeded -> do not re-enter; return link & SOP status.
    - Otherwise upload PDF to both Invoicing and Service Chat with retry and generate invoice link.
    """
    default_link = (
        corrigo.existing_invoice_link.strip()
        or f"https://corrigo.portal/workorders/{payload.work_order_number or payload.po_number}/invoicing/{payload.invoice_number}"
    )

    if corrigo.portal_state == "already_completed":
        return (
            SOPStatus.PENDING_ALREADY_DONE,
            default_link,
            [],
            "Invoice already completed in Corrigo; skipped re-entry and saved existing link & SOP status.",
        )

    if corrigo.portal_state in ("duplicate_invoice", "rejected_invoice"):
        return (
            SOPStatus.PENDING_DUPLICATE_INVOICE,
            default_link,
            [],
            "Invoice number duplicated or rejected in Corrigo; saved link and updated SOP status.",
        )

    if corrigo.portal_state == "limit_exceeded":
        return (
            SOPStatus.PENDING_LIMIT_EXCEED,
            default_link,
            [],
            "Corrigo invoice limit exceeded; saved link and updated SOP status.",
        )

    invoicing_upload = upload_pdf_with_retry(
        target="Invoicing",
        pdf_path=pdf_path,
        simulated_failures=simulate_invoicing_fail_attempts,
    )
    chat_upload = upload_pdf_with_retry(
        target="Service Chat",
        pdf_path=pdf_path,
        simulated_failures=simulate_chat_fail_attempts,
    )
    uploads = [invoicing_upload, chat_upload]

    if invoicing_upload.status != "success" or chat_upload.status != "success":
        return (
            SOPStatus.MANUAL_VERIFICATION_REQUIRED,
            default_link,
            uploads,
            "One or more Corrigo PDF uploads failed after retries; review upload statuses and retry.",
        )

    return (
        SOPStatus.SUBMITTED,
        default_link,
        uploads,
        f"Prepared Corrigo payload, uploaded '{pdf_path.name}' to Invoicing & Service Chat, and recorded submission.",
    )
