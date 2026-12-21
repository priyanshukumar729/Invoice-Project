# Corrigo Invoice Automation - Developer Guide

This guide helps developers understand the project's purpose, system design, invoice workflow, important files, and development history. The diagrams use Mermaid and render in GitHub and Mermaid-compatible viewers.

**Designed PDF handoff:** [Invoice Automation Developer Guide](Invoice_Automation_Developer_Guide.pdf)

## How to read this guide

1. Read [System Design](SYSTEM_DESIGN.md) for the architecture and application components.
2. Review the [Architecture diagram](diagrams/architecture.md).
3. Follow the [Invoice workflow diagram](diagrams/invoice_workflow.md) alongside the request flow.
4. Read the [Project timeline](PROJECT_HISTORY.md) for major changes to date.
5. Use the setup instructions below and the root [README](../README.md) for deployment.

## What the project does

The app reads invoice PDFs, extracts fields and line items, matches purchase orders (POs) against the ALB Excel tracker, lets an agent review and edit the result, runs SOP validation, and records the outcome in MySQL and the tracker. **Important:** the Corrigo transfer adapter is simulated; it does not sign in to or upload data to a live Corrigo portal.

When a PO has been opened before, a single `Duplicate` badge appears beside the PO search. It does not block opening the invoice, and no duplicate text is added inside the invoice details. If several uploaded PDFs match that PO, lookup opens the newest PDF first and restores only the draft saved for that PDF, not an older same-PO invoice draft.

## Local setup

Requirements: Python, Node.js/npm, and a reachable MySQL server.

1. From the project root, install the backend packages:

   ```powershell
   python -m pip install -r requirements.txt
   ```

2. Copy `.env.example` to `.env`. Set `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_DATABASE`, `MYSQL_USER`, and `MYSQL_PASSWORD`. The root `.env` is Git-ignored; do not share or commit credentials.
3. Start MySQL, then run the app from the project root:

   ```powershell
   python app.py
   ```

4. Open the address printed in the terminal. The default is `http://127.0.0.1:8000`. Check `/api/health` and `/api/admin/mysql` when diagnosing service or database connectivity.

The backend creates MySQL tables during import. A failed MySQL connection times out after 8 seconds. If `Invoice-frontend/dist/index.html` exists, the backend serves the built frontend; otherwise it serves the frontend source directory.

For frontend hot reload, open another terminal:

```powershell
Set-Location Invoice-frontend
npm install
npm run dev
```

Vite runs on port `5173` and proxies `/api` to `http://127.0.0.1:8000` by default. Change the target with `API_PROXY_TARGET`. Build the static frontend with `npm run build`.

## Where to start for common changes

- API and request orchestration: `Invoice-backend/backend/main.py`
- Request and response models: `Invoice-backend/backend/models.py`
- PDF parsing and rendering: `Invoice-backend/backend/pdf_extractor.py`
- SOP validation and Corrigo payload: `Invoice-backend/backend/validator.py`
- ALB workbook import, PO matching, and audit updates: `Invoice-backend/backend/excel_service.py`
- MySQL persistence and schema: `Invoice-backend/backend/database.py`
- Corrigo transfer and retry simulation: `Invoice-backend/backend/corrigo_service.py`
- Main React workflow: `Invoice-frontend/src/App.jsx`
- Reusable UI components: `Invoice-frontend/src/components/`
- Python process launcher: root `app.py`

When changing an API request or response, update the backend model/route and the frontend caller.

### Excel column matching

When an invoice opens, the app looks up its PO in the ALB tracker and reads the Repair Category value from that same row. Values such as `PM`, `Replaced`, or `Repair` (including workbook spellings such as `REPLACED` or `REPAIRED`) come from the workbook; they are not hardcoded. An uploaded ALB file contributes only the PO Number and Repair Category columns. The app finds both by their header names in the first row, regardless of their physical position; Repair Category can be before or after PO Number. Other columns in the uploaded file are ignored during the import merge, while other columns already in the tracker are left untouched. If the required PO header is missing from the existing tracker, the app reports an error instead of silently treating column A as PO. When a saved invoice draft exists, the current workbook row takes priority over the draft's older Excel record.

## Latest pulled launcher changes

Recent upstream commits made `app.py` compatible with the PM2 Python process pattern, load the backend package from its current folder, print the local URL at startup, and add MySQL connection timeouts. The local default port is `8000`; the Hostinger/PM2 setup in the root README uses `PORT=8010`.

## Data locations

- `Invoice-database/alb_tracker.xlsx`: ALB PO rows and submission audit.
- `Invoice-database/uploads/`: local archive of PDFs and Excel files uploaded through the app.
- MySQL: uploaded document bytes, invoice drafts/status/history, and PO-open history.
- `Invoice-database/invoice_history.sqlite3`: retained migration/backup data; not the live invoice store.

After a PO is deleted, its `deleted_pos` marker makes PO lookup return `Not found`; the duplicate badge is cleared and the invoice panel stays closed. Uploading a new PDF for that PO clears the marker and starts a fresh lookup.

Before changing PO deletion or upload retention, review the relevant save/delete functions in `database.py` and the calling route in `main.py`.

## Keeping the guide current

Some parts of this project are likely to change repeatedly. Keep the related guide pages in sync:

- New or changed API route: update the API map in `SYSTEM_DESIGN.md` and the API page in the PDF.
- Invoice steps or screens change: update `SYSTEM_DESIGN.md` and `diagrams/invoice_workflow.md`, then rebuild the PDF.
- A service, storage location, or file path changes: update `SYSTEM_DESIGN.md` and `diagrams/architecture.md`.
- A major feature or project milestone is added: update `PROJECT_HISTORY.md`.
- Setup steps, Python/npm requirements, ports, or deployment commands change: keep this guide and the root `README.md` aligned.

The Markdown files are the editable source. After updating them, run this command from the project root to regenerate the PDF:

```powershell
python ".\Developer Guide\build_pdf.py"
```

**Do not edit the PDF directly; the next build will replace it.** The source of truth for API behavior is `Invoice-backend/backend/main.py`, for data rules it is the relevant backend service, and for UI behavior it is `Invoice-frontend/src/`.
