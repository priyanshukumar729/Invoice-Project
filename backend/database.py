"""Durable SQLite storage for uploaded documents, invoice drafts, and agent names."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

ROOT_DIR = Path(__file__).resolve().parent.parent
DB_PATH = ROOT_DIR / "data" / "invoice_history.sqlite3"


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


@contextmanager
def _transaction() -> Iterator[sqlite3.Connection]:
    db = connect()
    try:
        with db:
            yield db
    finally:
        db.close()


def initialize() -> None:
    with _transaction() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS agents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL COLLATE NOCASE UNIQUE,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            kind TEXT NOT NULL CHECK(kind IN ('pdf', 'excel')),
            content BLOB NOT NULL,
            uploaded_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS invoices (
            pdf_id TEXT PRIMARY KEY,
            pdf_filename TEXT NOT NULL,
            po_number TEXT NOT NULL DEFAULT '',
            agent_id INTEGER REFERENCES agents(id) ON DELETE SET NULL,
            agent_name TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'Draft',
            invoice_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """)
        db.execute(
            "INSERT OR IGNORE INTO agents(name, created_at) VALUES (?, ?)",
            ("Universal Agent", datetime.now().isoformat(timespec="seconds")),
        )
        universal_id = db.execute("SELECT id FROM agents WHERE name = 'Universal Agent'").fetchone()["id"]
        db.execute("UPDATE invoices SET agent_id = ?, agent_name = 'Universal Agent' WHERE agent_name <> 'Universal Agent'", (universal_id,))
        db.execute("DELETE FROM agents WHERE name <> 'Universal Agent'")


def save_document(filename: str, kind: str, content: bytes) -> None:
    with _transaction() as db:
        db.execute(
            "INSERT INTO documents(filename, kind, content, uploaded_at) VALUES (?, ?, ?, ?)",
            (filename, kind, sqlite3.Binary(content), datetime.now().isoformat(timespec="seconds")),
        )


def save_invoice(pdf_id: str, pdf_filename: str, po_number: str, agent_name: str, payload: dict[str, Any]) -> None:
    now = datetime.now().isoformat(timespec="seconds")
    agent_name = "Universal Agent"
    payload = {**payload, "agent_name": agent_name}
    serialized = json.dumps(payload, ensure_ascii=False, default=str)
    with _transaction() as db:
        agent = db.execute("SELECT id FROM agents WHERE name = ? COLLATE NOCASE", (agent_name,)).fetchone()
        db.execute("""
            INSERT INTO invoices(pdf_id, pdf_filename, po_number, agent_id, agent_name, invoice_json, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(pdf_id) DO UPDATE SET
                pdf_filename=excluded.pdf_filename, po_number=excluded.po_number,
                agent_id=excluded.agent_id, agent_name=excluded.agent_name,
                invoice_json=excluded.invoice_json, updated_at=excluded.updated_at
        """, (pdf_id, pdf_filename, po_number, agent["id"] if agent else None, agent_name, serialized, now))


def list_invoices() -> list[dict[str, Any]]:
    with _transaction() as db:
        return [dict(r) for r in db.execute(
            "SELECT pdf_id, pdf_filename, po_number, agent_name, status, updated_at FROM invoices ORDER BY updated_at DESC"
        )]


def delete_invoices_by_po(po_number: str) -> int:
    with _transaction() as db:
        normalized_po = po_number.strip()
        db.execute(
            """DELETE FROM documents
            WHERE kind = 'pdf' AND filename IN (
                SELECT pdf_filename FROM invoices
                WHERE trim(po_number) = ? COLLATE NOCASE
            )""",
            (normalized_po,),
        )
        cursor = db.execute(
            "DELETE FROM invoices WHERE trim(po_number) = ? COLLATE NOCASE",
            (normalized_po,),
        )
        return cursor.rowcount


def get_invoice(pdf_id: str) -> dict[str, Any] | None:
    with _transaction() as db:
        row = db.execute("SELECT invoice_json FROM invoices WHERE pdf_id = ?", (pdf_id,)).fetchone()
    return json.loads(row["invoice_json"]) if row else None


def set_invoice_status(pdf_id: str, status: str) -> None:
    with _transaction() as db:
        db.execute("UPDATE invoices SET status = ?, updated_at = ? WHERE pdf_id = ?", (status, datetime.now().isoformat(timespec="seconds"), pdf_id))


initialize()
