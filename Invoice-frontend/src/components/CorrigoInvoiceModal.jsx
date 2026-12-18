import React from "react";
import {
  META_LEFT_DEFS,
  META_RIGHT_DEFS,
  getUnifiedRows,
  money,
  statusClass,
} from "../utils/invoiceHelpers";

function normalizeCompletionNote(value) {
  return String(value ?? "")
    .replace(/\r\n?/g, "\n")
    .split("\n")
    .map((line) =>
      line
        .replace(/^\s*Completion\s+Notes?\s*:\s*/i, "")
        .replace(/^\s*(?:(?:\d+|[A-Za-z])[.)]\s*|[-*]\s*|[\u2022\u25E6\u25AA\u25CF\u2023\u2043]\s*)/, "")
        .replace(/\s+/g, " ")
        .trim()
    )
    .filter(Boolean)
    .join(" ")
    .replace(/^Note\.\s*/i, "")
    .trim();
}

function splitWorkDescription(value, completionNotes) {
  const text = String(value ?? "");
  const marker = /(?:^|\n)Completion Notes?:[ \t]*/i.exec(text);
  if (marker) {
    const noteStart = marker.index + marker[0].length;
    return {
      description: "",
      completionNote: normalizeCompletionNote(text.slice(noteStart)),
      hasCompletionNote: true,
    };
  }

  const separateNote = normalizeCompletionNote(completionNotes);
  if (separateNote) {
    return {
      description: "",
      completionNote: separateNote,
      hasCompletionNote: true,
    };
  }

  const noteOnly = text.match(/^\s*Note\.\s*/i);
  if (noteOnly) {
    return {
      description: "",
      completionNote: normalizeCompletionNote(text.slice(noteOnly[0].length)),
      hasCompletionNote: true,
    };
  }

  return { description: text, completionNote: "", hasCompletionNote: false };
}

function joinWorkDescription(description, completionNote, hasCompletionNote) {
  if (!hasCompletionNote) return description;
  const separator = description ? "\n" : "";
  return `${description}${separator}Completion Note: ${normalizeCompletionNote(completionNote)}`;
}

function MetaFieldRow({ def, extracted, confirmations, onToggleLowConf, onFocusField }) {
  const fieldObj = extracted?.[def.key] || { value: "", confidence: 0 };
  const isLow = Boolean(def.coreLowChecked) && (fieldObj.confidence || 0) < 0.85;

  return (
    <div className={`corrigo-meta-row ${isLow ? "low-conf-row" : ""}`}>
      <div className="meta-label-wrap">
        <span className="meta-key">{def.label}</span>
      </div>
      <div className="meta-val-wrap">
        <input
          type="text"
          value={fieldObj.value ?? ""}
          readOnly
          aria-readonly="true"
          onFocus={() => onFocusField(def.key)}
        />
        {isLow && (
          <label className="field-confirm-row">
            <input
              type="checkbox"
              checked={confirmations.confirmed_low_confidence_fields.includes(def.key)}
              onChange={(e) => onToggleLowConf(def.key, e.target.checked)}
            />
            <span>Confirm value verified</span>
          </label>
        )}
      </div>
    </div>
  );
}

