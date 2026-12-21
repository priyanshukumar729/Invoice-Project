# System design

## System ke mukhya hissa

| Hissa | Kaam | Code/data |
|---|---|---|
| Web UI | Invoice upload/lookup, form review, validation display, PDF view, tracker aur admin controls | `Invoice-frontend/src/` |
| API/application | HTTP routes, workflow orchestration, frontend serve karna | `Invoice-backend/backend/main.py` |
| Launcher | Backend package load karke Waitress server start karna | `app.py` |
| PDF service | Invoice text/fields/line items nikalna, confidence aur PDF coordinates dena, page image render karna | `pdf_extractor.py` |
| Validation service | SOP blocks/warnings, confirmation aur automatic correction; Corrigo payload banana | `validator.py`, `models.py` |
| Excel service | ALB CSV/XLSX import/merge, header-based PO and Repair Category matching, audit updates | `excel_service.py` |
| MySQL persistence | Documents, drafts/invoices, statuses, agents aur PO-open/deletion history | `database.py` |
| Transfer adapter | Corrigo-shaped result aur upload retries simulate karna | `corrigo_service.py` |

## Runtime architecture

```mermaid
flowchart LR
    Browser[Agent browser<br/>React + Vite build] -->|HTTP / JSON| Launcher[app.py<br/>Waitress + ASGI middleware]
    Launcher --> API[FastAPI<br/>main.py]
    API --> PDF[PDF extractor<br/>PyMuPDF]
    API --> Validator[SOP validator<br/>payload builder]
    API --> Excel[Excel service<br/>OpenPyXL]
    API --> Transfer[Corrigo adapter<br/>simulated]
    API --> DB[(MySQL<br/>invoices + document bytes)]
    API --> Disk[(Invoice-database<br/>uploads + ALB workbook)]
    Excel <--> Tracker[alb_tracker.xlsx]
    PDF --> Viewer[PDF page images<br/>and source highlights]
    Viewer --> Browser
```

`app.py` dynamically loads `Invoice-backend/backend/main.py` as package `backend`, wraps its ASGI app with `a2wsgi`, and passes it to Waitress. This lets the project run from its root folder while backend imports remain package-relative. The FastAPI app serves `Invoice-frontend/dist/` when a built index is present; otherwise it serves `Invoice-frontend/`.

## Invoice lifecycle

1. Agent uploads PDF and optionally an ALB `.csv`/`.xlsx` file, or starts with PO lookup. A deleted PO returns `Not found` before duplicate checks, clears the duplicate badge, and keeps the invoice panel closed. A new PDF upload clears the deletion marker. Otherwise, if that PO was opened earlier, a single `Duplicate` badge appears beside PO search; it does not block opening the invoice and is not repeated inside the invoice details panel.
2. Upload route writes source files into `Invoice-database/uploads/` and stores document bytes in MySQL. PDF extraction returns invoice fields, line items, confidence, warnings, and source bounding boxes.
3. Backend looks for the PO in `alb_tracker.xlsx`; frontend shows extracted data and allows edits. If multiple uploaded PDFs match the PO, lookup opens the newest PDF first; it restores a draft only for that PDF's `pdf_id`, so an older same-PO invoice draft does not replace new PDF data. An uploaded ALB file contributes only the `PO Number` and `Repair Category` columns; the import finds them by first-row header names and ignores their column letters/order. Other uploaded columns are ignored, while other existing tracker columns remain untouched. The Repair Category is read from the same PO row, including values such as `PM`, `Replaced`, or `Repair`. When a saved invoice draft exists, the current workbook row takes priority over the older Excel record stored in the draft. PDF page endpoint renders a page image for visual review/highlights.
4. Frontend autosaves form state to MySQL. Validation can also be requested independently for an immediate report.
5. On submit, backend validates again. If allowed, it creates a Corrigo payload and calls the transfer adapter. The adapter reports simulated uploads to `Invoicing` and `Service Chat` with up to three attempts per target. Certain portal states skip the upload path.
6. Backend stores invoice/status in MySQL and writes status, invoice/link and audit summary into the ALB workbook.

Detailed sequence diagram: [Invoice workflow](diagrams/invoice_workflow.md).

## Data ownership and persistence

| Data | Primary location | Notes |
|---|---|---|
| Invoice tracker rows and submission audit | `Invoice-database/alb_tracker.xlsx` | Updated by `excel_service.py`. Uploaded ALB files are archived under `uploads/excel/`. |
| Uploaded PDF/Excel bytes | MySQL `documents` table | Local copies are also placed under `Invoice-database/uploads/`. |
| Drafts, invoice result and status | MySQL `invoices` table | Invoice form state is JSON. |
| PO opened history and deletion markers | MySQL `po_open_events`, `deleted_pos` | Deleted PO marker blocks lookup until a new PDF upload clears it. |
| Previous SQLite data | `Invoice-database/invoice_history.sqlite3` | Kept as migration/backup; current live persistence calls MySQL. |

MySQL settings come from `.env` (with local defaults in code). The root `.env` is Git-ignored. Startup initializes tables while importing the database module. Connection timeouts are 8 seconds to connect and 30 seconds for read/write.

