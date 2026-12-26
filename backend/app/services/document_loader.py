"""PDF document loading and extraction using PyMuPDF with pdfplumber table fallback."""

from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path
from typing import Any

import pdfplumber
import pymupdf

logger = logging.getLogger(__name__)

# pdfplumber extracts the Indian Rupee symbol (₹) glyph in these PDFs as lowercase 'n' before digits.
_PDFPLUMBER_RUPEE_RE = re.compile(r"(?<![A-Za-z])n(?=\d)")
# PyMuPDF extracts the Indian Rupee symbol (₹) glyph in these PDFs as uppercase 'I' before digits.
_PYMUPDF_RUPEE_RE = re.compile(r"(?<![A-Za-z])I(?=\d)")

MIN_PAGE_CHAR_THRESHOLD = 50


def normalize_rupee_glyph(text: str, source: str = "pymupdf") -> str:
    """Replace font-encoded Rupee glyph artifacts with the canonical '₹' symbol."""
    if not text:
        return text
    if source == "pdfplumber":
        return _PDFPLUMBER_RUPEE_RE.sub("₹", text)
    return _PYMUPDF_RUPEE_RE.sub("₹", text)


def compute_file_sha256(file_path: Path) -> str:
    """Compute SHA-256 hex digest of a file for idempotent ingestion tracking."""
    digest = hashlib.sha256()
    with file_path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _clean_cell(cell: Any) -> str:
    if cell is None:
        return ""
    text = str(cell).replace("\n", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return normalize_rupee_glyph(text, source="pdfplumber")


def _normalize_table(raw_table: list[list[Any]]) -> list[list[str]]:
    rows: list[list[str]] = []
    for raw_row in raw_table:
        row = [_clean_cell(c) for c in raw_row]
        if any(cell for cell in row):
            rows.append(row)
    return rows


def _looks_like_continuation_row(
    current_first_row: list[str],
    previous_header: list[str] | None,
) -> bool:
    """Detect a table fragment continuing onto the next page without repeating its header row."""
    if not previous_header or len(current_first_row) != len(previous_header):
        return False
    norm_curr = [c.lower().strip() for c in current_first_row]
    norm_prev = [c.lower().strip() for c in previous_header]
    if norm_curr == norm_prev:
        return False
    # Continuation rows typically contain IDs/codes, currency values, percentages, or TAT strings.
    joined = " ".join(current_first_row)
    if re.search(r"[₹%\d]", joined):
        return True
    # Known data row prefixes across FinBase PDFs.
    first_cell = current_first_row[0].lower()
    data_hints = (
        "fixed deposit",
        "large cap",
        "overnight liquid",
        "24k digital",
        "mobile app vapt",
        "database access",
        "data in transit",
        "upi & imps",
        "neft & rtgs",
        "account closure",
        "atm balance",
    )
    return any(first_cell.startswith(hint) for hint in data_hints)


def _extract_page_tables(
    pdfplumber_page: pdfplumber.page.Page,
    page_number: int,
    last_table_header: list[str] | None,
) -> tuple[list[dict[str, Any]], list[str] | None, list[str]]:
    """Extract tables from a single page using pdfplumber and handle cross-page continuations."""
    warnings: list[str] = []
    extracted_tables: list[dict[str, Any]] = []
    current_header = last_table_header

    try:
        raw_tables = pdfplumber_page.extract_tables() or []
    except Exception as exc:  # pragma: no cover - defensive logging
        msg = f"pdfplumber table extraction failed on page {page_number}: {exc}"
        logger.warning(msg)
        return [], current_header, [msg]

    for idx, raw_table in enumerate(raw_tables):
        rows = _normalize_table(raw_table)
        if not rows:
            continue

        is_continuation = False
        header: list[str]
        data_rows: list[list[str]]

        if _looks_like_continuation_row(rows[0], current_header):
            is_continuation = True
            header = list(current_header)  # type: ignore[arg-type]
            data_rows = rows
        else:
            header = rows[0]
            data_rows = rows[1:]
            current_header = header

        if not data_rows:
            warnings.append(
                f"Table {idx} on page {page_number} has a header row but no data rows."
            )
            continue

        bbox = None
        try:
            table_objs = pdfplumber_page.find_tables()
            if idx < len(table_objs):
                bbox = list(table_objs[idx].bbox)
        except Exception:
            bbox = None

        extracted_tables.append(
            {
                "table_index": idx,
                "page_number": page_number,
                "headers": header,
                "rows": data_rows,
                "is_continuation": is_continuation,
                "bbox": bbox,
            }
        )

    return extracted_tables, current_header, warnings


def extract_document_metadata_from_text(page1_text: str, source_file: str) -> dict[str, Any]:
    """Extract title and identifying metadata fields from Page 1 text."""
    lines = [ln.strip() for ln in page1_text.splitlines() if ln.strip()]
    title_parts: list[str] = []
    metadata: dict[str, Any] = {
        "source_file": source_file,
        "document_code": "",
        "effective_date": "",
        "issuing_authority": "",
        "classification": "",
    }

    meta_patterns = {
        "document_code": re.compile(r"^Document Code:\s*(.+)$", re.IGNORECASE),
        "effective_date": re.compile(r"^Effective Date:\s*(.+)$", re.IGNORECASE),
        "issuing_authority": re.compile(r"^Issuing Authority:\s*(.+)$", re.IGNORECASE),
        "classification": re.compile(r"^Classification:\s*(.+)$", re.IGNORECASE),
    }

    collecting_title = True
    for line in lines[:12]:
        matched_meta = False
        for key, pat in meta_patterns.items():
            m = pat.match(line)
            if m:
                metadata[key] = m.group(1).strip()
                collecting_title = False
                matched_meta = True
                break
        if matched_meta:
            continue
        if line.lower().startswith("table of contents") or re.match(r"^Section\s+\d+:", line):
            collecting_title = False
            continue
        if collecting_title:
            title_parts.append(line)

    metadata["document_title"] = " ".join(title_parts).strip() or source_file
    return metadata


def infer_category(source_file: str, document_code: str, document_title: str) -> str:
    """Derive a consistent canonical category slug from document identifiers."""
    code_upper = (document_code or "").upper()
    title_lower = (document_title or "").lower()

    if "FDW" in code_upper or "fixed deposit" in title_lower or "wealth" in title_lower:
        return "fixed_deposits_wealth"
    if "PAY" in code_upper or "upi" in title_lower or "payment" in title_lower:
        return "payments_upi"
    if "-CC-" in code_upper or "credit card" in title_lower:
        return "credit_cards"
    if "SAV" in code_upper or "savings" in title_lower:
        return "savings_accounts"
    if "-PL-" in code_upper or "personal loan" in title_lower:
        return "personal_loans"
    if "KYC" in code_upper or "SEC" in code_upper or "security" in title_lower:
        return "kyc_security"

    fallback_map = {
        "sample_1.pdf": "fixed_deposits_wealth",
        "sample_2.pdf": "payments_upi",
        "sample_3.pdf": "credit_cards",
        "sample_4.pdf": "savings_accounts",
        "sample_5.pdf": "personal_loans",
        "sample_6.pdf": "kyc_security",
    }
    return fallback_map.get(source_file, "general")


def load_pdf(pdf_path: Path) -> dict[str, Any]:
    """Load and extract a single PDF document with PyMuPDF primary and pdfplumber table fallback."""
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF file not found: {pdf_path}")

    source_file = pdf_path.name
    file_hash = compute_file_sha256(pdf_path)
    warnings: list[str] = []
    pages: list[dict[str, Any]] = []
    last_table_header: list[str] | None = None

    logger.info("Loading PDF: %s", source_file)
    with pymupdf.open(pdf_path) as doc, pdfplumber.open(pdf_path) as pdoc:
        pdf_internal_meta = dict(doc.metadata or {})
        page_count = len(doc)

        for idx in range(page_count):
            page_number = idx + 1
            page = doc[idx]
            ppage = pdoc.pages[idx]

            raw_text = page.get_text("text") or ""
            used_fallback = False

            if len(raw_text.strip()) < MIN_PAGE_CHAR_THRESHOLD:
                fallback_text = ppage.extract_text() or ""
                if len(fallback_text.strip()) > len(raw_text.strip()):
                    raw_text = normalize_rupee_glyph(fallback_text, source="pdfplumber")
                    used_fallback = True
                    warnings.append(
                        f"Page {page_number} had low PyMuPDF text; used pdfplumber text fallback."
                    )
                else:
                    warnings.append(
                        f"Page {page_number} has suspiciously low text ({len(raw_text.strip())} chars)."
                    )
            else:
                raw_text = normalize_rupee_glyph(raw_text, source="pymupdf")

            # Extract text blocks for layout awareness.
            raw_blocks = page.get_text("blocks") or []
            blocks: list[dict[str, Any]] = []
            for b in raw_blocks:
                if len(b) >= 7 and b[6] == 0:  # text block
                    btext = normalize_rupee_glyph(str(b[4]).strip(), source="pymupdf")
                    if btext:
                        blocks.append(
                            {
                                "bbox": [round(float(b[0]), 2), round(float(b[1]), 2), round(float(b[2]), 2), round(float(b[3]), 2)],
                                "text": btext,
                            }
                        )

            tables, last_table_header, table_warnings = _extract_page_tables(
                ppage, page_number, last_table_header
            )
            warnings.extend(table_warnings)

            pages.append(
                {
                    "page_number": page_number,
                    "content": raw_text,
                    "blocks": blocks,
                    "tables": tables,
                    "used_text_fallback": used_fallback,
                }
            )

    page1_text = pages[0]["content"] if pages else ""
    doc_meta = extract_document_metadata_from_text(page1_text, source_file)
    doc_meta["category"] = infer_category(
        source_file,
        doc_meta.get("document_code", ""),
        doc_meta.get("document_title", ""),
    )
    doc_meta["pdf_internal_metadata"] = pdf_internal_meta
    doc_meta["page_count"] = len(pages)
    doc_meta["file_hash"] = file_hash

    if warnings:
        logger.warning("%s produced %d extraction warning(s)", source_file, len(warnings))

    return {
        "source_file": source_file,
        "document_title": doc_meta["document_title"],
        "document_metadata": doc_meta,
        "pages": pages,
        "warnings": warnings,
    }


def discover_pdfs(data_dir: Path) -> list[Path]:
    """Discover all PDF files in the configured data directory in deterministic order."""
    if not data_dir.exists():
        raise FileNotFoundError(f"Data directory does not exist: {data_dir}")
    pdf_files = sorted(data_dir.glob("*.pdf"))
    if not pdf_files:
        logger.warning("No PDF files found in %s", data_dir)
    return pdf_files


def load_all_pdfs(data_dir: Path) -> list[dict[str, Any]]:
    """Load and extract all PDF files discovered in data_dir."""
    pdf_files = discover_pdfs(data_dir)
    documents: list[dict[str, Any]] = []
    for pdf_path in pdf_files:
        documents.append(load_pdf(pdf_path))
    logger.info("Loaded %d PDF document(s) from %s", len(documents), data_dir)
    return documents
