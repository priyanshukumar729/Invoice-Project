"""MySQL persistence for invoice history, uploads, and PO audit history."""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

ROOT_DIR = Path(__file__).resolve().parents[2]
DB_PATH = ROOT_DIR / "Invoice-database" / "invoice_history.sqlite3"


def _load_env() -> None:
    env_path = ROOT_DIR / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


_load_env()


def connect():
    try:
        import pymysql
    except ImportError as exc:
        raise RuntimeError("PyMySQL is required. Install requirements.txt") from exc
    return pymysql.connect(
        host=os.getenv("MYSQL_HOST", "127.0.0.1"), port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "root"), password=os.getenv("MYSQL_PASSWORD", ""),
        database=os.getenv("MYSQL_DATABASE", "invoice_automation"), charset="utf8mb4",
        autocommit=False, cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=8, read_timeout=30, write_timeout=30,
    )


@contextmanager
def _transaction() -> Iterator[Any]:
    db = connect()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _execute(db, query: str, args=()):
    with db.cursor() as cursor:
        cursor.execute(query.replace("?", "%s"), args)
        return cursor


def initialize() -> None:
    with _transaction() as db:
        for statement in (
            "CREATE TABLE IF NOT EXISTS agents (id BIGINT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(255) NOT NULL UNIQUE, created_at VARCHAR(32) NOT NULL) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4",
            "CREATE TABLE IF NOT EXISTS documents (id BIGINT AUTO_INCREMENT PRIMARY KEY, filename VARCHAR(1024) NOT NULL, kind VARCHAR(16) NOT NULL, content LONGBLOB NOT NULL, uploaded_at VARCHAR(32) NOT NULL, INDEX idx_documents_filename (filename(191)), INDEX idx_documents_kind (kind)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4",
            "CREATE TABLE IF NOT EXISTS invoices (pdf_id VARCHAR(255) PRIMARY KEY, pdf_filename VARCHAR(1024) NOT NULL, po_number VARCHAR(255) NOT NULL DEFAULT '', agent_id BIGINT NULL, agent_name VARCHAR(255) NOT NULL DEFAULT '', status VARCHAR(128) NOT NULL DEFAULT 'Draft', invoice_json LONGTEXT NOT NULL, updated_at VARCHAR(32) NOT NULL, INDEX idx_invoices_po (po_number), CONSTRAINT fk_invoices_agent FOREIGN KEY (agent_id) REFERENCES agents(id) ON DELETE SET NULL) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4",
            "CREATE TABLE IF NOT EXISTS po_open_events (id BIGINT AUTO_INCREMENT PRIMARY KEY, po_number VARCHAR(255) NOT NULL, opened_at VARCHAR(32) NOT NULL, INDEX idx_open_po (po_number)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4",
            "CREATE TABLE IF NOT EXISTS deleted_pos (po_number VARCHAR(255) PRIMARY KEY, deleted_at VARCHAR(32) NOT NULL) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4",
        ):
            _execute(db, statement)
        now = datetime.now().isoformat(timespec="seconds")
        _execute(db, "INSERT IGNORE INTO agents(name, created_at) VALUES (?, ?)", ("Universal Agent", now))
        agent = _execute(db, "SELECT id FROM agents WHERE name = ?", ("Universal Agent",)).fetchone()
        _execute(db, "UPDATE invoices SET agent_id = ?, agent_name = 'Universal Agent' WHERE agent_name <> 'Universal Agent'", (agent["id"],))
        _execute(db, "DELETE FROM agents WHERE name <> 'Universal Agent'")


def save_document(filename: str, kind: str, content: bytes) -> None:
    with _transaction() as db:
        _execute(db, "INSERT INTO documents(filename, kind, content, uploaded_at) VALUES (?, ?, ?, ?)", (filename, kind, content, datetime.now().isoformat(timespec="seconds")))


