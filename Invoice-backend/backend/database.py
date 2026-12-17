"""Durable SQLite storage for uploaded documents, invoice drafts, and agent names."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

ROOT_DIR = Path(__file__).resolve().parents[2]
DB_PATH = ROOT_DIR / "Invoice-database" / "invoice_history.sqlite3"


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
        CREATE TABLE IF NOT EXISTS po_open_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            po_number TEXT NOT NULL COLLATE NOCASE,
            opened_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS deleted_pos (
            po_number TEXT PRIMARY KEY COLLATE NOCASE,
            deleted_at TEXT NOT NULL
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


def find_prior_po_invoice(po_number: str, exclude_pdf_id: str = "") -> dict[str, Any] | None:
    po = po_number.strip()
    if not po:
        return None
    with _transaction() as db:
        row = db.execute(
            "SELECT pdf_id, pdf_filename, updated_at FROM invoices WHERE trim(po_number) = ? COLLATE NOCASE AND pdf_id <> ? ORDER BY updated_at ASC LIMIT 1",
            (po, exclude_pdf_id),
        ).fetchone()
    return dict(row) if row else None


def find_prior_po_open(po_number: str) -> dict[str, Any] | None:
    po = po_number.strip()
    if not po:
        return None
    with _transaction() as db:
        row = db.execute(
            "SELECT po_number, opened_at FROM po_open_events WHERE po_number = ? COLLATE NOCASE ORDER BY id ASC LIMIT 1",
            (po,),
        ).fetchone()
    return dict(row) if row else None


def record_po_opened(po_number: str) -> None:
    po = po_number.strip()
    if not po:
        return
    with _transaction() as db:
        db.execute("DELETE FROM deleted_pos WHERE po_number = ? COLLATE NOCASE", (po,))
        db.execute("INSERT INTO po_open_events(po_number, opened_at) VALUES (?, ?)",
                   (po, datetime.now().isoformat(timespec="seconds")))


def list_admin_pos() -> list[dict[str, Any]]:
    with _transaction() as db:
        rows = db.execute("""
            SELECT po_number, MAX(updated_at) AS last_seen, COUNT(*) AS invoice_count
            FROM invoices
            WHERE trim(po_number) <> '' AND po_number COLLATE NOCASE NOT IN (SELECT po_number FROM deleted_pos)
            GROUP BY po_number COLLATE NOCASE
            UNION ALL
            SELECT po_number, MAX(opened_at) AS last_seen, 0 AS invoice_count
            FROM po_open_events
            WHERE trim(po_number) <> '' AND po_number COLLATE NOCASE NOT IN (SELECT po_number FROM deleted_pos)
            GROUP BY po_number COLLATE NOCASE
        """).fetchall()
    grouped: dict[str, dict[str, Any]] = {}
    for row in rows:
        key = row["po_number"].casefold()
        item = grouped.get(key)
        if item is None:
            grouped[key] = {"po_number": row["po_number"], "last_seen": row["last_seen"], "invoice_count": row["invoice_count"]}
        else:
            item["last_seen"] = max(item["last_seen"], row["last_seen"])
            item["invoice_count"] += row["invoice_count"]
    return sorted(grouped.values(), key=lambda item: item["last_seen"], reverse=True)


def list_recently_deleted_pos(limit: int = 10) -> list[dict[str, Any]]:
    with _transaction() as db:
        rows = db.execute(
            "SELECT po_number, deleted_at FROM deleted_pos ORDER BY deleted_at DESC LIMIT ?",
            (max(10, limit),),
        ).fetchall()
    return [dict(row) for row in rows]


def delete_invoices_by_po(po_number: str) -> int:
    with _transaction() as db:
        normalized_po = po_number.strip()
        invoice_count = db.execute("SELECT COUNT(*) FROM invoices WHERE trim(po_number) = ? COLLATE NOCASE", (normalized_po,)).fetchone()[0]
        open_count = db.execute("SELECT COUNT(*) FROM po_open_events WHERE po_number = ? COLLATE NOCASE", (normalized_po,)).fetchone()[0]
        if not invoice_count and not open_count:
            return 0
        db.execute("INSERT OR REPLACE INTO deleted_pos(po_number, deleted_at) VALUES (?, ?)",
                   (normalized_po, datetime.now().isoformat(timespec="seconds")))
        db.execute("DELETE FROM po_open_events WHERE po_number = ? COLLATE NOCASE", (normalized_po,))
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
        return max(cursor.rowcount, open_count)


def get_invoice(pdf_id: str) -> dict[str, Any] | None:
    with _transaction() as db:
        row = db.execute("SELECT invoice_json FROM invoices WHERE pdf_id = ?", (pdf_id,)).fetchone()
    return json.loads(row["invoice_json"]) if row else None


def set_invoice_status(pdf_id: str, status: str) -> None:
    with _transaction() as db:
        db.execute("UPDATE invoices SET status = ?, updated_at = ? WHERE pdf_id = ?", (status, datetime.now().isoformat(timespec="seconds"), pdf_id))


initialize()
