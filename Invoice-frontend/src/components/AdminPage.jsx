import React, { useCallback, useEffect, useState } from "react";
import { fetchJson } from "../utils/invoiceHelpers";

export default function AdminPage() {
  const [poNumber, setPoNumber] = useState("");
  const [message, setMessage] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [recentlyDeleted, setRecentlyDeleted] = useState([]);

  const loadRecentlyDeleted = useCallback(async () => {
    try {
      const result = await fetchJson("/api/admin/invoices");
      setRecentlyDeleted(result.recently_deleted || []);
    } catch (err) {
      console.error("Failed loading recently deleted POs:", err);
    }
  }, []);

  useEffect(() => { loadRecentlyDeleted(); }, [loadRecentlyDeleted]);

  const deleteInvoice = async (event) => {
    event.preventDefault();
    const pos = [...new Set(poNumber.split(/[\s,;]+/).map((po) => po.trim()).filter(Boolean))];
    if (!pos.length || deleting) return;
    setDeleting(true);
    setMessage("");
    try {
      const result = await fetchJson("/api/admin/invoices/delete-bulk", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ po_numbers: pos }),
      });
      setMessage(`${result.deleted.length} of ${result.requested} PO numbers deleted.${result.missing.length ? ` Not found: ${result.missing.map((item) => item.po_number).join(", ")}` : ""}`);
      setPoNumber("");
      await loadRecentlyDeleted();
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
          <label htmlFor="delete-po-number">PO numbers (one per line, or separated by commas/spaces)
            <textarea
              id="delete-po-number"
              value={poNumber}
              onChange={(event) => setPoNumber(event.target.value)}
              placeholder="Enter PO numbers"
              rows={7}
              autoComplete="off"
              required
            />
          </label>
          <button className="btn btn-danger" type="submit" disabled={deleting || !poNumber.trim()}>
            {deleting ? "Deleting..." : "Delete"}
          </button>
        </form>
      </section>
      <section className="card admin-delete-card">
        <h2>Last 10 deleted PO numbers</h2>
        <div className="table-scroll">
          <table className="tracker-table deleted-po-table">
            <thead><tr><th>#</th><th>PO #</th><th>Deleted at</th></tr></thead>
            <tbody>
              {recentlyDeleted.length ? recentlyDeleted.map((item, index) => (
                <tr key={`${item.po_number}-${item.deleted_at}`}>
                  <td>{index + 1}</td>
                  <td>{item.po_number}</td>
                  <td>{new Date(item.deleted_at).toLocaleString()}</td>
                </tr>
              )) : <tr><td colSpan="3">No PO numbers have been deleted yet.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </main>
  );
}