def save_invoice(pdf_id: str, pdf_filename: str, po_number: str, agent_name: str, payload: dict[str, Any]) -> None:
    now = datetime.now().isoformat(timespec="seconds")
    agent_name = "Universal Agent"
    serialized = json.dumps({**payload, "agent_name": agent_name}, ensure_ascii=False, default=str)
    with _transaction() as db:
        agent = _execute(db, "SELECT id FROM agents WHERE name = ?", (agent_name,)).fetchone()
        _execute(db, "INSERT INTO invoices(pdf_id,pdf_filename,po_number,agent_id,agent_name,invoice_json,updated_at) VALUES(?,?,?,?,?,?,?) ON DUPLICATE KEY UPDATE pdf_filename=VALUES(pdf_filename),po_number=VALUES(po_number),agent_id=VALUES(agent_id),agent_name=VALUES(agent_name),invoice_json=VALUES(invoice_json),updated_at=VALUES(updated_at)", (pdf_id,pdf_filename,po_number,agent["id"] if agent else None,agent_name,serialized,now))


def list_invoices() -> list[dict[str, Any]]:
    with _transaction() as db:
        return list(_execute(db, "SELECT pdf_id,pdf_filename,po_number,agent_name,status,updated_at FROM invoices ORDER BY updated_at DESC").fetchall())


def find_prior_po_invoice(po_number: str, exclude_pdf_id: str = "") -> dict[str, Any] | None:
    if not po_number.strip(): return None
    with _transaction() as db:
        return _execute(db, "SELECT pdf_id,pdf_filename,updated_at FROM invoices WHERE LOWER(TRIM(po_number))=LOWER(?) AND pdf_id<>? ORDER BY updated_at ASC LIMIT 1", (po_number.strip(),exclude_pdf_id)).fetchone()


def find_prior_po_open(po_number: str) -> dict[str, Any] | None:
    if not po_number.strip(): return None
    with _transaction() as db:
        return _execute(db, "SELECT po_number,opened_at FROM po_open_events WHERE LOWER(po_number)=LOWER(?) ORDER BY id ASC LIMIT 1", (po_number.strip(),)).fetchone()


def is_po_deleted(po_number: str) -> bool:
    po = po_number.strip()
    if not po:
        return False
    with _transaction() as db:
        row = _execute(
            db,
            "SELECT 1 FROM deleted_pos WHERE LOWER(TRIM(po_number))=LOWER(?) LIMIT 1",
            (po,),
        ).fetchone()
    return row is not None


def record_po_opened(po_number: str) -> None:
    po=po_number.strip()
    if not po: return
    with _transaction() as db:
        _execute(db,"DELETE FROM deleted_pos WHERE LOWER(po_number)=LOWER(?)",(po,))
        _execute(db,"INSERT INTO po_open_events(po_number,opened_at) VALUES(?,?)",(po,datetime.now().isoformat(timespec="seconds")))


def list_admin_pos() -> list[dict[str, Any]]:
    with _transaction() as db:
        invoices=_execute(db,"SELECT po_number,MAX(updated_at) last_seen,COUNT(*) invoice_count FROM invoices WHERE TRIM(po_number)<>'' AND LOWER(po_number) NOT IN (SELECT LOWER(po_number) FROM deleted_pos) GROUP BY LOWER(po_number)").fetchall()
        events=_execute(db,"SELECT po_number,MAX(opened_at) last_seen,0 invoice_count FROM po_open_events WHERE TRIM(po_number)<>'' AND LOWER(po_number) NOT IN (SELECT LOWER(po_number) FROM deleted_pos) GROUP BY LOWER(po_number)").fetchall()
    grouped={}
    for row in invoices+events:
        key=row["po_number"].casefold(); item=grouped.get(key)
        if item is None: grouped[key]={"po_number":row["po_number"],"last_seen":row["last_seen"],"invoice_count":row["invoice_count"]}
        else: item["last_seen"]=max(item["last_seen"],row["last_seen"]); item["invoice_count"]+=row["invoice_count"]
    return sorted(grouped.values(),key=lambda x:x["last_seen"],reverse=True)


