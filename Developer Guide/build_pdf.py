"""Build the project handoff PDF from current developer-guide content."""
from __future__ import annotations

from pathlib import Path
import textwrap

import fitz


GUIDE_DIR = Path(__file__).resolve().parent
OUTPUT = GUIDE_DIR / "Invoice_Automation_Developer_Guide.pdf"
PAGE_W, PAGE_H = 842, 595  # A4 landscape, points

NAVY = (0.075, 0.13, 0.22)
INK = (0.12, 0.17, 0.23)
MUTED = (0.36, 0.42, 0.48)
TEAL = (0.02, 0.56, 0.55)
BLUE = (0.20, 0.43, 0.69)
GOLD = (0.90, 0.62, 0.20)
PALE = (0.96, 0.97, 0.98)
PALE_BLUE = (0.91, 0.95, 0.98)
PALE_TEAL = (0.89, 0.96, 0.94)
PALE_GOLD = (0.99, 0.95, 0.87)
WHITE = (1, 1, 1)
LINE = (0.83, 0.87, 0.90)


def text_width(value: str, size: float, bold: bool = False) -> float:
    return fitz.get_text_length(value, fontname="hebo" if bold else "helv", fontsize=size)


def wrap(value: str, width: float, size: float, bold: bool = False) -> list[str]:
    lines: list[str] = []
    for paragraph in value.split("\n"):
        if not paragraph:
            lines.append("")
            continue
        line = ""
        for word in paragraph.split():
            candidate = f"{line} {word}".strip()
            if line and text_width(candidate, size, bold) > width:
                lines.append(line)
                line = word
            else:
                line = candidate
        if line:
            lines.append(line)
    return lines


def write(page: fitz.Page, x: float, y: float, value: str, width: float,
          size: float = 10, color=INK, bold: bool = False,
          leading: float = 1.32) -> float:
    font = "hebo" if bold else "helv"
    lines = wrap(value, width, size, bold)
    for line in lines:
        if line:
            page.insert_text((x, y + size), line, fontname=font, fontsize=size, color=color)
        y += size * leading
    return y


def rounded_box(page: fitz.Page, rect: fitz.Rect, fill=WHITE, stroke=LINE,
                radius: float = 10, border: float = 0.8) -> None:
    # Use plain vector rectangles for compatibility across installed PyMuPDF versions.
    page.draw_rect(rect, color=stroke, fill=fill, width=border)


def card(page: fitz.Page, rect: fitz.Rect, title: str, body: str,
         accent=TEAL, fill=WHITE, title_size=11, body_size=9.3) -> None:
    rounded_box(page, rect, fill=fill)
    page.draw_rect(fitz.Rect(rect.x0, rect.y0, rect.x0 + 4, rect.y1), color=accent, fill=accent)
    write(page, rect.x0 + 15, rect.y0 + 10, title, rect.width - 25, title_size, NAVY, True)
    write(page, rect.x0 + 15, rect.y0 + 31, body, rect.width - 26, body_size, MUTED, leading=1.3)


def arrow(page: fitz.Page, start: tuple[float, float], end: tuple[float, float], color=TEAL) -> None:
    page.draw_line(start, end, color=color, width=1.8, lineCap=1)
    x1, y1 = start
    x2, y2 = end
    if abs(y2 - y1) < abs(x2 - x1):
        direction = 1 if x2 > x1 else -1
        tip = (x2, y2)
        p1 = (x2 - direction * 7, y2 - 4)
        p2 = (x2 - direction * 7, y2 + 4)
    else:
        direction = 1 if y2 > y1 else -1
        tip = (x2, y2)
        p1 = (x2 - 4, y2 - direction * 7)
        p2 = (x2 + 4, y2 - direction * 7)
    page.draw_polyline([p1, tip, p2], color=color, width=1.8)


