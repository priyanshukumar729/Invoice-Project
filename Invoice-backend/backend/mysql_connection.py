"""Optional MySQL connectivity check, configured through environment variables.

SQLite remains the application's current persistence layer. This module lets an
operator configure and verify MySQL before a schema migration is selected.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any


def _load_project_env() -> None:
    env_file = Path(__file__).resolve().parents[2] / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


_load_project_env()


def mysql_configured() -> bool:
    return bool(os.getenv("MYSQL_HOST") and os.getenv("MYSQL_DATABASE") and os.getenv("MYSQL_USER"))


def check_mysql() -> dict[str, Any]:
    if not mysql_configured():
        return {"configured": False, "connected": False, "message": "Set MYSQL_HOST, MYSQL_DATABASE, MYSQL_USER, and MYSQL_PASSWORD to configure MySQL."}

    try:
        import pymysql
    except ImportError:
        return {"configured": True, "connected": False, "message": "Install backend dependencies including PyMySQL to enable MySQL connectivity."}

    try:
        connection = pymysql.connect(
            host=os.environ["MYSQL_HOST"],
            port=int(os.getenv("MYSQL_PORT", "3306")),
            user=os.environ["MYSQL_USER"],
            password=os.getenv("MYSQL_PASSWORD", ""),
            database=os.environ["MYSQL_DATABASE"],
            connect_timeout=5,
            read_timeout=5,
            write_timeout=5,
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
        )
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT VERSION() AS version, DATABASE() AS database_name")
                result = cursor.fetchone()
            return {"configured": True, "connected": True, "server_version": result["version"], "database": result["database_name"]}
        finally:
            connection.close()
    except Exception as exc:
        # Do not expose credentials or the full DSN in the API response.
        return {"configured": True, "connected": False, "message": f"MySQL connection failed: {type(exc).__name__}: {exc}"}
