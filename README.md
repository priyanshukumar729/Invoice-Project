# Corrigo Invoice Automation Template

Full-stack **FastAPI + PyMuPDF + OpenPyXL + React.js (Vite)** application for automating the Corrigo invoice workflow:

- **PDF Upload & ALB Folder Lookup**: Upload a batch of multiple PDFs, then search by PO to open the matching invoice directly. A new upload batch replaces the previously uploaded PDFs; the source PDF viewer remains optional.
- **Automated Extraction & Source Highlighting**: Uses PyMuPDF to extract invoice metadata, labor entries, material entries, charges, tax, and total with confidence scores and bounding boxes highlighted on the optional PDF viewer.
- **ALB CSV/Excel Upload & Reconciliation**: Upload a `.csv` or `.xlsx` file with PO and `Repair Category` columns. Rows merge by PO into `data/alb_tracker.xlsx`; matching PO rows update while unmatched rows are preserved.
- Supports ALB CSV headers such as `PO #`, `JOB #`, `INVOICE #`, and `AMOUNT`; Repair Category values including `PM`, `REPLACED`, and `REPAIRED` are preserved.
- **Persistent Local Uploads**: The current uploaded PDF batch and original Excel workbooks are stored under `data/uploads/`.
- **12 SOP Validation Rules & Auto-Corrections**: Enforces hard blocks, confirmation prompts, and automatic fixes (`Technician Count = 1`, `Refrigerant = NO`, preserving `Work Description` on `Create`).
- **Controlled Corrigo Pre-Fill, Dual Upload & Excel Audit Logging**: Prepares the Corrigo payload, handles simulated dual-location PDF uploads (`Invoicing` & `Service Chat`) with retries, and writes SOP statuses, invoice links, agent name, and timestamps back to Excel.

## Quick Start

```powershell
python run_app.py
```

Open `http://127.0.0.1:8000` in your browser (serves the built React app from `frontend/dist/`).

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
