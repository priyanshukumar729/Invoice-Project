import React, { useState } from "react";
import { fetchJson } from "../utils/invoiceHelpers";

export default function LookupBar({
  poSearch,
  onPoSearchChange,
  onLookupPO,
  onUploadPdf,
  onUploadExcel,
  pdfUploadStatus,
  selectedPdfId,
  showPdf,
  onTogglePdf,
  lookupWarnings,
  duplicatePo,
}) {
  const [dragOver, setDragOver] = useState(false);
  const [selectedPdfFiles, setSelectedPdfFiles] = useState([]);
  const [selectedExcelFile, setSelectedExcelFile] = useState(null);
  const [fileSelectionWarning, setFileSelectionWarning] = useState("");
  const [deletePos, setDeletePos] = useState("");
  const [deleteMessage, setDeleteMessage] = useState("");
  const [deleting, setDeleting] = useState(false);

  const deletePoHistory = async () => {
    const poNumbers = [...new Set(deletePos.split(/[\s,;]+/).map((po) => po.trim()).filter(Boolean))];
    if (!poNumbers.length || deleting) return;
    setDeleting(true);
    setDeleteMessage("");
    try {
      const result = await fetchJson("/api/admin/invoices/delete-bulk", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ po_numbers: poNumbers }),
      });
      setDeleteMessage(`${result.deleted.length} of ${result.requested} PO numbers deleted.${result.missing.length ? ` Not found: ${result.missing.map((item) => item.po_number).join(", ")}` : ""}`);
      setDeletePos("");
    } catch (err) {
      setDeleteMessage(err.message);
    } finally {
      setDeleting(false);
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setDragOver(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length) {
      const droppedFiles = Array.from(e.dataTransfer.files);
      const pdfFiles = droppedFiles.filter((file) => file.name.toLowerCase().endsWith(".pdf"));
      setSelectedPdfFiles(pdfFiles);
      setFileSelectionWarning(
        pdfFiles.length === droppedFiles.length ? "" : "Only PDF files can be added here."
      );
    }
  };

  const submitSelectedFiles = async () => {
    if (selectedPdfFiles.length && !selectedExcelFile) {
      setFileSelectionWarning("Select an ALB CSV/Excel file with the PDF before submitting.");
      return;
    }
    if (selectedPdfFiles.length) {
      await onUploadPdf(selectedPdfFiles);
      setSelectedPdfFiles([]);
      setFileSelectionWarning("");
    }
    if (selectedExcelFile) {
      await onUploadExcel(selectedExcelFile);
      setSelectedExcelFile(null);
    }
  };

  return (
    <section className="lookup-bar card">
      <div className="lookup-controls">
        <div className="upload-selection-group">
          <label
            className={`dropzone-compact ${dragOver ? "dragover" : ""}`}
            onDragOver={(e) => {
              e.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={handleDrop}
          >
            <input
              type="file"
              accept=".pdf,application/pdf"
              multiple
              hidden
              onChange={(e) => {
                if (e.target.files?.length) {
                  setSelectedPdfFiles(Array.from(e.target.files));
                  setFileSelectionWarning("");
                }
                e.target.value = "";
              }}
            />
            <span className="dropzone-icon">PDF</span>
            <div>
              <strong>Vendor Invoice PDFs</strong>
              {selectedPdfFiles.length > 0 && (
                <div className="muted-small">
                  {`${selectedPdfFiles.length} PDF${selectedPdfFiles.length === 1 ? "" : "s"} selected; submit to upload`}
                </div>
              )}
            </div>
          </label>
          <label className="dropzone-compact excel-dropzone">
            <input
              type="file"
              accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              hidden
              onChange={(e) => {
                if (e.target.files?.[0]) {
                  setSelectedExcelFile(e.target.files[0]);
                  setFileSelectionWarning("");
                }
                e.target.value = "";
              }}
            />
            <span className="dropzone-icon">CSV / XLSX</span>
            <div>
              <strong>ALB CSV / Excel</strong>
              {selectedExcelFile && (
                <div className="muted-small">{selectedExcelFile.name}</div>
              )}
            </div>
          </label>
          <button
            type="button"
            className="upload-submit"
            disabled={!selectedPdfFiles.length && !selectedExcelFile}
            onClick={submitSelectedFiles}
          >
            Submit
          </button>
        </div>

        <div className="po-search-card">
          <div className="po-search-heading">
            <label htmlFor="poSearchInput">PO #</label>
            {duplicatePo && <strong className="duplicate-po-badge">Duplicate PO #</strong>}
          </div>
          <div className="po-input-row">
            <input
              id="poSearchInput"
              type="text"
              placeholder="e.g. 01662439"
              value={poSearch}
              onChange={(e) => onPoSearchChange(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") onLookupPO(poSearch);
              }}
            />
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => onLookupPO(poSearch)}
            >
              Open Invoice
            </button>
          </div>
          {selectedPdfId && (
            <button type="button" className="source-pdf-toggle" onClick={onTogglePdf}>
              {showPdf ? "Hide Source PDF" : "Show Source PDF"}
            </button>
          )}
          {duplicatePo && (
            <div className="duplicate-po-inline" role="alert">
              Previous invoice found for PO {duplicatePo.po_number} ({duplicatePo.updated_at}).
            </div>
          )}
        </div>
        <div className="po-delete-side-card">
          <label htmlFor="front-delete-pos">Delete PO data</label>
          <textarea
            id="front-delete-pos"
            value={deletePos}
            onChange={(event) => setDeletePos(event.target.value)}
            placeholder="Paste PO numbers (one per line, comma, or space)"
            rows={2}
          />
          <button type="button" className="btn btn-danger" onClick={deletePoHistory} disabled={deleting || !deletePos.trim()}>
            {deleting ? "Deleting..." : "Delete"}
          </button>
          {deleteMessage && <div className="inline-delete-message" role="status">{deleteMessage}</div>}
        </div>
      </div>

      {fileSelectionWarning && (
        <div className="upload-selection-warning" role="alert">{fileSelectionWarning}</div>
      )}
      {pdfUploadStatus && !selectedPdfId && (
        <div className="pdf-upload-status" role="status">{pdfUploadStatus}</div>
      )}

      {lookupWarnings && lookupWarnings.length > 0 && (
        <div className="banner">{lookupWarnings.join(" | ")}</div>
      )}
    </section>
  );
}