def page_base(doc: fitz.Document, number: int, section: str, title: str,
              subtitle: str = "") -> fitz.Page:
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    page.draw_rect(page.rect, color=PALE, fill=PALE)
    page.insert_text((40, 27), "INVOICE AUTOMATION  /  DEVELOPER GUIDE", fontname="hebo", fontsize=8, color=TEAL)
    page.draw_line((40, 38), (802, 38), color=LINE, width=0.7)
    page.insert_text((40, 72), title, fontname="hebo", fontsize=23, color=NAVY)
    if subtitle:
        write(page, 42, 83, subtitle, 745, 9.5, MUTED)
    page.draw_line((40, 565), (802, 565), color=LINE, width=0.7)
    page.insert_text((40, 582), section.upper(), fontname="helv", fontsize=8, color=MUTED)
    page.insert_text((780, 582), f"{number:02d}", fontname="hebo", fontsize=8, color=TEAL)
    return page


def cover(doc: fitz.Document) -> None:
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    page.draw_rect(page.rect, color=NAVY, fill=NAVY)
    page.draw_rect(fitz.Rect(0, 0, 13, PAGE_H), color=TEAL, fill=TEAL)
    page.insert_text((56, 62), "PROJECT HANDOFF  /  DEVELOPER EDITION", fontname="hebo", fontsize=10, color=(0.46, 0.84, 0.79))
    write(page, 56, 105, "Corrigo Invoice\nAutomation", 500, 36, WHITE, True, 1.18)
    write(page, 58, 216,
          "A visual guide to how the application is built, how invoice data moves through it, "
          "where information is stored, and how the project has evolved.",
          470, 14, (0.82, 0.87, 0.92), leading=1.5)

    page.insert_text((58, 336), "INSIDE THIS GUIDE", fontname="hebo", fontsize=9, color=(0.46, 0.84, 0.79))
    cover_items = [
        ("01  Architecture and system parts", 58, 362),
        ("02  Invoice workflow and storage", 300, 362),
        ("03  Validation and API map", 58, 394),
        ("04  Project timeline and upkeep", 300, 394),
    ]
    for label, x, y in cover_items:
        page.insert_text((x, y), label, fontname="helv", fontsize=9.5, color=(0.82, 0.87, 0.92))

    rounded_box(page, fitz.Rect(565, 73, 790, 300), fill=(0.11, 0.19, 0.29), stroke=(0.22, 0.32, 0.42), radius=14)
    facts = [
        ("WEB UI", "React + Vite"),
        ("API", "FastAPI + Waitress"),
        ("LIVE STORAGE", "MySQL + ALB workbook"),
        ("TRANSFER", "Corrigo adapter is simulated"),
    ]
    y = 101
    for label, value in facts:
        page.insert_text((585, y), label, fontname="hebo", fontsize=8, color=(0.46, 0.84, 0.79))
        page.insert_text((585, y + 18), value, fontname="helv", fontsize=10, color=WHITE)
        y += 48

    page.draw_line((58, 442), (785, 442), color=(0.28, 0.38, 0.48), width=0.8)
    write(page, 58, 460, "CURRENT START COMMAND", 210, 8.5, (0.46, 0.84, 0.79), True)
    page.insert_text((58, 495), "python app.py", fontname="hebo", fontsize=17, color=WHITE)
    page.insert_text((370, 495), "Local default: http://127.0.0.1:8000", fontname="helv", fontsize=10, color=(0.82, 0.87, 0.92))
    page.insert_text((58, 551), "Prepared from the current repository and pulled commit history through 18 Dec 2026.", fontname="helv", fontsize=8, color=(0.68, 0.75, 0.82))


