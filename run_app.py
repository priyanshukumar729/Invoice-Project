"""Launcher for the Corrigo Invoice Automation web app (backend + frontend)."""
import os

from app import app
from waitress import serve

if __name__ == "__main__":
    serve(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8000")), threads=8)
