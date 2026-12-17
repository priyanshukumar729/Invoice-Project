import React, { useState } from "react";
import { fetchJson } from "../utils/invoiceHelpers";

export default function AdminPage() {
  const [poNumber, setPoNumber] = useState("");
  const [message, setMessage] = useState("");
  const [deleting, setDeleting] = useState(false);

  const deleteInvoice = async (event) => {
    event.preventDefault();
    const po = poNumber.trim();
    if (!po || deleting) return;
    setDeleting(true);
    setMessage("");
    try {
      const result = await fetchJson("/api/admin/invoices/delete", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ po_number: po }),
      });
      setMessage(`PO ${result.po_number} deleted.`);
      setPoNumber("");
    } catch (err) {
      setMessage(err.message);
    } finally {
      setDeleting(false);
    }
  };

  return (
    <main className="admin-view">
      <section className="card admin-delete-card">
        <h2>Delete invoice data</h2>
        {message && <div className="banner" role="status">{message}</div>}
        <form className="po-delete-form" onSubmit={deleteInvoice}>
          <label htmlFor="delete-po-number">PO #
            <input
              id="delete-po-number"
              value={poNumber}
              onChange={(event) => setPoNumber(event.target.value)}
              placeholder="PO number"
              autoComplete="off"
              required
            />
          </label>
          <button className="btn btn-danger" type="submit" disabled={deleting || !poNumber.trim()}>
            {deleting ? "Deleting..." : "Delete"}
          </button>
        </form>
      </section>
    </main>
  );
}