def architecture_page(doc: fitz.Document) -> None:
    p = page_base(doc, 2, "System design", "How the system fits together",
                  "The browser sends requests to one Python service. Backend services handle extraction, validation, workbook operations, persistence, and transfer outcomes.")
    nodes = {
        "browser": fitz.Rect(42, 160, 182, 242),
        "launcher": fitz.Rect(225, 160, 375, 242),
        "api": fitz.Rect(420, 160, 570, 242),
        "services": fitz.Rect(615, 144, 800, 260),
        "mysql": fitz.Rect(245, 355, 400, 438),
        "uploads": fitz.Rect(445, 355, 600, 438),
        "workbook": fitz.Rect(645, 355, 800, 438),
    }
    card(p, nodes["browser"], "BROWSER UI", "React invoice form, lookup, PDF viewer, tracker and admin.", BLUE, PALE_BLUE, 10, 8.5)
    card(p, nodes["launcher"], "APP LAUNCHER", "app.py loads FastAPI, wraps ASGI, starts Waitress.", TEAL, PALE_TEAL, 10, 8.5)
    card(p, nodes["api"], "FASTAPI", "main.py routes requests and coordinates backend work.", BLUE, PALE_BLUE, 10, 8.5)
    card(p, nodes["services"], "BACKEND SERVICES", "PDF extraction\nSOP validation\nALB Excel operations\nCorrigo outcome adapter", GOLD, PALE_GOLD, 10, 8.5)
    card(p, nodes["mysql"], "MYSQL", "Document bytes, drafts, invoice status and PO history.", TEAL, PALE_TEAL, 10, 8.5)
    card(p, nodes["uploads"], "LOCAL FILES", "Uploaded PDFs/Excel files and generated page previews.", BLUE, PALE_BLUE, 10, 8.5)
    card(p, nodes["workbook"], "ALB TRACKER", "alb_tracker.xlsx stores PO rows and audit updates.", GOLD, PALE_GOLD, 10, 8.5)
    arrow(p, (182, 201), (225, 201))
    arrow(p, (375, 201), (420, 201))
    arrow(p, (570, 201), (615, 201))
    arrow(p, (490, 242), (320, 355), BLUE)
    arrow(p, (510, 242), (520, 355), BLUE)
    arrow(p, (548, 242), (715, 355), BLUE)
    write(p, 45, 470, "Important: the Corrigo adapter models results and retry behavior. It does not connect to a live Corrigo portal.", 740, 10, NAVY, True)


def workflow_page(doc: fitz.Document) -> None:
    p = page_base(doc, 3, "Invoice workflow", "One invoice, from upload to recorded result",
                  "The agent reviews extracted data before validation. On submit, the backend validates again and records the outcome.")
    x_positions = [48, 317, 586]
    y_positions = [133, 307]
    entries = [
        ("1  Upload and identify", "Upload PDF or search by PO. ALB import uses only PO Number and Repair Category headers; other uploaded columns are ignored.", BLUE, PALE_BLUE),
        ("2  Extract and match", "PO matches its ALB row; category comes from that row. The newest matching PDF opens first and restores only its own draft.", TEAL, PALE_TEAL),
        ("3  Review and edit", "Agent checks fields, source PDF, line items and required confirmations.", GOLD, PALE_GOLD),
        ("4  Autosave and validate", "Draft goes to MySQL. SOP checks produce blocks, warnings and a payload.", TEAL, PALE_TEAL),
        ("5  Submit decision", "Blocked data stays unsubmitted; eligible cases call the simulated adapter.", BLUE, PALE_BLUE),
        ("6  Record outcome", "Invoice status is saved in MySQL and audit fields are written to the ALB workbook.", GOLD, PALE_GOLD),
    ]
    rects = []
    for i, (title, body, accent, fill) in enumerate(entries):
        row = 0 if i < 3 else 1
        col = i if i < 3 else 5 - i
        rect = fitz.Rect(x_positions[col], y_positions[row], x_positions[col] + 210, y_positions[row] + 112)
        rects.append(rect)
        card(p, rect, title, body, accent, fill, 10, 8.8)
    arrow(p, (258, 188), (312, 188))
    arrow(p, (527, 188), (581, 188))
    arrow(p, (690, 245), (690, 290), GOLD)
    arrow(p, (586, 362), (532, 362))
    arrow(p, (317, 362), (263, 362))
    rounded_box(p, fitz.Rect(48, 447, 800, 510), fill=WHITE)
    write(p, 64, 459, "Possible result", 110, 9, NAVY, True)
    write(p, 170, 459, "Submitted | Validation failed | Manual verification required | Pending special portal state", 610, 9, MUTED)