def list_recently_deleted_pos(limit: int = 10) -> list[dict[str, Any]]:
    with _transaction() as db:
        return list(_execute(db,"SELECT po_number,deleted_at FROM deleted_pos ORDER BY deleted_at DESC LIMIT ?",(max(10,limit),)).fetchall())


def delete_invoices_by_po(po_number: str) -> int:
    po=po_number.strip()
    with _transaction() as db:
        invoices=_execute(db,"SELECT pdf_filename FROM invoices WHERE LOWER(TRIM(po_number))=LOWER(?)",(po,)).fetchall()
        opens=_execute(db,"SELECT COUNT(*) count FROM po_open_events WHERE LOWER(po_number)=LOWER(?)",(po,)).fetchone()["count"]
        if not invoices and not opens: return 0
        _execute(db,"INSERT INTO deleted_pos(po_number,deleted_at) VALUES(?,?) ON DUPLICATE KEY UPDATE deleted_at=VALUES(deleted_at)",(po,datetime.now().isoformat(timespec="seconds")))
        _execute(db,"DELETE FROM po_open_events WHERE LOWER(po_number)=LOWER(?)",(po,))
        for row in invoices:
            _execute(db,"DELETE FROM documents WHERE kind='pdf' AND filename=?",(row["pdf_filename"],))
        cur=_execute(db,"DELETE FROM invoices WHERE LOWER(TRIM(po_number))=LOWER(?)",(po,))
        return max(cur.rowcount,int(opens))


def get_invoice(pdf_id: str) -> dict[str, Any] | None:
    with _transaction() as db:
        row=_execute(db,"SELECT invoice_json FROM invoices WHERE pdf_id=?",(pdf_id,)).fetchone()
    return json.loads(row["invoice_json"]) if row else None


def set_invoice_status(pdf_id: str, status: str) -> None:
    with _transaction() as db:
        _execute(db,"UPDATE invoices SET status=?,updated_at=? WHERE pdf_id=?",(status,datetime.now().isoformat(timespec="seconds"),pdf_id))


def migrate_from_sqlite() -> dict[str, int]:
    """Copy historical SQLite rows in one transaction; source is never modified."""
    if not DB_PATH.exists(): return {"agents":0,"documents":0,"invoices":0,"po_open_events":0,"deleted_pos":0}
    source=sqlite3.connect(DB_PATH); source.row_factory=sqlite3.Row
    counts={}
    try:
        with _transaction() as target:
            for table,columns in {
                "agents":"id,name,created_at", "documents":"id,filename,kind,content,uploaded_at",
                "invoices":"pdf_id,pdf_filename,po_number,agent_id,agent_name,status,invoice_json,updated_at",
                "po_open_events":"id,po_number,opened_at", "deleted_pos":"po_number,deleted_at",
            }.items():
                rows=source.execute(f"SELECT {columns} FROM {table}").fetchall()
                counts[table]=len(rows)
                cols=columns.split(",")
                marks=",".join(["%s"]*len(cols))
                # Preserve source agent IDs because invoices reference agent_id.
                updates=",".join(f"{c}=VALUES({c})" for c in cols if c not in (("pdf_id", "po_number") if table == "agents" else ("id", "pdf_id", "po_number")))
                sql=f"INSERT INTO {table}({columns}) VALUES({marks}) ON DUPLICATE KEY UPDATE {updates}" if updates else f"INSERT IGNORE INTO {table}({columns}) VALUES({marks})"
                for row in rows:
                    _execute(target,sql,tuple(row[c] for c in cols))
            _execute(target,"ALTER TABLE agents AUTO_INCREMENT=1")
            _execute(target,"ALTER TABLE documents AUTO_INCREMENT=1")
            _execute(target,"ALTER TABLE po_open_events AUTO_INCREMENT=1")
    finally: source.close()
    return counts


initialize()
