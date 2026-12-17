import React, { useCallback, useEffect, useState } from "react";
import { fetchJson } from "../utils/invoiceHelpers";

export default function AdminPage() {
  const [agents, setAgents] = useState([]);
  const [invoices, setInvoices] = useState([]);
  const [name, setName] = useState("");
  const [message, setMessage] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [agentData, invoiceData] = await Promise.all([
        fetchJson("/api/admin/agents"), fetchJson("/api/admin/invoices"),
      ]);
      setAgents(agentData.agents || []);
      setInvoices(invoiceData.invoices || []);
    } catch (err) { setMessage(err.message); }
  }, []);

  useEffect(() => { refresh(); }, [refresh]);

  const addAgent = async (event) => {
    event.preventDefault();
    try {
      await fetchJson("/api/admin/agents", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name }),
      });
      setName(""); setMessage("Agent added.");
      await refresh(); window.dispatchEvent(new Event("agents-updated"));
    } catch (err) { setMessage(err.message); }
  };

  const deleteAgent = async (agent) => {
    if (!window.confirm(`Remove ${agent.name} from the agent list? Existing invoice history will be kept.`)) return;
    try {
      await fetchJson(`/api/admin/agents/${agent.id}`, { method: "DELETE" });
      setMessage(`${agent.name} removed. Existing invoice history remains saved.`);
      await refresh(); window.dispatchEvent(new Event("agents-updated"));
    } catch (err) { setMessage(err.message); }
  };

  return (
    <main className="admin-view">
      <section className="card">
        <div className="pane-header"><div><h2>Admin</h2><span className="muted-small">Manage agents and review saved invoice activity.</span></div><button className="btn btn-outline" onClick={refresh}>Refresh</button></div>
        {message && <div className="banner">{message}</div>}
        <form className="admin-add-agent" onSubmit={addAgent}>
          <label htmlFor="new-agent-name">Add agent</label>
          <input id="new-agent-name" value={name} maxLength={100} onChange={(e) => setName(e.target.value)} placeholder="Agent name" required />
          <button className="btn btn-primary" type="submit">Add Agent</button>
        </form>
        <h3>Agents ({agents.length})</h3>
        <div className="admin-agent-list">
          {agents.map((agent) => <div className="admin-agent-row" key={agent.id}>
            <strong>{agent.name}</strong><span className="muted-small">Added {agent.created_at}</span>
            <button type="button" className="btn btn-xs" onClick={() => deleteAgent(agent)}>Remove</button>
          </div>)}
          {!agents.length && <p className="muted-small">No agents saved yet.</p>}
        </div>
      </section>
      <section className="card admin-history-card">
        <div className="pane-header"><div><h2>Saved invoices ({invoices.length})</h2><span className="muted-small">Invoice fields and agent attribution autosave to the local database.</span></div></div>
        <div className="table-scroll"><table className="tracker-table"><thead><tr><th>PO #</th><th>PDF</th><th>Agent</th><th>Status</th><th>Last saved</th></tr></thead>
          <tbody>{invoices.map((invoice) => <tr key={invoice.pdf_id}><td>{invoice.po_number || "—"}</td><td>{invoice.pdf_filename}</td><td>{invoice.agent_name || "—"}</td><td>{invoice.status}</td><td>{invoice.updated_at}</td></tr>)}
            {!invoices.length && <tr><td colSpan={5} className="muted-small">Saved invoice records will appear here.</td></tr>}</tbody>
        </table></div>
      </section>
    </main>
  );
}
