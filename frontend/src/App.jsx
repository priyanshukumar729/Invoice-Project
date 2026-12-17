import React, { useCallback, useEffect, useState } from "react";
import TopBar from "./components/TopBar";
import LookupBar from "./components/LookupBar";
import PdfViewerPane from "./components/PdfViewerPane";
import CorrigoInvoiceModal from "./components/CorrigoInvoiceModal";
import ExcelTrackerTab from "./components/ExcelTrackerTab";
import AdminPage from "./components/AdminPage";
import { fetchJson } from "./utils/invoiceHelpers";

const DEFAULT_CORRIGO_CTX = {
  action: "Create",
  portal_state: "ready",
  existing_corrigo_total: null,
  nte_amount: null,
  repair_code: "",
  technician_count: 1,
  refrigerant: "NO",
  existing_work_description: "",
};

const DEFAULT_CONFIRMATIONS = {
  confirm_wo_filename: false,
  confirm_tax_absent_or_zero: false,
  confirmed_low_confidence_fields: [],
};

export default function App() {
  const [activeTab, setActiveTab] = useState(window.location.pathname === "/admin" ? "admin" : "workspace");
  const [agentName, setAgentName] = useState(localStorage.getItem("invoice-agent-name") || "Invoice Agent");
  const [saveState, setSaveState] = useState("Saved to database");
  const handleAgentNameChange = useCallback((value) => {
    setAgentName(value);
    localStorage.setItem("invoice-agent-name", value);
  }, []);
  const [poSearch, setPoSearch] = useState("");
  const [quickRecords, setQuickRecords] = useState([]);
  const [lookupWarnings, setLookupWarnings] = useState([]);
  const [pdfUploadStatus, setPdfUploadStatus] = useState("");

  const [extracted, setExtracted] = useState(null);
  const [excelRecord, setExcelRecord] = useState(null);
  const [validation, setValidation] = useState(null);

  const [corrigoCtx, setCorrigoCtx] = useState(DEFAULT_CORRIGO_CTX);
  const [repairCategoryOverride, setRepairCategoryOverride] = useState("");
  const [confirmations, setConfirmations] = useState(DEFAULT_CONFIRMATIONS);
  const [submitResultMessage, setSubmitResultMessage] = useState("");

  const [showPdf, setShowPdf] = useState(false);
  const [currentPage, setCurrentPage] = useState(1);
  const [activeBboxField, setActiveBboxField] = useState(null);

  const loadExcelRecords = useCallback(async () => {
    try {
      const data = await fetchJson("/api/excel/records");
      setQuickRecords(data.records || []);
    } catch (err) {
      console.error("Failed loading Excel records:", err);
    }
  }, []);

  const runValidation = useCallback(
    async (nextExtracted, nextExcel, nextCtx, nextConfs, nextRepairCat) => {
      if (!nextExtracted) {
        setValidation(null);
        return;
      }
      try {
        const res = await fetchJson("/api/validate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            agent_name: agentName,
            extracted: nextExtracted,
            excel_record: nextExcel,
            corrigo: nextCtx,
            confirmations: nextConfs,
            repair_category_override: nextRepairCat.trim() || null,
          }),
        });
        setValidation(res.validation);
      } catch (err) {
        console.error("Validation error:", err);
      }
    },
    [agentName]
  );

  useEffect(() => {
    const timer = setTimeout(() => {
      runValidation(extracted, excelRecord, corrigoCtx, confirmations, repairCategoryOverride);
    }, 150);
    return () => clearTimeout(timer);
  }, [extracted, excelRecord, corrigoCtx, confirmations, repairCategoryOverride, runValidation]);

  useEffect(() => {
    if (!extracted?.pdf_id) return undefined;
    setSaveState("Saving...");
    const payload = { extracted, excel_record: excelRecord, corrigo: corrigoCtx,
      confirmations, repair_category_override: repairCategoryOverride, agent_name: agentName };
    const timer = setTimeout(async () => {
      try {
        await fetchJson("/api/invoices/autosave", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        setSaveState("Saved to database");
      } catch (err) {
        setSaveState(`Save failed: ${err.message}`);
      }
    }, 500);
    const flushOnClose = () => {
      const body = new Blob([JSON.stringify(payload)], { type: "application/json" });
      if (navigator.sendBeacon) navigator.sendBeacon("/api/invoices/autosave", body);
    };
    window.addEventListener("pagehide", flushOnClose);
    return () => { clearTimeout(timer); window.removeEventListener("pagehide", flushOnClose); };
  }, [extracted, excelRecord, corrigoCtx, confirmations, repairCategoryOverride, agentName]);

  const applyLookupResponse = (data) => {
    const draft = data.saved_draft || {};
    setExcelRecord(draft.excel_record || data.excel_record);
    setExtracted(draft.extracted || data.extracted);
    setLookupWarnings(data.lookup_warnings || []);
    setShowPdf(false);
    setCurrentPage(1);
    setActiveBboxField(null);
    setConfirmations(draft.confirmations || DEFAULT_CONFIRMATIONS);
    setSubmitResultMessage("");
    setCorrigoCtx(draft.corrigo || { ...DEFAULT_CORRIGO_CTX });
    setRepairCategoryOverride(draft.repair_category_override ?? data.excel_record?.repair_category ?? "");
    if (draft.agent_name) {
      setAgentName(draft.agent_name);
      localStorage.setItem("invoice-agent-name", draft.agent_name);
    }
  };

  const handleLookupPO = useCallback(async (po) => {
    const cleaned = (po || "").trim();
    if (!cleaned) return;
    setPdfUploadStatus("");
    try {
      const data = await fetchJson(`/api/lookup?po_number=${encodeURIComponent(cleaned)}`);
      applyLookupResponse(data);
    } catch (err) {
      setLookupWarnings([err.message]);
    }
  }, []);

  const fileAsDataUrl = (file) => new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error(`Could not read ${file.name}.`));
    reader.readAsDataURL(file);
  });

  const handleUploadPdf = async (files) => {
    const selectedFiles = Array.from(files || []);
    if (!selectedFiles.length) return;
    setPdfUploadStatus(`Uploading ${selectedFiles.length} PDF${selectedFiles.length === 1 ? "" : "s"}...`);
    const warnings = [];
    const uploaded = [];
    let lastData = null;
    let replacePreviousUploads = true;
    for (const file of selectedFiles) {
      try {
        lastData = await fetchJson("/api/upload-pdf", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            filename: file.name,
            content_base64: await fileAsDataUrl(file),
            po_number: null,
            replace_previous_uploads: replacePreviousUploads,
          }),
        });
        if (lastData.extracted) uploaded.push(lastData.extracted);
        replacePreviousUploads = false;
      } catch (err) {
        warnings.push(`${file.name}: ${err.message}`);
      }
    }
    setPdfUploadStatus(
      uploaded.length
        ? uploaded.length > 1 && uploaded.length === selectedFiles.length
          ? "Invoices Generated"
          : `Uploaded ${uploaded.length} of ${selectedFiles.length} PDF${selectedFiles.length === 1 ? "" : "s"}${uploaded.length > 1 ? ". Search by PO # to open an invoice." : "."}`
        : "No PDFs were uploaded."
    );
    if (uploaded.length > 1) {
      setExtracted(null);
      setExcelRecord(null);
      setPoSearch("");
      setRepairCategoryOverride("");
      setCorrigoCtx({ ...DEFAULT_CORRIGO_CTX });
      setConfirmations(DEFAULT_CONFIRMATIONS);
      setSubmitResultMessage("");
      setShowPdf(false);
      setCurrentPage(1);
      setActiveBboxField(null);
      setLookupWarnings(warnings);
      return;
    }
    if (lastData?.po_number) {
      setPoSearch(lastData.po_number);
      try {
        const data = await fetchJson(`/api/lookup?po_number=${encodeURIComponent(lastData.po_number)}`);
        applyLookupResponse(data);
      } catch (err) {
        applyLookupResponse(lastData);
        warnings.push(err.message);
      }
    } else if (lastData) {
      applyLookupResponse(lastData);
    }
    setLookupWarnings(warnings);
  };

  const handleUploadExcel = async (file) => {
    if (!file) return;
    try {
      const data = await fetchJson("/api/upload-excel", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filename: file.name, content_base64: await fileAsDataUrl(file) }),
      });
      await loadExcelRecords();
      if (poSearch.trim()) await handleLookupPO(poSearch);
      setLookupWarnings([
        `ALB file merged: ${data.records_added} new PO records added, ${data.records_updated} existing PO records updated (${data.records} total).`,
      ]);
    } catch (err) {
      setLookupWarnings([err.message]);
    }
  };

  useEffect(() => {
    loadExcelRecords();
  }, [loadExcelRecords]);

  const handleFieldChange = (key, value) => {
    setExtracted((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        [key]: { ...(prev[key] || { confidence: 1.0 }), value },
      };
    });
  };

  const handleToggleLowConf = (fieldKey, checked) => {
    setConfirmations((prev) => {
      const list = prev.confirmed_low_confidence_fields;
      const next = checked
        ? list.includes(fieldKey)
          ? list
          : [...list, fieldKey]
        : list.filter((x) => x !== fieldKey);
      return { ...prev, confirmed_low_confidence_fields: next };
    });
  };

  const handleFocusField = (fieldKey) => {
    setActiveBboxField(fieldKey);
    const bboxPage = extracted?.[fieldKey]?.bbox?.page;
    if (bboxPage && bboxPage !== currentPage) {
      setCurrentPage(bboxPage);
    }
  };

  const handleSubmit = async () => {
    if (!extracted) return;
    try {
      const res = await fetchJson("/api/submit", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          agent_name: agentName,
          extracted,
          excel_record: excelRecord,
          corrigo: corrigoCtx,
          confirmations,
          repair_category_override: repairCategoryOverride.trim() || null,
          simulate_invoicing_upload_fail_attempts: 0,
          simulate_chat_upload_fail_attempts: 0,
        }),
      });
      setValidation(res.validation);
      setSubmitResultMessage(`[${res.sop_status}] ${res.message}`);
      await loadExcelRecords();
    } catch (err) {
      setSubmitResultMessage(`Error: ${err.message}`);
    }
  };

  return (
    <>
      <TopBar
        activeTab={activeTab}
        onSwitchTab={(tab) => {
          setActiveTab(tab);
          const target = tab === "admin" ? "/admin" : "/";
          if (window.location.pathname !== target) window.history.pushState({}, "", target);
          if (tab === "tracker") loadExcelRecords();
        }}
        agentName={agentName}
        onAgentNameChange={handleAgentNameChange}
      />

      {activeTab === "admin" ? (
        <AdminPage />
      ) : activeTab === "workspace" ? (
        <main className="workspace">
          <section className="workspace-intro">
            <div>
              <h2>Invoice Review</h2>
            </div>
          </section>
          <LookupBar
            poSearch={poSearch}
            onPoSearchChange={setPoSearch}
            onLookupPO={handleLookupPO}
            onUploadPdf={handleUploadPdf}
            onUploadExcel={handleUploadExcel}
            pdfUploadStatus={pdfUploadStatus}
            selectedPdfId={extracted?.pdf_id}
            showPdf={showPdf}
            onTogglePdf={() => setShowPdf((v) => !v)}
            lookupWarnings={lookupWarnings}
          />

          {extracted && (
            <section className={`split-grid ${showPdf ? "" : "pdf-hidden"}`}>
              {showPdf && (
                <PdfViewerPane
                  extracted={extracted}
                  currentPage={currentPage}
                  onPageChange={setCurrentPage}
                  activeBboxField={activeBboxField}
                />
              )}

              <div className="right-pane">
                <CorrigoInvoiceModal
                  extracted={extracted}
                  excelRecord={excelRecord}
                  validation={validation}
                  poSearch={poSearch}
                  repairCategoryOverride={repairCategoryOverride}
                  confirmations={confirmations}
                  submitResultMessage={submitResultMessage}
                  onConfirmWoChange={(value) =>
                    setConfirmations((prev) => ({ ...prev, confirm_wo_filename: value }))
                  }
                  onConfirmTaxChange={(value) =>
                    setConfirmations((prev) => ({ ...prev, confirm_tax_absent_or_zero: value }))
                  }
                  onFieldChange={handleFieldChange}
                  onToggleLowConf={handleToggleLowConf}
                  onFocusField={handleFocusField}
                />
              </div>
            </section>
          )}
          {extracted && <div className="save-status" role="status">{saveState}</div>}
        </main>
      ) : (
        <ExcelTrackerTab
          records={quickRecords}
          onRefresh={loadExcelRecords}
          onOpenPO={(po) => {
            setActiveTab("workspace");
            setPoSearch(po);
            handleLookupPO(po);
          }}
        />
      )}
    </>
  );
}
