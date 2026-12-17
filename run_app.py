"""Launcher for the Corrigo Invoice Automation web app (backend + frontend)."""
import sys
from pathlib import Path

import uvicorn

ROOT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT_DIR / "Invoice-backend"))

if __name__ == "__main__":
    uvicorn.run("backend.main:app", host="127.0.0.1", port=8000, reload=False)
