import React, { useState } from "react";
import { fetchJson } from "../utils/invoiceHelpers";

export default function AdminPage() {
  const [poNumber, setPoNumber] = useState("");
  const [confirmDelete, setConfirmDelete] = useState("no");
  const [message, setMessage] = useState("");
  const [isDeleting, setIsDeleting] = useState(false);

  const deleteInvoiceHistory = async (event) => {
    event.preventDefault();
    const po = poNumber.trim();
    if (!po || confirmDelete !== "yes") return;

    setIsDeleting(true);
    setMessage("");
    try {
      const result = await fetchJson("/api/admin/invoices/delete", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ po_number: po }),
      });
      setMessage(`Deleted ${result.deleted} saved record(s) for PO ${result.po_number}.`);
      setPoNumber("");
      setConfirmDelete("no");
    } catch (err) {
      setMessage(err.message);
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <main className="admin-view">
      <section className="card admin-delete-card">
        <div className="pane-header">
          <div>
            <h2>Delete invoice data</h2>
            <span className="muted-small">Enter a PO number, select Yes, then click Delete.</span>
          </div>
        </div>
        {message && <div className="banner" role="status">{message}</div>}
        <form className="po-delete-form" onSubmit={deleteInvoiceHistory}>
          <label htmlFor="delete-po-number">PO number
            <input
              id="delete-po-number"
              value={poNumber}
              onChange={(event) => {
                setPoNumber(event.target.value);
                setConfirmDelete("no");
              }}
              placeholder="Enter PO number"
              autoComplete="off"
              required
            />
          </label>
          <label htmlFor="confirm-po-delete">Confirm?
            <select id="confirm-po-delete" value={confirmDelete} onChange={(event) => setConfirmDelete(event.target.value)}>
              <option value="no">No</option>
              <option value="yes">Yes</option>
            </select>
          </label>
          <button className="btn btn-danger" type="submit" disabled={isDeleting || !poNumber.trim() || confirmDelete !== "yes"}>
            {isDeleting ? "Deleting..." : "Delete"}
          </button>
        </form>
        <p className="muted-small">Only saved invoice history is deleted. Uploaded PDFs and the Excel tracker remain unchanged.</p>
      </section>
    </main>
  );
}
