# Corrigo Invoice Automation Template

Full-stack **FastAPI + PyMuPDF + OpenPyXL + React.js (Vite)** application for automating the Corrigo invoice workflow:

- **PDF Upload & PO Lookup**: Agents upload PDFs in the app, then search by PO to open the matching invoice. No developer-managed PDF folder is required; the source PDF viewer is optional.
- **Automated Extraction & Source Highlighting**: Uses PyMuPDF to extract invoice metadata, labor entries, material entries, charges, tax, and total with confidence scores and bounding boxes highlighted on the optional PDF viewer.
- **ALB CSV/Excel Upload & Reconciliation**: Upload a `.csv` or `.xlsx` file with PO and `Repair Category` columns. Rows merge by PO into `Invoice-database/alb_tracker.xlsx`; matching PO rows update while unmatched rows are preserved.
- Supports ALB CSV headers such as `PO #`, `JOB #`, `INVOICE #`, and `AMOUNT`; Repair Category values including `PM`, `REPLACED`, and `REPAIRED` are preserved.
- **Persistent Uploads**: Agents upload PDFs and Excel workbooks in the app. Files are archived under `Invoice-database/uploads/` and their bytes are stored in MySQL.
- **MySQL Invoice History**: Uploaded source files and the full invoice form state are saved in MySQL; invoice edits autosave and drafts can be reopened by PO.
- **Universal Agent**: All users share one `Universal Agent` identity; no per-agent setup is required.
- **PO Data Deletion**: Open `/admin` (Delete Data), enter a PO number, and click Delete to remove its saved invoice history, lookup history, and linked PDF copy from MySQL. The original upload files and Excel tracker remain unchanged. A PO opened again after deletion is recorded again.
- **Admin Refresh**: Refreshing `/admin` redirects to the main invoice page. Open Delete Data from the app navigation when needed.
- **12 SOP Validation Rules & Auto-Corrections**: Enforces hard blocks, confirmation prompts, and automatic fixes (`Technician Count = 1`, `Refrigerant = NO`, preserving `Work Description` on `Create`).
- **Controlled Corrigo Pre-Fill, Dual Upload & Excel Audit Logging**: Prepares the Corrigo payload, handles simulated dual-location PDF uploads (`Invoicing` & `Service Chat`) with retries, and writes SOP statuses, invoice links, agent name, and timestamps back to Excel.

## Quick Start

```powershell
python -m pip install -r requirements.txt
python app.py
```

`python run_app.py` starts the same server.

### Hostinger, same PM2 service as HRMS python-backend

The VPS already uses port 5000 for the HRMS Python API and port 8000 for the HRMS Node API. This app listens on `PORT` from `.env`. Set `PORT=8010` on that server.

```bash
ssh root@72.62.197.92
cd /root
git clone <this-repo-url> invoice-checker
cd invoice-checker
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cd Invoice-frontend && npm install && npm run build && cd ..
cp .env.example .env
# edit .env: PORT=8010 and the MySQL user, password, and database
mysql -e "CREATE DATABASE IF NOT EXISTS invoice_automation CHARACTER SET utf8mb4;"
pm2 start /root/invoice-checker/venv/bin/python --name invoice-backend --cwd /root/invoice-checker -- app.py
pm2 save
pm2 logs invoice-backend --lines 50
```

After a later pull: `pip install -r requirements.txt` only if requirements changed, `npm run build` if the page changed, then `pm2 restart invoice-backend`. Point Nginx at `http://127.0.0.1:8010`.

Open `http://127.0.0.1:8000` in your browser (serves the built React app from `Invoice-frontend/dist/`).
Open Delete Data from the app navigation to delete saved invoice history by PO.

### MySQL storage

Invoice history, uploaded document bytes, and PO audit history are stored in the
configured MySQL database. The first migration copied the existing SQLite data;
the SQLite file remains as a backup at `Invoice-database/invoice_history.sqlite3`.
Keep the XAMPP MySQL service running before starting the app.

1. `.env` contains the local XAMPP settings. Keep it private; it is ignored by Git.
2. Install the Python packages with `python -m pip install -r requirements.txt`.
3. Run `python app.py` and open `http://127.0.0.1:8000/api/admin/mysql` to verify connectivity.
4. Use phpMyAdmin at `http://localhost/phpmyadmin/` and select `invoice_automation` to inspect or repair records.

The app creates its required tables when it starts. SQLite is retained as a
rollback copy and is no longer used for live invoice storage.

### Frontend Development (React + Vite)

```powershell
cd Invoice-frontend
cmd /c "npm install"
cmd /c "npm run build"   # rebuilds Invoice-frontend/dist/ for FastAPI
cmd /c "npm run dev"     # optional Vite hot-reload dev server on :5173 proxied to :8000
```

## Run Tests

```powershell
python -m unittest discover -s tests -v
```
