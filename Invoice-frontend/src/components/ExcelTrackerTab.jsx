import React, { useState } from "react";
import { money, statusClass } from "../utils/invoiceHelpers";

const SOP_STATUS_OPTIONS = [
  "",
  "Submitted",
  "Pending - already done",
  "Pending - Invoice Number must be unique.",
  "Pending - Invoice Limit Exceed",
  "Manual verification required",
  "Validation failed",
  "PDF extraction failed",
];

export default function ExcelTrackerTab({ records, onRefresh, onOpenPO }) {
  const [statusFilter, setStatusFilter] = useState("");
  const filtered = records.filter((r) => !statusFilter || r.submission_status === statusFilter);

  return (
    <main className="tracker-view">
      <section className="card">
        <div className="pane-header">
          <div>
            <h2>ALB Excel Tracker &amp; Audit Log</h2>
            <span className="muted-small">
              Live status mapped to SOP outcomes in <code>Invoice-database/alb_tracker.xlsx</code>
            </span>
          </div>
          <div className="tracker-actions">
            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="">All Statuses</option>
              {SOP_STATUS_OPTIONS.filter(Boolean).map((st) => (
                <option key={st} value={st}>
                  {st}
                </option>
              ))}
            </select>
            <button type="button" className="btn btn-secondary" onClick={onRefresh}>
              Refresh
            </button>
          </div>
        </div>

        <div className="table-scroll">
          <table className="tracker-table">
            <thead>
              <tr>
                <th>PO #</th>
                <th>WO #</th>
                <th>Invoice #</th>
                <th>Repair Category</th>
                <th>Amount</th>
                <th>PDF File</th>
                <th>SOP Status</th>
                <th>Invoice Link</th>
                <th>Agent</th>
                <th>Timestamp</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((rec) => (
                <tr key={`${rec.row_index}-${rec.po_number}`}>
                  <td>
                    <strong>{rec.po_number}</strong>
                  </td>
                  <td>{rec.work_order_number || "—"}</td>
                  <td>{rec.invoice_number || "—"}</td>
                  <td>{rec.repair_category || "—"}</td>
                  <td>{money(rec.invoice_amount)}</td>
                  <td>{rec.pdf_filename || "—"}</td>
                  <td>
                    <span className={`status-pill ${statusClass(rec.submission_status)}`}>
                      {rec.submission_status || "Pending"}
                    </span>
                  </td>
                  <td>
                    {rec.invoice_link ? (
                      <a href={rec.invoice_link} target="_blank" rel="noreferrer">
                        Link
                      </a>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td>{rec.agent_name || "—"}</td>
                  <td>{rec.timestamp || "—"}</td>
                  <td>
                    <button
                      type="button"
                      className="btn btn-xs"
                      onClick={() => onOpenPO(rec.po_number)}
                    >
                      Open
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </main>
  );
}
