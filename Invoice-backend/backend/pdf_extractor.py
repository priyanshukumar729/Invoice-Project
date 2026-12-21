"""PDF extraction with PyMuPDF, bounding-box coordinates, confidence scoring, and page rendering."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Literal, Optional

import fitz

from .models import (
    BoundingBox,
    CorrigoLineItem,
    ExtractedField,
    ExtractedInvoiceData,
    LaborEntry,
    MaterialEntry,
)


def classify_corrigo_bucket(description: str) -> Literal["Labor", "Materials", "Misc", "Services"]:
    """
    Route an invoice line item to the exact Corrigo Invoicing bucket:
    - Freight, Trip Charge-Interior, Trip Charge -> Misc
    - Maintenance Fee, Service Fee -> Services
    - Labor Hours Interior Lighting, Labor -> Labor
    - Everything else (parts/LEDs/extras) -> Materials
    """
    text = (description or "").strip().lower()
    if any(k in text for k in ("freight", "trip charge", "travel charge", "shipping")):
        return "Misc"
    if any(k in text for k in ("maintenance fee", "service fee", "admin fee")):
        return "Services"
    if "labor" in text:
        return "Labor"
    return "Materials"


def _normalize_pdf_text(text: str) -> str:
    if not text:
        return ""
    cleaned = (
        text.replace("\ufb01", "fi")
        .replace("\ufb02", "fl")
        .replace("\ufb03", "ffi")
        .replace("\ufb04", "ffl")
        .replace("\xa0", " ")
    )
    return re.sub(r"[ \t]+", " ", cleaned).strip()


def _norm_money(raw: str) -> Optional[float]:
    if raw is None:
        return None
    cleaned = re.sub(r"[,$\s]", "", raw.strip())
    if not cleaned:
        return None
    try:
        return round(float(cleaned), 2)
    except ValueError:
        return None


def _find_bbox(doc: fitz.Document, snippet: str) -> Optional[BoundingBox]:
    if not snippet:
        return None
    query = snippet.strip()
    if len(query) > 64:
        query = query[:64]
    for page_idx in range(len(doc)):
        page = doc[page_idx]
        rects = page.search_for(query)
        if not rects and ":" in query:
            val_part = query.split(":", 1)[1].strip()
            if val_part:
                rects = page.search_for(val_part)
        if rects:
            r = rects[0]
            return BoundingBox(
                page=page_idx + 1,
                x0=round(r.x0, 2),
                y0=round(r.y0, 2),
                x1=round(r.x1, 2),
                y1=round(r.y1, 2),
                page_width=round(page.rect.width, 2),
                page_height=round(page.rect.height, 2),
            )
    return None


def filename_contains_wo(filename: str) -> bool:
    """Detect whether the PDF filename contains 'WO' (case-insensitive)."""
    stem = Path(filename).stem
    return bool(re.search(r"(^|[^a-zA-Z0-9])wo([^a-zA-Z0-9]|$)|wo", stem, re.IGNORECASE))


def find_pdf_in_alb_folder(
    alb_dir: Path,
    po_number: str,
    preferred_filename: Optional[str] = None,
) -> tuple[Optional[Path], list[str]]:
    """
    Locate the matching PDF in the ALB folder by PO number.
    Excludes PDF filenames containing 'WO' when a non-WO match exists.
    Falls back to WO-named PDF only if no non-WO match is found, returning a warning.
    """
    warnings: list[str] = []
    if not alb_dir.exists():
        return None, [f"ALB folder does not exist: {alb_dir}"]

    po_clean = po_number.strip().lower()
    all_pdfs = sorted(alb_dir.glob("*.pdf"))
    if not all_pdfs:
        return None, []

    non_wo_matches: list[Path] = []
    wo_matches: list[Path] = []

    for pdf in all_pdfs:
        name_lower = pdf.name.lower()
        is_wo = filename_contains_wo(pdf.name)

        matched_by_name = po_clean in name_lower or (
            preferred_filename and pdf.name.lower() == preferred_filename.strip().lower()
        )
        matched_by_content = False
        if not matched_by_name:
            try:
                with fitz.open(pdf) as doc:
                    full_text = "\n".join(p.get_text("text") for p in doc)
                    if po_clean and po_clean in full_text.lower():
                        matched_by_content = True
            except Exception:
                matched_by_content = False

        if matched_by_name or matched_by_content:
            if is_wo:
                wo_matches.append(pdf)
            else:
                non_wo_matches.append(pdf)

    if non_wo_matches:
        if wo_matches:
            warnings.append(
                f"Excluded {len(wo_matches)} WO-named file(s): {', '.join(p.name for p in wo_matches)}"
            )
        return non_wo_matches[0], warnings

    if wo_matches:
        warnings.append(
            f"Only WO-named PDF found ({wo_matches[0].name}); manual confirmation required."
        )
        return wo_matches[0], warnings

    return None, warnings


def _extract_labeled_value(
    doc: fitz.Document,
    lines: list[str],
    patterns: list[str],
    default_conf: float = 0.96,
) -> ExtractedField:
    for idx, pattern in enumerate(patterns):
        regex = re.compile(pattern, re.IGNORECASE)
        for i, line in enumerate(lines):
            m = regex.search(line)
            if m:
                val = m.group(1).strip()
                conf = default_conf if idx == 0 else max(0.75, default_conf - 0.1 * idx)
                bbox = _find_bbox(doc, m.group(0)) or _find_bbox(doc, val)
                return ExtractedField(
                    value=val,
                    confidence=round(conf, 2),
                    bbox=bbox,
                    source_text=line.strip(),
                )
            if i + 1 < len(lines):
                combined = f"{line.strip()} {lines[i + 1].strip()}"
                m2 = regex.search(combined)
                if m2:
                    val = m2.group(1).strip()
                    conf = (default_conf - 0.02) if idx == 0 else max(0.74, default_conf - 0.1 * idx)
                    bbox = _find_bbox(doc, val) or _find_bbox(doc, line.strip())
                    return ExtractedField(
                        value=val,
                        confidence=round(conf, 2),
                        bbox=bbox,
                        source_text=combined,
                    )
    return ExtractedField(value="", confidence=0.0)


def _extract_labeled_money(
    doc: fitz.Document,
    lines: list[str],
    patterns: list[str],
    default_if_missing: Optional[float] = 0.0,
) -> tuple[ExtractedField, bool]:
    """Returns (ExtractedField, label_was_found). Handles same-line and next-line values."""
    for idx, pattern in enumerate(patterns):
        regex = re.compile(pattern, re.IGNORECASE)
        for i, line in enumerate(lines):
            # 1. Try single line first (e.g. "Tax: $57.60")
            m = regex.search(line)
            if m:
                amt = _norm_money(m.group(1))
                if amt is not None:
                    conf = 0.96 if idx == 0 else 0.84
                    bbox = _find_bbox(doc, m.group(0)) or _find_bbox(doc, line)
                    return (
                        ExtractedField(
                            value=amt,
                            confidence=conf,
                            bbox=bbox,
                            source_text=line.strip(),
                        ),
                        True,
                    )
            # 2. Try label on line i + value on line i+1 (e.g. "Tax:\n$57.60")
            if i + 1 < len(lines):
                combined = f"{line.strip()} {lines[i + 1].strip()}"
                m2 = regex.search(combined)
                if m2:
                    amt = _norm_money(m2.group(1))
                    if amt is not None:
                        conf = 0.95 if idx == 0 else 0.83
                        bbox = _find_bbox(doc, lines[i + 1].strip()) or _find_bbox(doc, line.strip())
                        return (
                            ExtractedField(
                                value=amt,
                                confidence=conf,
                                bbox=bbox,
                                source_text=combined,
                            ),
                            True,
                        )
    return (
        ExtractedField(
            value=default_if_missing,
            confidence=0.0 if default_if_missing is None else 0.55,
            note="Not explicitly found on PDF",
        ),
        False,
    )


def _parse_section_lines(
    doc: fitz.Document,
    lines: list[str],
    start_markers: tuple[str, ...],
    stop_markers: tuple[str, ...],
) -> list[tuple[str, float, float, float, Optional[BoundingBox]]]:
    """
    Parse structured 4-column rows (Description, Qty/Hours, Rate, Amount) from a section.
    Supports both single-line rows and wrapped PDF text lines where each column sits on adjacent lines.
    """
    in_section = False
    section_lines: list[str] = []
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        upper = line.upper()
        if not in_section:
            if any(upper == m or upper.startswith(m + ":") for m in start_markers):
                in_section = True
            continue
        if any(upper.startswith(m) for m in stop_markers):
            break
        # Skip column headers
        if upper in {"DESCRIPTION", "ITEM DESCRIPTION", "HOURS", "QTY", "RATE", "UNIT RATE", "AMOUNT"}:
            continue
        if re.match(r"^(item\s+)?description\s+(hours|qty)\s+(unit\s+)?rate\s+amount$", upper):
            continue
        section_lines.append(line)

    entries: list[tuple[str, float, float, float, Optional[BoundingBox]]] = []

    # First try single-line pattern: "<desc>  <num>  $<rate>  $<amt>"
    row_regex = re.compile(
        r"^(.+?)\s+(\d+(?:\.\d+)?)\s+\$?([\d,]+\.\d{2})\s+\$?([\d,]+\.\d{2})$"
    )
    remaining: list[str] = []
    for line in section_lines:
        m = row_regex.match(line)
        if m:
            desc = m.group(1).strip()
            qty = float(m.group(2))
            rate = _norm_money(m.group(3)) or 0.0
            amt = _norm_money(m.group(4)) or 0.0
            entries.append((desc, qty, rate, amt, _find_bbox(doc, desc)))
        else:
            remaining.append(line)

    if entries or not remaining:
        return entries

    # Fallback: PyMuPDF often emits each column cell on its own line in PDFs:
    # [Description, Qty/Hours, $Rate, $Amount]
    i = 0
    num_re = re.compile(r"^\d+(?:\.\d+)?$")
    money_re = re.compile(r"^\$[\d,]+\.\d{2}$")
    while i + 3 < len(remaining):
        d, q, r, a = remaining[i], remaining[i + 1], remaining[i + 2], remaining[i + 3]
        if (
            not money_re.match(d)
            and num_re.match(q)
            and money_re.match(r)
            and money_re.match(a)
        ):
            qty = float(q)
            rate = _norm_money(r) or 0.0
            amt = _norm_money(a) or 0.0
            entries.append((d, qty, rate, amt, _find_bbox(doc, d)))
            i += 4
        else:
            i += 1

    return entries


def _clean_solis_description(raw_text: str) -> str:
    text = _normalize_pdf_text(raw_text)
    text = re.sub(
        r"To\s+check-in/check-out\s+using\s+the\s+IVR,\s*call\s+\d+\s+and\s+enter\s+code\s+\d+\.?",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"--\s*Refined\s+with\s+AI", "", text, flags=re.IGNORECASE)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return re.sub(r"\n{2,}", "\n", text).strip()


def _bold_text_in_region(doc: fitz.Document, bbox: Optional[BoundingBox]) -> str:
    """Return bold PDF spans inside a Description region, preserving line order."""
    if bbox is None:
        return ""
    page_idx = bbox.page - 1
    if page_idx < 0 or page_idx >= len(doc):
        return ""
    page = doc[page_idx]
    rect = fitz.Rect(bbox.x0, bbox.y0, bbox.x1, bbox.y1)
    rows: list[tuple[float, float, str]] = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                if not (int(span.get("flags", 0)) & 16):
                    continue
                span_rect = fitz.Rect(span["bbox"])
                if not rect.intersects(span_rect):
                    continue
                value = _normalize_pdf_text(span.get("text", ""))
                if value:
                    rows.append((span_rect.y0, span_rect.x0, value))
    rows.sort(key=lambda item: (round(item[0], 1), item[1]))
    return "\n".join(value for _, _, value in rows)


def _parse_solis_blocks(doc: fitz.Document) -> dict:
    """
    Layout-aware block parser for Solis / Albertsons multi-line PDFs.
    Extracts stacked headers (DATE, INVOICE NUMBER, TERMS, BILL TO, SERVICE LOCATION,
    JOB#/JOB DATE/PO/DESCRIPTION), Completion Notes, and wrapped line-item rows.
    """
    blocks: list[dict] = []
    for page_idx in range(len(doc)):
        page = doc[page_idx]
        pw = round(page.rect.width, 2)
        ph = round(page.rect.height, 2)
        for b in page.get_text("blocks"):
            txt = _normalize_pdf_text(b[4])
            # Preserve internal newlines from raw block while cleaning ligatures/nbsp
            raw_lines = [_normalize_pdf_text(ln) for ln in b[4].splitlines() if _normalize_pdf_text(ln)]
            if not raw_lines:
                continue
            blocks.append(
                {
                    "page": page_idx + 1,
                    "x0": round(b[0], 2),
                    "y0": round(b[1], 2),
                    "x1": round(b[2], 2),
                    "y1": round(b[3], 2),
                    "pw": pw,
                    "ph": ph,
                    "lines": raw_lines,
                    "text": "\n".join(raw_lines),
                }
            )

    blocks.sort(key=lambda item: (item["page"], round(item["y0"], 1), round(item["x0"], 1)))

    def mk_bbox(blk: dict) -> BoundingBox:
        return BoundingBox(
            page=blk["page"],
            x0=blk["x0"],
            y0=blk["y0"],
            x1=blk["x1"],
            y1=blk["y1"],
            page_width=blk["pw"],
            page_height=blk["ph"],
        )

    result: dict = {
        "is_solis_layout": False,
        "unified_rows": [],
    }

    job_header_idx = None
    items_header_idx = None
    for idx, blk in enumerate(blocks):
        lines = blk["lines"]
        upper_lines = [ln.upper() for ln in lines]

        if len(lines) >= 2 and upper_lines[0] == "DATE":
            result["invoice_date"] = ExtractedField(
                value=lines[1], confidence=0.96, bbox=mk_bbox(blk), source_text=blk["text"]
            )
        elif len(lines) >= 2 and upper_lines[0] == "INVOICE NUMBER":
            result["invoice_number"] = ExtractedField(
                value=lines[1], confidence=0.97, bbox=mk_bbox(blk), source_text=blk["text"]
            )
        elif len(lines) >= 2 and upper_lines[0] == "TERMS":
            result["terms"] = ExtractedField(
                value=lines[1], confidence=0.95, bbox=mk_bbox(blk), source_text=blk["text"]
            )
        elif upper_lines == ["JOB#", "JOB DATE", "PO", "DESCRIPTION"]:
            result["is_solis_layout"] = True
            job_header_idx = idx
        elif upper_lines == ["DESCRIPTION", "QTY", "RATE", "TOTAL"]:
            items_header_idx = idx

    # Bill To & Service Location
    bill_to_y = None
    svc_loc_y = None
    job_y = blocks[job_header_idx]["y0"] if job_header_idx is not None else 9999.0
    for blk in blocks:
        if blk["page"] != 1:
            continue
        if blk["lines"] == ["BILL TO"]:
            bill_to_y = blk["y0"]
        elif blk["lines"] == ["SERVICE LOCATION"]:
            svc_loc_y = blk["y0"]

    if bill_to_y is not None:
        bill_lines = []
        bill_blk = None
        for blk in blocks:
            if blk["page"] == 1 and blk["x0"] < 300 and bill_to_y < blk["y0"] < job_y:
                if bill_blk is None:
                    bill_blk = blk
                bill_lines.extend(blk["lines"])
        if bill_lines and bill_blk is not None:
            result["customer_name"] = ExtractedField(
                value=bill_lines[0],
                confidence=0.95,
                bbox=mk_bbox(bill_blk),
                source_text=" | ".join(bill_lines),
            )

    if svc_loc_y is not None:
        svc_lines = []
        svc_blk = None
        for blk in blocks:
            if blk["page"] == 1 and blk["x0"] >= 300 and svc_loc_y < blk["y0"] < job_y:
                if svc_blk is None:
                    svc_blk = blk
                svc_lines.extend(blk["lines"])
        if svc_lines and svc_blk is not None:
            result["service_location"] = ExtractedField(
                value=", ".join(svc_lines),
                confidence=0.95,
                bbox=mk_bbox(svc_blk),
                source_text=", ".join(svc_lines),
            )

    # JOB#, JOB DATE, PO, and Job Description / Completion Notes
    if job_header_idx is not None and job_header_idx + 1 < len(blocks):
        row_blk = blocks[job_header_idx + 1]
        r_lines = row_blk["lines"]
        if len(r_lines) >= 3:
            result["work_order_number"] = ExtractedField(
                value=r_lines[0], confidence=0.96, bbox=mk_bbox(row_blk), source_text=r_lines[0]
            )
            result["job_service_date"] = ExtractedField(
                value=r_lines[1], confidence=0.96, bbox=mk_bbox(row_blk), source_text=r_lines[1]
            )
            result["po_number"] = ExtractedField(
                value=r_lines[2], confidence=0.97, bbox=mk_bbox(row_blk), source_text=r_lines[2]
            )

        desc_end_idx = items_header_idx if items_header_idx is not None else len(blocks)
        desc_parts: list[str] = []
        desc_bbox: Optional[BoundingBox] = None
        if len(r_lines) >= 4:
            desc_parts.append("\n".join(r_lines[3:]))
            desc_bbox = mk_bbox(row_blk)
        for d_blk in blocks[job_header_idx + 2 : desc_end_idx]:
            if d_blk["x0"] >= 300:
                desc_parts.append("\n".join(d_blk["lines"]))
                if desc_bbox is None:
                    desc_bbox = mk_bbox(d_blk)

        full_desc_raw = "\n".join(desc_parts)
        if full_desc_raw:
            comp_match = re.search(
                r"Completion\s*Notes\s*:\s*(.*)$",
                full_desc_raw,
                re.IGNORECASE | re.DOTALL,
            )
            comp_clean = _clean_solis_description(comp_match.group(1)) if comp_match else ""
            before_comp = full_desc_raw[: comp_match.start()] if comp_match else full_desc_raw
            before_comp = re.sub(r"^Job\s*Description\s*:\s*", "", before_comp, flags=re.IGNORECASE)
            job_issue_clean = _clean_solis_description(before_comp)

            if comp_clean:
                result["completion_notes"] = ExtractedField(
                    value=comp_clean, confidence=0.94, bbox=desc_bbox, source_text=comp_clean
                )

            final_work_desc = comp_clean or job_issue_clean
            bold_desc = _bold_text_in_region(doc, desc_bbox)
            if bold_desc:
                final_work_desc = _clean_solis_description(bold_desc)

            if final_work_desc:
                result["work_description"] = ExtractedField(
                    value=final_work_desc,
                    confidence=0.94,
                    bbox=desc_bbox,
                    source_text=final_work_desc,
                )

    # Line items table following Description / Qty / Rate / Total
    if items_header_idx is not None:
        num_re = re.compile(r"^\d+(?:\.\d+)?$")
        money_re = re.compile(r"^\$?[\d,]+\.\d{2}$")
        stop_prefixes = (
            "-CUSTOMER MESSAGE",
            "CUSTOMER MESSAGE",
            "SUBTOTAL:",
            "TAXES:",
            "TAX:",
            "INVOICE TOTAL:",
            "FOR ALL YOUR LIGHTING",
            "THANK YOU FOR CHOOSING",
        )
        table_blocks: list[dict] = []
        for blk in blocks[items_header_idx + 1 :]:
            upper_first = blk["lines"][0].upper()
            if any(upper_first.startswith(sp) for sp in stop_prefixes):
                break
            table_blocks.append(blk)

        i = 0
        while i < len(table_blocks):
            blk = table_blocks[i]
            lines = blk["lines"]
            # Case A: Single block containing [desc..., qty, rate, total]
            if (
                len(lines) >= 4
                and num_re.match(lines[-3])
                and money_re.match(lines[-2])
                and money_re.match(lines[-1])
            ):
                desc = " ".join(lines[:-3]).strip()
                qty = float(lines[-3])
                rate = _norm_money(lines[-2]) or 0.0
                amt = _norm_money(lines[-1]) or 0.0
                result["unified_rows"].append((desc, qty, rate, amt, mk_bbox(blk)))
                i += 1
                continue

            # Case B: Left wrapped description block + right [qty, rate, total] block at matching y0
            if i + 1 < len(table_blocks):
                nxt = table_blocks[i + 1]
                n_lines = nxt["lines"]
                if (
                    blk["page"] == nxt["page"]
                    and blk["x0"] < nxt["x0"]
                    and abs(blk["y0"] - nxt["y0"]) <= 15.0
                    and len(n_lines) == 3
                    and num_re.match(n_lines[0])
                    and money_re.match(n_lines[1])
                    and money_re.match(n_lines[2])
                ):
                    desc = " ".join(lines).strip()
                    qty = float(n_lines[0])
                    rate = _norm_money(n_lines[1]) or 0.0
                    amt = _norm_money(n_lines[2]) or 0.0
                    result["unified_rows"].append((desc, qty, rate, amt, mk_bbox(blk)))
                    i += 2
                    continue

            i += 1

    return result


def extract_invoice_from_pdf(pdf_path: Path, pdf_id: Optional[str] = None) -> ExtractedInvoiceData:
    """Extract all invoice fields, line items, confidence scores, and bounding boxes from a PDF."""
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    resolved_id = pdf_id or hashlib.sha1(str(pdf_path.resolve()).encode("utf-8")).hexdigest()[:12]

    with fitz.open(pdf_path) as doc:
        page_count = len(doc)
        # Build flat line list while preserving readable layout order
        lines: list[str] = []
        for page in doc:
            text = _normalize_pdf_text(page.get_text("text"))
            for ln in page.get_text("text").splitlines():
                norm_ln = _normalize_pdf_text(ln)
                if norm_ln:
                    lines.append(norm_ln)

        solis = _parse_solis_blocks(doc)

        customer_field = solis.get("customer_name") or _extract_labeled_value(
            doc,
            lines,
            [r"Bill\s*To\s*[:\-]?\s*([A-Za-z0-9 &.,#-]+)"],
            default_conf=0.90,
        )
        service_loc_field = solis.get("service_location") or _extract_labeled_value(
            doc,
            lines,
            [r"Service\s*Location\s*[:\-]?\s*(.+)"],
            default_conf=0.90,
        )
        terms_field = solis.get("terms") or _extract_labeled_value(
            doc,
            lines,
            [r"Terms\s*[:\-]?\s*(NET\s*\d+|[A-Za-z0-9 ]{2,20})"],
            default_conf=0.92,
        )

        po_field = solis.get("po_number") or _extract_labeled_value(
            doc,
            lines,
            [
                r"PO\s*(?:Number|No\.?|#)\s*[:\-]\s*([A-Za-z0-9\-]+)",
                r"\b(PO-\d{4,})\b",
            ],
        )
        wo_field = solis.get("work_order_number") or _extract_labeled_value(
            doc,
            lines,
            [
                r"Work\s*Order\s*(?:Number|No\.?|#)?\s*[:\-]\s*([A-Za-z0-9\-]+)",
                r"\b(WO-\d{4,})\b",
            ],
        )
        inv_num_field = solis.get("invoice_number") or _extract_labeled_value(
            doc,
            lines,
            [
                r"Invoice\s*(?:Number|No\.?|#)\s*[:\-]?\s*([A-Za-z0-9\-]+)",
                r"Inv\s*(?:No\.?|#)\s*[:\-]\s*([A-Za-z0-9\-]+)",
            ],
        )
        service_date_field = solis.get("job_service_date") or _extract_labeled_value(
            doc,
            lines,
            [
                r"(?:Job\s*/\s*)?Service\s*Date\s*[:\-]\s*([0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{1,2}[\/\-][0-9]{1,2}[\/\-][0-9]{2,4})",
                r"Job\s*Date\s*[:\-]?\s*([0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{1,2}[\/\-][0-9]{1,2}[\/\-][0-9]{2,4})",
            ],
        )
        invoice_date_field = solis.get("invoice_date") or _extract_labeled_value(
            doc,
            lines,
            [
                r"Invoice\s*Date\s*[:\-]?\s*([0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{1,2}[\/\-][0-9]{1,2}[\/\-][0-9]{2,4})",
                r"Bill\s*Date\s*[:\-]\s*([0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{1,2}[\/\-][0-9]{1,2}[\/\-][0-9]{2,4})",
            ],
        )

        # Work description: Solis Completion Notes / Job Description, or "Work Description:"
        completion_notes_field = solis.get("completion_notes") or ExtractedField(value="", confidence=0.0)
        work_desc_field = solis.get("work_description") or ExtractedField(value="", confidence=0.0)
        if not work_desc_field.value:
            for idx, line in enumerate(lines):
                m = re.match(r"^Work\s*Description\s*[:\-]\s*(.*)$", line, re.IGNORECASE)
                if m:
                    inline = m.group(1).strip()
                    if inline:
                        work_desc_field = ExtractedField(
                            value=inline,
                            confidence=0.94,
                            bbox=_find_bbox(doc, inline),
                            source_text=line,
                        )
                    elif idx + 1 < len(lines) and not re.match(
                        r"^(LABOR|MATERIALS|PARTS|TRIP|FREIGHT|INVOICE)", lines[idx + 1], re.IGNORECASE
                    ):
                        desc_val = lines[idx + 1].strip()
                        work_desc_field = ExtractedField(
                            value=desc_val,
                            confidence=0.92,
                            bbox=_find_bbox(doc, desc_val),
                            source_text=desc_val,
                        )
                    break

        # Apply bold-only extraction to every Work Description source, including
        # the generic labeled-field fallback above.
        if work_desc_field.value:
            bold_value = _bold_text_in_region(doc, work_desc_field.bbox)
            work_desc_field = ExtractedField(
                value=_clean_solis_description(bold_value),
                confidence=work_desc_field.confidence if bold_value else 0.0,
                bbox=work_desc_field.bbox,
                source_text=work_desc_field.source_text,
                note=work_desc_field.note if bold_value else "No bold text detected in the PDF Description region.",
            )

        # Unified table fallback (Solis blocks OR single-table LINE ITEMS / ITEMS / DESCRIPTION)
        raw_unified = solis["unified_rows"] or _parse_section_lines(
            doc,
            lines,
            start_markers=("LINE ITEMS", "ITEMS", "INVOICE ITEMS", "CHARGES", "ITEMIZED CHARGES"),
            stop_markers=("SUBTOTAL", "TAX", "SALES TAX", "INVOICE TOTAL", "TOTAL DUE", "GRAND TOTAL"),
        )

        # Labor & Materials sections
        raw_labor = _parse_section_lines(
            doc,
            lines,
            start_markers=("LABOR", "LABOR CHARGES"),
            stop_markers=("MATERIALS", "PARTS", "TRIP CHARGE", "FREIGHT", "MAINTENANCE FEE", "TAX", "INVOICE TOTAL"),
        )
        raw_materials = _parse_section_lines(
            doc,
            lines,
            start_markers=("MATERIALS", "PARTS", "MATERIALS / PARTS"),
            stop_markers=("TRIP CHARGE", "FREIGHT", "MAINTENANCE FEE", "TAX", "SUBTOTAL", "INVOICE TOTAL"),
        )

        labor_entries: list[LaborEntry] = []
        material_entries: list[MaterialEntry] = []
        misc_entries: list[CorrigoLineItem] = []
        services_entries: list[CorrigoLineItem] = []

        if raw_labor or raw_materials:
            labor_entries = [
                LaborEntry(description=d, hours=q, rate=r, amount=a, confidence=0.94, bbox=bb)
                for d, q, r, a, bb in raw_labor
            ]
            material_entries = [
                MaterialEntry(description=d, quantity=q, rate=r, amount=a, confidence=0.94, bbox=bb)
                for d, q, r, a, bb in raw_materials
            ]
        elif raw_unified:
            for d, q, r, a, bb in raw_unified:
                bucket = classify_corrigo_bucket(d)
                if bucket == "Labor":
                    labor_entries.append(
                        LaborEntry(description=d, hours=q, rate=r, amount=a, confidence=0.94, bbox=bb)
                    )
                elif bucket == "Misc":
                    misc_entries.append(
                        CorrigoLineItem(bucket="Misc", description=d, quantity=q, rate=r, amount=a, confidence=0.94, bbox=bb)
                    )
                elif bucket == "Services":
                    services_entries.append(
                        CorrigoLineItem(bucket="Services", description=d, quantity=q, rate=r, amount=a, confidence=0.94, bbox=bb)
                    )
                else:
                    material_entries.append(
                        MaterialEntry(description=d, quantity=q, rate=r, amount=a, confidence=0.94, bbox=bb)
                    )

        # QTY/RATE table descriptions: keep only rows whose PDF text is bold.
        # This is deliberately limited to line-item descriptions; completion
        # notes and the other invoice fields retain their existing behavior.
        def bold_line_item(entry):
            bold_text = _bold_text_in_region(doc, entry.bbox)
            if not bold_text:
                return None
            entry.description = _clean_solis_description(bold_text)
            return entry

        labor_entries = [entry for item in labor_entries if (entry := bold_line_item(item)) is not None]
        material_entries = [entry for item in material_entries if (entry := bold_line_item(item)) is not None]
        misc_entries = [entry for item in misc_entries if (entry := bold_line_item(item)) is not None]
        services_entries = [entry for item in services_entries if (entry := bold_line_item(item)) is not None]

        labor_sum = round(sum(e.amount for e in labor_entries), 2)
        if labor_entries:
            labor_total_field = ExtractedField(
                value=labor_sum,
                confidence=0.94,
                bbox=labor_entries[0].bbox,
                source_text=f"{len(labor_entries)} labor entry/entries",
            )
        else:
            labor_total_field, _ = _extract_labeled_money(
                doc, lines, [r"Labor(?:\s*Total)?\s*[:\-]\s*\$?([\d,]+\.\d{2})"], default_if_missing=0.0
            )

        materials_sum = round(sum(e.amount for e in material_entries), 2)
        if material_entries:
            materials_total_field = ExtractedField(
                value=materials_sum,
                confidence=0.94,
                bbox=material_entries[0].bbox,
                source_text=f"{len(material_entries)} material entry/entries",
            )
        else:
            materials_total_field, _ = _extract_labeled_money(
                doc, lines, [r"Materials?(?:\s*Total)?\s*[:\-]\s*\$?([\d,]+\.\d{2})"], default_if_missing=0.0
            )

        trip_field, trip_found = _extract_labeled_money(
            doc,
            lines,
            [
                r"Trip\s*Charge(?:\s*[-:]\s*Interior)?\s*[:\-]\s*\$?([\d,]+\.\d{2})",
                r"Travel\s*(?:Charge|Fee)\s*[:\-]\s*\$?([\d,]+\.\d{2})",
            ],
            default_if_missing=0.0,
        )
        freight_field, freight_found = _extract_labeled_money(
            doc,
            lines,
            [
                r"Freight\s*[:\-]\s*\$?([\d,]+\.\d{2})",
                r"Shipping\s*[:\-]\s*\$?([\d,]+\.\d{2})",
            ],
            default_if_missing=0.0,
        )
        maint_field, maint_found = _extract_labeled_money(
            doc,
            lines,
            [
                r"Maintenance\s*Fee\s*[:\-]\s*\$?([\d,]+\.\d{2})",
                r"Service\s*Fee\s*[:\-]\s*\$?([\d,]+\.\d{2})",
            ],
            default_if_missing=0.0,
        )

        # Populate Misc & Services Corrigo buckets from summary charges if not already in unified table
        if misc_entries:
            trip_val_from_misc = round(sum(m.amount for m in misc_entries if "trip" in m.description.lower() or "travel" in m.description.lower()), 2)
            freight_val_from_misc = round(sum(m.amount for m in misc_entries if "freight" in m.description.lower() or "shipping" in m.description.lower()), 2)
            if not trip_found and trip_val_from_misc > 0:
                trip_field = ExtractedField(value=trip_val_from_misc, confidence=0.94, bbox=misc_entries[0].bbox)
            if not freight_found and freight_val_from_misc > 0:
                freight_field = ExtractedField(value=freight_val_from_misc, confidence=0.94, bbox=misc_entries[0].bbox)
        else:
            if (trip_field.value or 0) > 0:
                misc_entries.append(
                    CorrigoLineItem(
                        bucket="Misc",
                        description="Trip Charge-Interior",
                        quantity=1.0,
                        rate=float(trip_field.value),
                        amount=float(trip_field.value),
                        confidence=trip_field.confidence,
                        bbox=trip_field.bbox,
                    )
                )
            if (freight_field.value or 0) > 0:
                misc_entries.append(
                    CorrigoLineItem(
                        bucket="Misc",
                        description="Freight",
                        quantity=1.0,
                        rate=float(freight_field.value),
                        amount=float(freight_field.value),
                        confidence=freight_field.confidence,
                        bbox=freight_field.bbox,
                    )
                )

        if services_entries:
            if not maint_found:
                svc_sum = round(sum(s.amount for s in services_entries), 2)
                maint_field = ExtractedField(value=svc_sum, confidence=0.94, bbox=services_entries[0].bbox)
        elif (maint_field.value or 0) > 0:
            services_entries.append(
                CorrigoLineItem(
                    bucket="Services",
                    description="Maintenance Fee",
                    quantity=1.0,
                    rate=float(maint_field.value),
                    amount=float(maint_field.value),
                    confidence=maint_field.confidence,
                    bbox=maint_field.bbox,
                )
            )

        misc_sum = round(sum(m.amount for m in misc_entries), 2)
        services_sum = round(sum(s.amount for s in services_entries), 2)
        misc_total_field = ExtractedField(
            value=misc_sum,
            confidence=0.94 if misc_entries else 0.7,
            bbox=misc_entries[0].bbox if misc_entries else None,
            source_text=f"{len(misc_entries)} misc entry/entries",
        )
        services_total_field = ExtractedField(
            value=services_sum,
            confidence=0.94 if services_entries else 0.7,
            bbox=services_entries[0].bbox if services_entries else None,
            source_text=f"{len(services_entries)} service entry/entries",
        )

        # Subtotal & Tax: default_if_missing=None so we can distinguish "missing tax" from explicit 0.00
        subtotal_field, subtotal_found = _extract_labeled_money(
            doc,
            lines,
            [r"Sub\s*total\s*[:\-]\s*\$?([\d,]+\.\d{2})"],
            default_if_missing=None,
        )
        if not subtotal_found:
            calc_sub = round(labor_sum + materials_sum + misc_sum + services_sum, 2)
            subtotal_field = ExtractedField(
                value=calc_sub,
                confidence=0.85 if (labor_entries or material_entries or misc_entries or services_entries) else 0.0,
                source_text="Calculated from extracted line items",
            )

        tax_field, tax_found = _extract_labeled_money(
            doc,
            lines,
            [
                r"(?:Sales\s*)?Tax(?:es)?\s*[:\-]\s*\$?([\d,]+\.\d{2})",
                r"(?:GST|VAT)\s*[:\-]\s*\$?([\d,]+\.\d{2})",
            ],
            default_if_missing=None,
        )
        if not tax_found:
            tax_field.confidence = 0.0
            tax_field.note = "Tax line not found on PDF; confirm whether absent or 0.00."

        total_field, total_found = _extract_labeled_money(
            doc,
            lines,
            [
                r"Invoice\s*Total\s*[:\-]\s*\$?([\d,]+\.\d{2})",
                r"Grand\s*Total\s*[:\-]\s*\$?([\d,]+\.\d{2})",
                r"Total\s*(?:Due|Amount)\s*[:\-]\s*\$?([\d,]+\.\d{2})",
            ],
            default_if_missing=None,
        )
        if not total_found:
            total_field.confidence = 0.0

        warnings: list[str] = []
        if filename_contains_wo(pdf_path.name):
            warnings.append(f"PDF filename '{pdf_path.name}' contains 'WO'.")
        if not tax_found:
            warnings.append("Tax line missing on PDF — requires confirmation (absent or 0.00).")

        return ExtractedInvoiceData(
            pdf_id=resolved_id,
            pdf_filename=pdf_path.name,
            pdf_path=str(pdf_path),
            page_count=page_count,
            customer_name=customer_field,
            service_location=service_loc_field,
            terms=terms_field,
            po_number=po_field,
            work_order_number=wo_field,
            job_service_date=service_date_field,
            invoice_date=invoice_date_field,
            invoice_number=inv_num_field,
            work_description=work_desc_field,
            completion_notes=completion_notes_field,
            labor_entries=labor_entries,
            material_entries=material_entries,
            misc_entries=misc_entries,
            services_entries=services_entries,
            labor_total=labor_total_field,
            materials_total=materials_total_field,
            misc_total=misc_total_field,
            services_total=services_total_field,
            trip_charge=trip_field,
            freight=freight_field,
            maintenance_fee=maint_field,
            subtotal=subtotal_field,
            tax=tax_field,
            invoice_total=total_field,
            tax_explicit_zero_or_absent=tax_found,
            extraction_warnings=warnings,
        )


def render_pdf_page_png(pdf_path: Path, page_num: int = 1, zoom: float = 2.0) -> bytes:
    """Render a PDF page to PNG bytes for the split-screen verification UI."""
    with fitz.open(pdf_path) as doc:
        if page_num < 1 or page_num > len(doc):
            raise ValueError(f"Page {page_num} out of range (1..{len(doc)})")
        page = doc[page_num - 1]
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
        return pix.tobytes("png")