def components_page(doc: fitz.Document) -> None:
    p = page_base(doc, 4, "Project map", "Where to find each responsibility",
                  "Use this map to choose the right file before making a change.")
    cards = [
        ("Launcher", "app.py", "Loads backend package, applies ASGI middleware and starts Waitress.", BLUE, PALE_BLUE),
        ("API and workflow", "Invoice-backend/backend/main.py", "HTTP routes, request orchestration, upload paths and static frontend serving.", TEAL, PALE_TEAL),
        ("Data models", "Invoice-backend/backend/models.py", "Shared request/response models, invoice fields and status types.", GOLD, PALE_GOLD),
        ("PDF extraction", "Invoice-backend/backend/pdf_extractor.py", "Invoice fields, line items, confidence, bounding boxes and page rendering.", BLUE, PALE_BLUE),
        ("Business rules", "Invoice-backend/backend/validator.py", "SOP checks, confirmations, corrections and payload assembly.", TEAL, PALE_TEAL),
        ("Excel and persistence", "excel_service.py / database.py", "Import uses PO + Repair Category headers only; other existing tracker columns stay intact.", GOLD, PALE_GOLD),
        ("Transfer adapter", "Invoice-backend/backend/corrigo_service.py", "Models status and retry outcomes; no live portal client.", BLUE, PALE_BLUE),
        ("Frontend", "Invoice-frontend/src/", "One Duplicate badge stays by PO search; newest matching PDF opens without loading an older same-PO draft.", TEAL, PALE_TEAL),
    ]
    for i, (title, path, body, accent, fill) in enumerate(cards):
        col = i % 2
        row = i // 2
        x = 45 + col * 385
        y = 125 + row * 99
        rect = fitz.Rect(x, y, x + 360, y + 82)
        rounded_box(p, rect, fill=fill)
        p.draw_rect(fitz.Rect(x, y, x + 4, y + 82), color=accent, fill=accent)
        write(p, x + 14, y + 7, title, 330, 10.5, NAVY, True)
        write(p, x + 14, y + 23, path, 330, 8.1, accent, True)
        write(p, x + 14, y + 38, body, 330, 8.1, MUTED, leading=1.23)


def data_page(doc: fitz.Document) -> None:
    p = page_base(doc, 5, "Data design", "What is stored, and where",
                  "The app uses MySQL for live invoice history while the ALB workbook remains a working tracker on disk.")
    items = [
        ("MYSQL DATABASE", "documents", "Uploaded PDF/Excel bytes and document metadata.", TEAL, PALE_TEAL),
        ("MYSQL DATABASE", "invoices", "Invoice JSON, PO, status and update timestamp.", BLUE, PALE_BLUE),
        ("MYSQL DATABASE", "po_open_events / deleted_pos", "PO lookup history and deletion markers.", GOLD, PALE_GOLD),
        ("PROJECT DISK", "Invoice-database/uploads/", "Local archive copies of uploaded PDFs and Excel files.", BLUE, PALE_BLUE),
        ("PROJECT DISK", "Invoice-database/alb_tracker.xlsx", "PO rows plus invoice and submission audit data.", TEAL, PALE_TEAL),
        ("BACKUP", "Invoice-database/invoice_history.sqlite3", "Retained migration/backup file; not current live storage.", GOLD, PALE_GOLD),
    ]
    for i, (label, name, desc, accent, fill) in enumerate(items):
        col = i % 3
        row = i // 3
        x = 45 + col * 260
        y = 137 + row * 150
        rect = fitz.Rect(x, y, x + 235, y + 112)
        rounded_box(p, rect, fill=fill)
        write(p, x + 14, y + 11, label, 205, 7.8, accent, True)
        write(p, x + 14, y + 31, name, 205, 11, NAVY, True)
        write(p, x + 14, y + 56, desc, 205, 9, MUTED, leading=1.3)
    rounded_box(p, fitz.Rect(45, 465, 800, 516), fill=WHITE)
    write(p, 60, 475, "Deletion note", 100, 9.2, NAVY, True)
    write(p, 155, 475, "Deleted PO search returns Not found with no duplicate badge or invoice panel. A new PDF upload clears the marker.", 625, 9, MUTED)