## API entry points

Routes are implemented in `Invoice-backend/backend/main.py`.

| Method | Route | Role in workflow |
|---|---|---|
| `GET` | `/api/health` | Service/data-path status. |
| `GET` | `/api/admin/mysql` | MySQL connectivity check. |
| `GET` | `/api/lookup?po_number=...` | Look up PO, tracker row, and uploaded invoices. |
| `POST` | `/api/upload-pdf` | Save and extract a PDF. |
| `POST` | `/api/upload-excel` | Save and merge ALB data. |
| `GET` | `/api/excel/records`, `/api/excel/download` | Read or download tracker. |
| `POST` | `/api/invoices/autosave` | Save draft changes. |
| `POST` | `/api/validate` | Return validation report and prepared payload. |
| `POST` | `/api/submit` | Save submission outcome and update workbook. |
| `POST` | `/api/retry-upload` | Retry a transfer target (simulated). |
| `GET` | `/api/pdfs/{pdf_id}/page/{page_num}` | Render PDF page for preview. |
| `GET` | `/api/admin/invoices` | List invoice/admin records. |
| `POST` or `DELETE` | `/api/admin/invoices/delete` | Delete saved PO history. |
| `POST` | `/api/admin/invoices/delete-bulk` | Bulk delete saved PO history. |

Other discovery routes in `main.py` include `/api/alb-pdfs` and `/api/uploaded-pdfs`.

## Validation and result behavior

Validation results use four severities: `block`, `warning`, `auto_corrected`, and `info`. A block prevents the regular submit path. Warnings may require agent confirmation. The validator also compares line totals and invoice total with available PDF, ALB and Corrigo values. See `validator.py` for exact rules; this guide avoids duplicating mutable rule-by-rule logic.

Some fixed behavior in the current models/validator includes Technician Count defaulting to `1`, Refrigerant defaulting to `NO`, and keeping an existing work description for a `Create` action when extraction did not find one. Always check current code before relying on a rule in production.

The transfer adapter is deliberately not a live portal client. A simulated success means the local adapter returned success; it does not prove Corrigo received an invoice.

## Developer change map

| Change | Start with |
|---|---|
| Add/change an API route | `main.py`, `models.py`, then the frontend API caller |
| Change extracted invoice values | `pdf_extractor.py`, `models.py`, extraction UI |
| Change SOP logic | `validator.py`, validation models/UI |
| Change workbook columns or merge rules | `excel_service.py`, tracker UI |
| Change MySQL schema or deletion | `database.py`, the calling API route, admin UI |
| Change Corrigo handling | `corrigo_service.py`, request/response models and submit UI |
| Change server startup or port | `app.py`, `.env.example`, root README deployment section |

## Quick troubleshooting

- **Server exits while starting:** check that Python dependencies are installed, MySQL is running, and `.env` points to the right host/database. Table initialization runs during backend import, so an unavailable database can stop startup after the connection timeout.
- **`/api/health` responds but MySQL check fails:** check `MYSQL_HOST`, `MYSQL_PORT`, database name, user/password, and MySQL network access. The connectivity route is `/api/admin/mysql`.
- **PO lookup returns no invoice:** confirm the PO value in the uploaded PDF or ALB workbook. The lookup path uses files uploaded through the app and the ALB tracker; it does not treat arbitrary files elsewhere as uploaded invoices.
- **A deleted PO returns not found:** this is expected. Search does not clear the deletion marker; uploading a new PDF for that PO starts a new record.
- **Frontend changes do not show in the main app:** rebuild with `npm run build` and confirm `Invoice-frontend/dist/index.html` exists. In development, use the Vite server on port 5173.
- **Transfer says success:** remember this is a simulated adapter result. Complete/check the real Corrigo operation through the approved operational process.

## Small glossary

- **PO:** Purchase Order number used to find the invoice and ALB row.
- **ALB tracker:** The workbook at `Invoice-database/alb_tracker.xlsx` that carries PO rows and audit fields.
- **Extraction confidence:** The extractor's estimate for a field; low-confidence values should be checked against the source PDF.
- **Bounding box:** PDF page coordinates used to point the viewer to the source text for a field.
- **Corrigo payload:** Structured invoice values prepared by validation for a Corrigo-shaped workflow.
- **SOP:** Standard Operating Procedure rules represented by the validator.

## ALB Repair Category lookup

The user opens or uploads an invoice; `main.py` obtains its PO and calls `find_excel_record_by_po()`. `excel_service.py` reads the first-row headers, finds the PO and Repair Category columns by name, then returns the category from the matching PO row. The column letters/order are irrelevant. For uploaded sheets, only those two fields are merged; other upload columns are ignored and other existing tracker columns remain unchanged. Values such as `PM`, `Replaced`, or `Repair` (including workbook spellings such as `REPLACED`/`REPAIRED`) are read from the workbook and preserved as supplied. `App.jsx` uses the current lookup response's Excel row before an older row stored in a saved draft, so opening the invoice shows the current category for that PO.
