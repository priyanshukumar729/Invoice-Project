import React from "react";
import { money } from "../utils/invoiceHelpers";

export default function ValidationPanel({
  extracted,
  validation,
  corrigoPayload,
  corrigoCtx,
  confirmations,
  simUploadFail,
  submitResultMessage,
  onCorrigoCtxChange,
  onConfirmWoChange,
  onConfirmTaxChange,
  onSimUploadFailChange,
  onRevalidate,
  onSubmit,
}) {
  if (!extracted) {
    return (
      <div className="card section-card">
        <div className="pane-header">
          <h2>SOP Validation Checks &amp; Auto-Corrections</h2>
        </div>
        <div className="validation-list">
          <div className="val-item val-block">
            <div>
              <strong>Required PDF Missing</strong>
              <p>No uploaded PDF found for this PO. Upload the invoice PDF in the app or verify the PO number.</p>
            </div>
          </div>
        </div>
      </div>
    );
  }

  const t = validation?.totals;
  const lineDiffOk = t && t.line_item_vs_pdf_diff !== null && Math.abs(t.line_item_vs_pdf_diff) <= 0.01;
  const corrigoOk = !t || t.pdf_vs_corrigo_diff === null || Math.abs(t.pdf_vs_corrigo_diff) <= 0.01;
  const excelOk = !t || t.pdf_vs_excel_diff === null || Math.abs(t.pdf_vs_excel_diff) <= 0.01;

  const items = validation?.items || [];
  const blockCount = items.filter((i) => i.severity === "block").length;
  const unconfirmedCount = items.filter((i) => i.severity === "warning" && !i.resolved).length;
  const isReadyState = corrigoCtx.portal_state === "ready";

  return (
    <>
      {t && (
        <div className="card section-card">
          <div className="pane-header">
            <h2>Tax &amp; Invoice-Total Reconciliation</h2>
            <span className="muted-small">Line Items + Tax vs PDF, ALB Excel &amp; Corrigo Totals</span>
          </div>
          <div className="totals-grid">
            <div className="total-box">
              <span>Labor</span>
              <strong>{money(t.labor_sum)}</strong>
            </div>
            <div className="total-box">
              <span>Materials</span>
              <strong>{money(t.materials_sum)}</strong>
            </div>
            <div className="total-box">
              <span>Miscellaneous</span>
              <strong>{money(t.misc_sum)}</strong>
            </div>
            <div className="total-box">
              <span>Services</span>
              <strong>{money(t.services_sum)}</strong>
            </div>
            <div className="total-box">
              <span>Tax</span>
              <strong>{money(t.tax)}</strong>
            </div>
            <div className={`total-box ${lineDiffOk ? "highlight-ok" : "highlight-bad"}`}>
              <span>Calculated Line-Item Total</span>
              <strong>{money(t.calculated_line_item_total)}</strong>
            </div>
            <div className={`total-box ${lineDiffOk ? "highlight-ok" : "highlight-bad"}`}>
              <span>PDF Invoice Total</span>
              <strong>{money(t.pdf_invoice_total)}</strong>
            </div>
            <div className={`total-box ${excelOk && corrigoOk ? "highlight-ok" : "highlight-bad"}`}>
              <span>ALB Excel / Corrigo</span>
              <strong>
                {money(t.excel_invoice_amount)} / {money(t.corrigo_total)}
              </strong>
            </div>
          </div>
        </div>
      )}

      <div className="card section-card">
        <div className="pane-header">
          <h2>SOP Validation Checks &amp; Auto-Corrections</h2>
          <span className="muted-small">
            {blockCount} block(s), {unconfirmedCount} unconfirmed warning(s)
          </span>
        </div>

        <div className="validation-list">
          {items.length === 0 ? (
            <div className="val-item val-info">
              <div>
                <strong>All Validation Checks Passed</strong>
                <p>Ready for staged Corrigo transfer &amp; dual PDF upload.</p>
              </div>
            </div>
          ) : (
            items.map((it, idx) => {
              const badgeClass =
                it.severity === "block"
                  ? "danger"
                  : it.severity === "warning"
                  ? it.resolved
                    ? "success"
                    : "warning"
                  : "info";
              const badgeLabel =
                it.severity === "auto_corrected"
                  ? "Auto-Corrected"
                  : it.resolved
                  ? "Confirmed"
                  : it.severity.toUpperCase();
              return (
                <div key={`${it.code}-${idx}`} className={`val-item val-${it.severity}`}>
                  <div>
                    <strong>{it.title}</strong>
                    <p>{it.message}</p>
                  </div>
                  <span className={`status-pill ${badgeClass}`}>{badgeLabel}</span>
                </div>
              );
            })
          )}
        </div>

        <div className="confirmation-controls">
          {items.some((i) => i.code === "PDF_FILENAME_CONTAINS_WO") && (
            <label className="confirm-box">
              <input
                type="checkbox"
                checked={confirmations.confirm_wo_filename}
                onChange={(e) => onConfirmWoChange(e.target.checked)}
              />
              <span>I confirm this WO-named PDF is the valid vendor invoice to submit.</span>
            </label>
          )}
          {items.some((i) => i.code === "MISSING_TAX") && (
            <label className="confirm-box">
              <input
                type="checkbox"
                checked={confirmations.confirm_tax_absent_or_zero}
                onChange={(e) => onConfirmTaxChange(e.target.checked)}
              />
              <span>I confirm tax is absent or $0.00 on this invoice.</span>
            </label>
          )}
        </div>
      </div>

      <div className="card section-card">
        <div className="pane-header">
          <h2>Corrigo Portal Context &amp; Staging Controls</h2>
          <button type="button" className="btn btn-xs" onClick={onRevalidate}>
            Re-Validate
          </button>
        </div>

        <div className="corrigo-ctx-grid">
          <label>
            <span>Corrigo Action</span>
            <select
              value={corrigoCtx.action}
              onChange={(e) => onCorrigoCtxChange("action", e.target.value)}
            >
              <option value="Create">Create</option>
              <option value="Update">Update</option>
            </select>
          </label>

          <label>
            <span>Portal State (Simulated)</span>
            <select
              value={corrigoCtx.portal_state}
              onChange={(e) => onCorrigoCtxChange("portal_state", e.target.value)}
            >
              <option value="ready">Ready for Submission</option>
              <option value="already_completed">Already Completed</option>
              <option value="duplicate_invoice">Duplicate / Rejected Invoice #</option>
              <option value="limit_exceeded">Invoice Limit Exceeded</option>
            </select>
          </label>

          <label>
            <span>Corrigo Portal Total ($)</span>
            <input
              type="number"
              step="0.01"
              placeholder="Optional portal total"
              value={corrigoCtx.existing_corrigo_total ?? ""}
              onChange={(e) =>
                onCorrigoCtxChange(
                  "existing_corrigo_total",
                  e.target.value === "" ? null : parseFloat(e.target.value)
                )
              }
            />
          </label>

          <label>
            <span>Existing Corrigo Work Desc</span>
            <input
              type="text"
              placeholder="Preserved if empty + Create"
              value={corrigoCtx.existing_work_description}
              onChange={(e) => onCorrigoCtxChange("existing_work_description", e.target.value)}
            />
          </label>

          <label className="checkbox-inline" style={{ alignSelf: "end", paddingBottom: "6px" }}>
            <input
              type="checkbox"
              checked={simUploadFail}
              onChange={(e) => onSimUploadFailChange(e.target.checked)}
            />
            <span>Simulate Invoicing Upload Failure</span>
          </label>
        </div>

        <details className="payload-details">
          <summary>Preview Prepared Corrigo Payload (JSON)</summary>
          <pre>{JSON.stringify(corrigoPayload || {}, null, 2)}</pre>
        </details>

        <div className="submit-bar">
          <div className="submit-result-msg">{submitResultMessage}</div>
          <button
            type="button"
            className="btn btn-primary btn-lg"
            disabled={isReadyState ? !validation?.can_submit : false}
            onClick={onSubmit}
          >
            {isReadyState
              ? "Verify, Stage Dual Upload & Record to Excel"
              : "Record Portal Link & SOP Status to Excel"}
          </button>
        </div>
      </div>
    </>
  );
}
