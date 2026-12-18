"""Process entry for the invoice app.

PM2 starts it the same way as the HRMS python-backend app:
    pm2 start venv/bin/python --name invoice-backend --cwd <this folder> -- app.py
"""
import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT_DIR / "Invoice-backend"))

from a2wsgi import ASGIMiddleware
from backend.main import app as asgi_app

app = ASGIMiddleware(asgi_app)

if __name__ == "__main__":
    from waitress import serve

    # .env is loaded by the backend import above. On the Hostinger VPS set PORT=8010.
    # Port 5000 is the HRMS Python API and port 8000 is the HRMS Node API.
    serve(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8000")), threads=8)
