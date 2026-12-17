# Corrigo Invoice Automation Template

Full-stack **FastAPI + PyMuPDF + OpenPyXL + React.js (Vite)** application for automating the Corrigo invoice workflow:

- **PDF Upload & ALB Folder Lookup**: Upload multiple PDFs, then search by PO to open a matching invoice. Previously uploaded PDFs remain archived; the source PDF viewer is optional.
- **Automated Extraction & Source Highlighting**: Uses PyMuPDF to extract invoice metadata, labor entries, material entries, charges, tax, and total with confidence scores and bounding boxes highlighted on the optional PDF viewer.
- **ALB CSV/Excel Upload & Reconciliation**: Upload a `.csv` or `.xlsx` file with PO and `Repair Category` columns. Rows merge by PO into `data/alb_tracker.xlsx`; matching PO rows update while unmatched rows are preserved.
- Supports ALB CSV headers such as `PO #`, `JOB #`, `INVOICE #`, and `AMOUNT`; Repair Category values including `PM`, `REPLACED`, and `REPAIRED` are preserved.
- **Persistent Local Uploads**: Uploaded PDFs and original Excel workbooks remain stored under `data/uploads/` and in the SQLite archive.
- **SQLite Invoice History**: Uploaded PDF/Excel source files and the full invoice form state are saved in `data/invoice_history.sqlite3`; invoice edits autosave and drafts can be reopened by PO.
- **PO Data Deletion**: Open `/admin` (Delete Data), enter a PO and click Delete to immediately remove its saved invoice history and matching PDF archive from SQLite. Original files and the Excel tracker remain unchanged.
- **12 SOP Validation Rules & Auto-Corrections**: Enforces hard blocks, confirmation prompts, and automatic fixes (`Technician Count = 1`, `Refrigerant = NO`, preserving `Work Description` on `Create`).
- **Controlled Corrigo Pre-Fill, Dual Upload & Excel Audit Logging**: Prepares the Corrigo payload, handles simulated dual-location PDF uploads (`Invoicing` & `Service Chat`) with retries, and writes SOP statuses, invoice links, agent name, and timestamps back to Excel.

## Quick Start

```powershell
python run_app.py
```

Open `http://127.0.0.1:8000` in your browser (serves the built React app from `frontend/dist/`).
Open `http://127.0.0.1:8000/admin` to delete saved invoice history by PO.

### Frontend Development (React + Vite)

```powershell
cd frontend
cmd /c "npm install"
cmd /c "npm run build"   # rebuilds frontend/dist/ for FastAPI
cmd /c "npm run dev"     # optional Vite hot-reload dev server on :5173 proxied to :8000
```

## Run Tests

```powershell
python -m unittest discover -s tests -v
```
