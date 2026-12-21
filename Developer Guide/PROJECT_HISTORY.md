# Project history

This timeline summarizes repository commits currently present on the pulled `master` branch. Commit titles are used where details are not fully described in the commit message; the checked-in source code is the authority for current behavior.

```mermaid
timeline
    title Project milestones in repository history
    2026-12-17 : Initial project upload — invoice UI, FastAPI backend, PDF extraction, validation, Excel workflow, tests
               : Invoice history and admin features added
               : PO-based history deletion refined; delete confirmation behavior changed
               : Public project overview added
               : Backend, frontend, data and tests reorganized under Invoice-* folders
               : MySQL persistence/connectivity and migration support added
    2026-12-18 : Launcher aligned with PM2 Python service pattern
               : Backend package loading fixed for its folder layout
               : MySQL connection timeouts and startup address output added
```

## Milestone details

### 1. Initial application

The initial repository commit introduced the React/Vite invoice interface, Python API, PDF extraction, SOP validation, ALB Excel operations, Corrigo-shaped transfer adapter, and system tests. The main user flow was already centered on uploading/reviewing invoices and preparing submission data.

### 2. Invoice history and admin tools

Subsequent commits added invoice history and admin views, then refined deletion of saved invoice data by PO. Current backend exposes individual and bulk deletion routes. Check `database.py` and `main.py` before changing exactly which database rows/files are affected.

### 3. Project organization and persistence

The repository was reorganized from generic `backend/`, `frontend/`, and `data/` directories into `Invoice-backend/`, `Invoice-frontend/`, and `Invoice-database/`. MySQL persistence and a connection check were added. SQLite history was retained as migration/backup data. The current runtime code uses MySQL as its live invoice/document store.

### 4. PM2-compatible startup and latest pulled commits

The launcher was changed so the project can run as the same kind of Python process as the existing PM2 service. It explicitly loads the backend package from `Invoice-backend/backend`, wraps the FastAPI app for Waitress, reads `PORT` (default `8000`), and prints the local URL before the server starts. MySQL connect/read/write timeouts were added to bound waits when the database is unavailable.

## Current state at the latest pulled commit

- Start from the repository root with `python app.py`.
- Local default port is `8000`; the documented Hostinger setup uses `8010`.
- MySQL is required for current persistence and is initialized during backend import.
- Frontend source lives in `Invoice-frontend`; a production build is served from `Invoice-frontend/dist/` when present.
- Corrigo transfer behavior remains simulated in `corrigo_service.py`.

## What the timeline does not claim

Commit history records code changes, not a guarantee that a live Corrigo submission or production deployment occurred. It also does not mean historical test results are proof that the latest commit was tested. Check the current code and run the project’s normal review process for changes that affect behavior.

## Latest workspace update after the pulled commits

Excel PO and Repair Category columns are resolved by header names, so their column order does not matter. Upload merge now uses only those two columns and leaves other existing tracker columns alone. The invoice lookup prefers the current ALB workbook row over an older Excel record stored in a saved draft. Category values such as `PM`, `Replaced`, or `Repair` (including workbook spellings such as `REPLACED`/`REPAIRED`) are taken from the matching PO row rather than hardcoded.

The duplicate indicator is a single `Duplicate` badge by PO search; it does not block a lookup or appear inside the invoice panel. When multiple PDFs match one PO, lookup now chooses the newest upload first and restores only that PDF's own saved draft, so an older same-PO invoice does not replace the new PDF's details.

Deleted PO markers are checked before lookup. Searching a deleted PO returns `Not found`, clears the duplicate badge, and opens no invoice. An explicit new PDF upload clears the marker and can start a new record.
