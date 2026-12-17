import React, { useEffect, useState } from "react";
import { fetchJson } from "../utils/invoiceHelpers";

export default function TopBar({ activeTab, onSwitchTab, agentName, onAgentNameChange }) {
  const [agents, setAgents] = useState([]);
  useEffect(() => {
    const load = () => fetchJson("/api/admin/agents").then((data) => {
      const nextAgents = data.agents || [];
      setAgents(nextAgents);
      if (nextAgents.length && !nextAgents.some((agent) => agent.name === agentName)) {
        onAgentNameChange(nextAgents[0].name);
      }
    }).catch(() => {});
    load();
    window.addEventListener("agents-updated", load);
    return () => window.removeEventListener("agents-updated", load);
  }, [agentName, onAgentNameChange]);
  return (
    <header className="topbar">
      <div className="topbar-left">
        <div className="logo-badge">CI</div>
        <div>
          <h1>Corrigo Invoice Automation</h1>
        </div>
      </div>

      <div className="topbar-right">
        <div className="tab-switch">
          <button
            type="button"
            className={`tab-btn ${activeTab === "workspace" ? "active" : ""}`}
            onClick={() => onSwitchTab("workspace")}
          >
            Corrigo Invoice Form
          </button>
          <button
            type="button"
            className={`tab-btn ${activeTab === "tracker" ? "active" : ""}`}
            onClick={() => onSwitchTab("tracker")}
          >
            ALB Excel Tracker
          </button>
          <button type="button" className={`tab-btn ${activeTab === "admin" ? "active" : ""}`} onClick={() => onSwitchTab("admin")}>
            Admin
          </button>
        </div>

        <label className="agent-select">Agent
          <select value={agentName} onChange={(e) => onAgentNameChange(e.target.value)}>
            {!agents.some((agent) => agent.name === agentName) && <option value={agentName}>{agentName}</option>}
            {agents.map((agent) => <option key={agent.id} value={agent.name}>{agent.name}</option>)}
          </select>
        </label>

        <a className="btn btn-secondary" href="/api/excel/download" download>
          Download Excel
        </a>
      </div>
    </header>
  );
}