def validation_page(doc: fitz.Document) -> None:
    p = page_base(doc, 6, "Rules and outcomes", "Validation protects the submit path",
                  "The validator builds the report and Corrigo-shaped payload. Exact rules live in validator.py and can change over time.")
    left = fitz.Rect(45, 128, 405, 492)
    right = fitz.Rect(430, 128, 800, 492)
    rounded_box(p, left, fill=WHITE)
    rounded_box(p, right, fill=WHITE)
    write(p, 63, 145, "VALIDATION SEVERITIES", 320, 12, NAVY, True)
    severities = [
        ("BLOCK", "A blocking issue prevents the regular submit path.", (0.74, 0.25, 0.23)),
        ("WARNING", "May require the agent to review and confirm.", GOLD),
        ("AUTO_CORRECTED", "A supported field is corrected by the rules.", TEAL),
        ("INFO", "Informational finding shown in the report.", BLUE),
    ]
    y = 190
    for label, desc, color in severities:
        p.draw_circle((76, y + 5), 5, color=color, fill=color)
        write(p, 91, y - 4, label, 125, 9.5, color, True)
        write(p, 206, y - 4, desc, 175, 8.6, MUTED)
        y += 57
    write(p, 63, 430, "The API validates again on submit. UI validation alone is not the final decision.", 315, 9.1, NAVY, True)

    write(p, 449, 145, "TRANSFER DECISION", 330, 12, NAVY, True)
    states = [
        ("Blocked / unresolved", "Return validation result; do not run normal transfer.", PALE_GOLD),
        ("Already done / duplicate / rejected / limit", "Skip re-entry and record the mapped pending state.", PALE_BLUE),
        ("Eligible", "Model uploads to Invoicing and Service Chat, up to 3 attempts each.", PALE_TEAL),
        ("Retry exhausted", "Return manual verification status for review.", PALE_GOLD),
    ]
    y = 183
    for title, desc, fill in states:
        rect = fitz.Rect(449, y, 780, y + 58)
        rounded_box(p, rect, fill=fill, radius=7)
        write(p, 461, y + 5, title, 300, 9, NAVY, True)
        write(p, 461, y + 21, desc, 300, 8.2, MUTED, leading=1.22)
        y += 69
    write(p, 449, 466, "Adapter success is simulated; it is not proof of a live Corrigo upload.", 330, 8.7, NAVY, True)


def api_page(doc: fitz.Document) -> None:
    p = page_base(doc, 7, "API map", "Main backend routes",
                  "Routes are declared in Invoice-backend/backend/main.py. This list groups the routes by what the user is doing.")
    groups = [
        ("CHECK AND FIND", [
            ("GET", "/api/health", "Service paths"),
            ("GET", "/api/admin/mysql", "MySQL connectivity"),
            ("GET", "/api/lookup?po_number=...", "Find invoice by PO"),
            ("GET", "/api/uploaded-pdfs", "List app-uploaded PDFs"),
        ]),
        ("UPLOAD AND REVIEW", [
            ("POST", "/api/upload-pdf", "Save and extract PDF"),
            ("POST", "/api/upload-excel", "Import/merge ALB workbook"),
            ("POST", "/api/invoices/autosave", "Save invoice draft"),
            ("GET", "/api/pdfs/{id}/page/{page}", "Render PDF page"),
        ]),
        ("VALIDATE AND RECORD", [
            ("POST", "/api/validate", "Return checks and payload"),
            ("POST", "/api/submit", "Record final outcome"),
            ("POST", "/api/retry-upload", "Retry simulated target"),
            ("GET", "/api/excel/records", "Read ALB tracker"),
            ("GET", "/api/excel/download", "Download ALB tracker"),
        ]),
        ("ADMIN", [
            ("GET", "/api/admin/invoices", "List invoice history"),
            ("POST / DELETE", "/api/admin/invoices/delete", "Delete history by PO"),
            ("POST", "/api/admin/invoices/delete-bulk", "Bulk delete history"),
        ]),
    ]
    col_x = [45, 438]
    col_w = 360
    for group_idx, (heading, rows) in enumerate(groups):
        col = 0 if group_idx < 2 else 1
        row_group = group_idx if group_idx < 2 else group_idx - 2
        x = col_x[col]
        y = 125 + row_group * 205
        write(p, x, y, heading, col_w, 9.5, TEAL, True)
        y += 17
        for method, route, purpose in rows:
            p.draw_line((x, y + 22), (x + col_w, y + 22), color=LINE, width=0.5)
            write(p, x, y, method, 78, 7.3, BLUE, True)
            write(p, x + 80, y, route, 190, 7.2, NAVY, True)
            write(p, x + 274, y, purpose, 86, 7.1, MUTED, leading=1.12)
            y += 30


