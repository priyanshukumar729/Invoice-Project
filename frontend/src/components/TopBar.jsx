import React from "react";

export default function TopBar({ activeTab, onSwitchTab }) {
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
            Delete Data
          </button>
        </div>

        <a className="btn btn-secondary" href="/api/excel/download" download>
          Download Excel
        </a>
      </div>
    </header>
  );
}