export default function CorrigoInvoiceModal({
  extracted,
  excelRecord,
  duplicatePo,
  validation,
  poSearch,
  repairCategoryOverride,
  confirmations,
  submitResultMessage,
  onConfirmWoChange,
  onConfirmTaxChange,
  onFieldChange,
  onToggleLowConf,
  onFocusField,
}) {
  const woNum = extracted?.work_order_number?.value || excelRecord?.work_order_number || "—";
  const sopStatus = validation?.suggested_sop_status || "Pending Validation";

  const laborSum = (extracted?.labor_entries || []).reduce((a, b) => a + Number(b.amount || 0), 0);
  const materialsSum = (extracted?.material_entries || []).reduce((a, b) => a + Number(b.amount || 0), 0);
  const miscSum = (extracted?.misc_entries || []).reduce((a, b) => a + Number(b.amount || 0), 0);
  const servicesSum = (extracted?.services_entries || []).reduce((a, b) => a + Number(b.amount || 0), 0);
  const subtotal = laborSum + materialsSum + miscSum + servicesSum;

  const unifiedRows = getUnifiedRows(extracted);
  const wdField = extracted?.work_description || { value: "", confidence: 0 };
  const workDescription = splitWorkDescription(
    wdField.value,
    extracted?.completion_notes?.value
  );
  const wdLow = (wdField.confidence || 0) < 0.85;


  return (
    <div className="card corrigo-modal-card">
      {/* Corrigo Top Bar */}
      <div className="corrigo-modal-top">
        <div className="corrigo-title-row">
          <h2>
            Invoice for <span className="wo-accent">WO# {woNum}</span>
          </h2>
          <span className={`status-pill ${statusClass(validation ? sopStatus : "")}`}>{sopStatus}</span>
          <span className={`status-pill ${excelRecord ? "success" : "warning"}`}>
            {excelRecord ? `Excel Row #${excelRecord.row_index}` : "Excel: No Match"}
          </span>
          {duplicatePo && <strong className="duplicate-row-label">Duplicate PO #</strong>}
        </div>
      </div>

      {/* Excel Master Match Strip */}
      <div className="excel-strip">
        <div>
          <span>ALB PO #</span>
          <strong>{excelRecord?.po_number || poSearch.trim() || "—"}</strong>
        </div>
        <div>
          <span>Work Order #</span>
          <strong>{excelRecord?.work_order_number || "—"}</strong>
        </div>
        <div>
          <span>Excel Invoice #</span>
          <strong>{excelRecord?.invoice_number || "—"}</strong>
        </div>
        <div>
          <span>Excel Amount</span>
          <strong>{money(excelRecord?.invoice_amount)}</strong>
        </div>
        <div>
          <span>Excel PDF File</span>
          <strong>{excelRecord?.pdf_filename || "—"}</strong>
        </div>
        <div>
          <span>Repair Category (Excel)</span>
          <strong>
            {excelRecord ? excelRecord.repair_category || "Missing in Excel" : "Missing"}
          </strong>
        </div>
      </div>

      {/* Group 1: 2-Column Corrigo Metadata */}
      {!extracted ? (
        <div className="muted-small" style={{ padding: "10px 0 16px" }}>
          Upload an invoice PDF or enter a PO number for an uploaded invoice to populate the fields.
        </div>
      ) : (
        <>
          <div className="corrigo-meta-grid">
            <div className="meta-col">
              {META_LEFT_DEFS.map((def) => (
                <MetaFieldRow
                  key={def.key}
                  def={def}
                  extracted={extracted}
                  confirmations={confirmations}
                  onToggleLowConf={onToggleLowConf}
                  onFocusField={onFocusField}
                />
              ))}
            </div>

            <div className="meta-col">
              {META_RIGHT_DEFS.map((def) => (
                <MetaFieldRow
                  key={def.key}
                  def={def}
                  extracted={extracted}
                  confirmations={confirmations}
                  onToggleLowConf={onToggleLowConf}
                  onFocusField={onFocusField}
                />
              ))}
            </div>
          </div>

          {/* Group 2: Unified Corrigo Line-Item Grid */}
          <div className="corrigo-table-wrap">
            <div className="corrigo-table-toolbar">
              <span className="section-label">INVOICE LINE ITEMS</span>
            </div>

            <table className="corrigo-line-table">
              <thead>
                <tr>
                  <th style={{ width: "170px" }}>CATEGORY</th>
                  <th>DESCRIPTION</th>
                  <th style={{ width: "175px" }}>QTY</th>
                  <th style={{ width: "110px" }}>RATE</th>
                  <th style={{ width: "115px" }}>TOTAL</th>
                </tr>
              </thead>
              <tbody>
                {unifiedRows.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="muted-small" style={{ textAlign: "center", padding: "14px" }}>
                      No line items extracted from this PDF.
                    </td>
                  </tr>
                ) : (
                  unifiedRows.map(({ bucket, idx, item, qtyKey }) => {
                    const qtyVal = Number(item[qtyKey] ?? 0);
                    return (
                      <tr key={`${bucket}-${idx}`}>
                        <td>{
                          bucket === "labor" ? "Labor" :
                          bucket === "material" ? "Materials" :
                          bucket === "misc" ? "Miscellaneous" : "Services"
                        }</td>
                        <td>
                          <input type="text" value={item.description ?? ""} readOnly aria-readonly="true" />
                        </td>
                        <td>
                          <div className="qty-cell-wrap">
                            <input type="text" value={qtyVal.toFixed(2)} readOnly aria-readonly="true" />
                          </div>
                        </td>
                        <td>
                          <input type="text" value={money(item.rate ?? 0)} readOnly aria-readonly="true" />
                        </td>
                        <td>
                          <input type="text" value={money(item.amount ?? 0)} readOnly aria-readonly="true" />
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>

            {/* Corrigo Summary Footer */}
            <div className="corrigo-summary-footer">
              <div className="summary-left">
                <div className="discount-row">
                  <span className="meta-key">DISCOUNT</span>
                  <span>None</span>
                </div>
                <div className="bucket-mini-summary">
                  <span>
                    Labor: <strong>{money(laborSum)}</strong>
                  </span>
                  <span>
                    Materials: <strong>{money(materialsSum)}</strong>
                  </span>
                  <span>
                    Miscellaneous: <strong>{money(miscSum)}</strong>
                  </span>
                  <span>
                    Services: <strong>{money(servicesSum)}</strong>
                  </span>
                </div>
              </div>

              <div className="summary-right">
                <div className="summary-total-row">
                  <span className="meta-key">SUBTOTAL</span>
                  <strong>{money(subtotal)}</strong>
                </div>
                <div className="summary-total-row">
                  <span className="meta-key">TAXES</span>
                  <input type="text" value={extracted.tax?.value == null || extracted.tax.value === "" ? "" : money(extracted.tax.value)} readOnly aria-readonly="true" onFocus={() => onFocusField("tax")} />
                </div>
                <div className="summary-total-row">
                  <span className="meta-key">INVOICE TOTAL</span>
                  <input type="text" value={extracted.invoice_total?.value == null || extracted.invoice_total.value === "" ? "" : money(extracted.invoice_total.value)} readOnly aria-readonly="true" onFocus={() => onFocusField("invoice_total")} />
                </div>
              </div>
            </div>
          </div>

          {/* Group 3: WO COMPLETION DETAILS */}
          <div className="corrigo-accordion">
            <div className="corrigo-accordion-header">WO COMPLETION DETAILS</div>
            <div className="completion-grid">
              <div className="completion-left">
                <label className="corrigo-field-row">
                  <span>REPAIR CATEGORY</span>
                  <input
                    type="text"
                    value={repairCategoryOverride}
                    readOnly
                    aria-readonly="true"
                  />
                </label>

                <label className="corrigo-field-row">
                  <span>REPAIR CODE</span>
                  <input
                    type="text"
                    value=""
                    readOnly
                    aria-readonly="true"
                  />
                </label>

                <label className="corrigo-field-row">
                  <span>How many techs worked on this job?</span>
                  <input type="number" value={1} readOnly aria-readonly="true" />
                </label>

                <label className="corrigo-field-row">
                  <span>Refrigerant</span>
                  <input type="text" value="NO" readOnly aria-readonly="true" />
                </label>
              </div>

              <div className="completion-right">
                <span className="meta-key">WORK DONE DESCRIPTION</span>
                <div
                  className={`work-description-editor ${
                    workDescription.description ? "has-description" : "completion-note-only"
                  }`}
                >
                  {(workDescription.description || !workDescription.hasCompletionNote) && (
                    <textarea
                      className="work-description-main"
                      placeholder="Work Done Description"
                      value={workDescription.description}
                      onFocus={() => onFocusField("work_description")}
                      onChange={(e) =>
                        onFieldChange(
                          "work_description",
                          joinWorkDescription(
                            e.target.value,
                            workDescription.completionNote,
                            workDescription.hasCompletionNote
                          )
                        )
                      }
                    />
                  )}
                  {workDescription.hasCompletionNote && (
                    <div className="completion-note-editor">
                      <strong>Completion Note:</strong>
                      <textarea
                        aria-label="Completion Note"
                        value={workDescription.completionNote}
                        readOnly
                        onFocus={() => onFocusField("work_description")}
                      />
                    </div>
                  )}
                </div>
                {wdLow && (
                  <label className="field-confirm-row">
                    <input
                      type="checkbox"
                      checked={confirmations.confirmed_low_confidence_fields.includes("work_description")}
                      onChange={(e) => onToggleLowConf("work_description", e.target.checked)}
                    />
                    <span>Confirm Work Done Description verified</span>
                  </label>
                )}
              </div>
            </div>
          </div>

          <div className="submit-bar">
            <div className="submit-result-msg" role="status">
              {submitResultMessage ||
                (!validation?.can_submit && validation
                  ? "Review the invoice fields and required confirmations before continuing."
                  : "")}
            </div>
            <div className="submit-confirmations">
              {validation?.items?.some((item) => item.code === "PDF_FILENAME_CONTAINS_WO") && (
                <label className="confirm-box">
                  <input
                    type="checkbox"
                    checked={confirmations.confirm_wo_filename}
                    onChange={(event) => onConfirmWoChange(event.target.checked)}
                  />
                  <span>Confirm this is the vendor invoice PDF.</span>
                </label>
              )}
              {validation?.items?.some((item) => item.code === "MISSING_TAX") && (
                <label className="confirm-box">
                  <input
                    type="checkbox"
                    checked={confirmations.confirm_tax_absent_or_zero}
                    onChange={(event) => onConfirmTaxChange(event.target.checked)}
                  />
                  <span>Confirm tax is absent or $0.00.</span>
                </label>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