def timeline_page(doc: fitz.Document) -> None:
    p = page_base(doc, 8, "Project history", "How the project evolved",
                  "Milestones below are summarized from commits on the current pulled branch. Commit dates are repository history, not release dates.")
    timeline_y = 278
    p.draw_line((84, timeline_y), (755, timeline_y), color=LINE, width=4)
    milestones = [
        (95, "DEC 17", "Initial app", "React/Vite UI, API, PDF extraction, validation, ALB tools, transfer adapter and tests."),
        (310, "DEC 17", "History + admin", "Invoice history, admin features, and PO-based deletion behavior."),
        (525, "DEC 17", "Restructure + MySQL", "Project folders organized; MySQL persistence and connectivity support added."),
        (740, "DEC 18", "Launcher updates", "PM2-style process, backend package loading, startup URL, connection timeouts."),
    ]
    for i, (x, date, title, body) in enumerate(milestones):
        p.draw_circle((x, timeline_y), 8, color=TEAL if i < 3 else GOLD, fill=TEAL if i < 3 else GOLD)
        card_y = 112 if i % 2 == 0 else 314
        rect = fitz.Rect(x - 73, card_y, x + 73, card_y + 142)
        rounded_box(p, rect, fill=WHITE)
        write(p, rect.x0 + 10, rect.y0 + 10, date, 126, 8, TEAL if i < 3 else GOLD, True)
        write(p, rect.x0 + 10, rect.y0 + 28, title, 126, 10, NAVY, True)
        write(p, rect.x0 + 10, rect.y0 + 50, body, 126, 8, MUTED, leading=1.27)
        if card_y < timeline_y:
            p.draw_line((x, card_y + 142), (x, timeline_y - 8), color=LINE, width=1)
        else:
            p.draw_line((x, timeline_y + 8), (x, card_y), color=LINE, width=1)
    rounded_box(p, fitz.Rect(45, 474, 800, 540), fill=PALE_BLUE)
    write(p, 62, 483, "Current snapshot", 160, 9.5, NAVY, True)
    write(p, 205, 483, "Run with python app.py. Local default port is 8000. Live persistence uses MySQL. Corrigo transfer remains simulated.", 570, 8.8, INK, leading=1.3)


def operations_page(doc: fitz.Document) -> None:
    p = page_base(doc, 9, "Run and maintain", "Start, diagnose, and keep the guide current",
                  "The top-level README has full deployment commands. These are the developer essentials.")
    left = fitz.Rect(45, 128, 405, 304)
    rounded_box(p, left, fill=WHITE)
    p.draw_rect(fitz.Rect(left.x0, left.y0, left.x0 + 4, left.y1), color=TEAL, fill=TEAL)
    write(p, 60, 138, "LOCAL START", 320, 12, NAVY, True)
    write(p, 60, 166, "1. Install backend packages", 320, 9.2, NAVY, True)
    write(p, 60, 180, "python -m pip install -r requirements.txt", 320, 8.6, TEAL, True)
    write(p, 60, 204, "2. Copy .env.example to .env and set MySQL values.", 320, 9, INK)
    write(p, 60, 232, "3. Start MySQL, then run this from the project root:", 320, 8.7, INK)
    write(p, 60, 247, "python app.py", 320, 10, NAVY, True)
    write(p, 60, 273, "4. Open the printed address (default port 8000).", 320, 8.6, MUTED)

    right = fitz.Rect(430, 128, 800, 304)
    rounded_box(p, right, fill=WHITE)
    p.draw_rect(fitz.Rect(right.x0, right.y0, right.x0 + 4, right.y1), color=BLUE, fill=BLUE)
    write(p, 445, 138, "FRONTEND AND SERVER", 330, 12, NAVY, True)
    write(p, 445, 166, "Frontend hot reload", 330, 9.2, NAVY, True)
    write(p, 445, 181, "cd Invoice-frontend  |  npm install  |  npm run dev", 330, 8.2, BLUE, True)
    write(p, 445, 199, "Vite uses port 5173 and proxies /api to port 8000 by default.", 330, 8.2, MUTED)
    write(p, 445, 226, "Build the static frontend", 330, 9.2, NAVY, True)
    write(p, 445, 241, "npm run build", 330, 8.7, BLUE, True)
    write(p, 445, 267, "Hostinger PM2 uses PORT=8010. See the root README for deployment commands.", 330, 8.2, MUTED)
    write(p, 48, 334, "KEEPING THIS GUIDE CURRENT", 740, 10, TEAL, True)
    updates = [
        ("API route changes", "Update SYSTEM_DESIGN.md and the API map in this PDF."),
        ("Workflow/UI changes", "Update SYSTEM_DESIGN.md and diagrams/invoice_workflow.md."),
        ("Service or storage changes", "Update SYSTEM_DESIGN.md and diagrams/architecture.md."),
        ("New major milestones", "Update PROJECT_HISTORY.md."),
        ("Setup/port/deploy changes", "Keep the guide README and root README aligned."),
    ]
    y = 362
    for label, detail in updates:
        write(p, 52, y, label, 180, 8.5, NAVY, True)
        write(p, 235, y, detail, 545, 8.4, NAVY, True)
        y += 28
    rounded_box(p, fitz.Rect(45, 511, 800, 546), fill=PALE_GOLD)
    write(p, 58, 520, "After editing the Markdown guide, run:  python \"Developer Guide/build_pdf.py\"", 720, 9, NAVY, True)


