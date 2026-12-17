"""Launcher for the Corrigo Invoice Automation web app (backend + frontend)."""
import uvicorn

if __name__ == "__main__":
    uvicorn.run("backend.main:app", host="127.0.0.1", port=8000, reload=False)