def troubleshooting_page(doc: fitz.Document) -> None:
    p = page_base(doc, 10, "Reference", "Quick troubleshooting and glossary",
                  "Use these checks to locate the right part of the system before changing code.")
    checks = [
        ("Server exits at startup", "Install requirements, confirm MySQL is running, and check .env host/database credentials. Database tables initialize during backend import."),
        ("MySQL endpoint fails", "Check MYSQL_HOST, MYSQL_PORT, MYSQL_DATABASE, MYSQL_USER and MYSQL_PASSWORD. The check route is /api/admin/mysql."),
        ("PO lookup finds nothing", "Check the PO in the uploaded PDF and ALB workbook. The app looks at app-uploaded invoice PDFs and the tracker."),
        ("UI changes do not appear", "For the main app, run npm run build and confirm Invoice-frontend/dist/index.html exists. For hot reload, use Vite on port 5173."),
        ("Transfer reports success", "The Corrigo adapter is simulated. A returned success is not evidence that a live portal received the invoice."),
    ]
    y = 126
    for title, body in checks:
        rect = fitz.Rect(45, y, 800, y + 54)
        rounded_box(p, rect, fill=WHITE)
        write(p, 60, y + 7, title, 175, 9, NAVY, True)
        write(p, 245, y + 7, body, 535, 8.6, MUTED, leading=1.24)
        y += 64

    write(p, 48, 463, "GLOSSARY", 740, 10, TEAL, True)
    glossary = [
        ("PO", "Purchase Order number used to find an invoice and its ALB row."),
        ("ALB tracker", "Invoice-database workbook with PO rows and audit fields."),
        ("Confidence / bounding box", "Extractor confidence estimates a value; a bounding box points to its source on the PDF page."),
        ("Corrigo payload / SOP", "Structured invoice values for the Corrigo-shaped workflow / Standard Operating Procedure rules checked by the validator."),
    ]
    y = 484
    for term, definition in glossary:
        write(p, 52, y, term, 180, 8.1, NAVY, True)
        write(p, 238, y, definition, 545, 8.1, MUTED, leading=1.16)
        y += 17


def build() -> None:
    doc = fitz.open()
    doc.set_metadata({
        "title": "Corrigo Invoice Automation - Developer Guide",
        "author": "Project Developer Guide",
        "subject": "System design, workflow, API map, storage, and project history",
        "keywords": "invoice automation, developer guide, FastAPI, React, MySQL",
    })
    cover(doc)
    architecture_page(doc)
    workflow_page(doc)
    components_page(doc)
    data_page(doc)
    validation_page(doc)
    api_page(doc)
    timeline_page(doc)
    operations_page(doc)
    troubleshooting_page(doc)
    doc.save(OUTPUT, garbage=4, deflate=True)
    doc.close()
    print(f"Created {OUTPUT}")


if __name__ == "__main__":
    build()
