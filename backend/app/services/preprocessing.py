"""Structure-aware preprocessing, section parsing, table formatting, and FAQ extraction."""

from __future__ import annotations

import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

_SECTION_RE = re.compile(r"^Section\s+(\d+(?:\.\d+)*)\s*:\s*(.+)$")
_SUBSECTION_RE = re.compile(r"^(\d+\.\d+)\s+([A-Z][^\n]+)$")
_FAQ_RE = re.compile(r"^(Q\d{3})\s*:\s*(.+)$")
_TOC_LINK_RE = re.compile(r"^[•\-\*]?\s*\[Section\s+\d+:.*\]\(#section-\d+\)\s*$")
_BULLET_RE = re.compile(r"^[•\-\*]\s+(.+)$")
_NUMBERED_RE = re.compile(r"^\d+\.\s+(.+)$")
_FAQ_SUFFIX_RE = re.compile(
    r"\s*\([^)]*\b(?:query|case|item|inquiry|ticket|question|ref)\s+\d+\)\s*$",
    re.IGNORECASE,
)
_HEADER_META_RE = re.compile(
    r"^(?:Document Code|Effective Date|Issuing Authority|Classification)\s*:",
    re.IGNORECASE,
)


def clean_inline_markdown(text: str) -> str:
    """Remove literal markdown bold/code markers embedded inside PDF text without altering values."""
    text = text.replace("**", "")
    text = text.replace("`", "")
    # Collapse repeated horizontal spaces while keeping newlines intact.
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def format_table_as_text(headers: list[str], rows: list[list[str]]) -> str:
    """Convert extracted table headers and rows into a readable, embedding-friendly representation."""
    if not headers or not rows:
        return ""
    clean_headers = [clean_inline_markdown(h) for h in headers]
    lines = [" | ".join(clean_headers)]
    for row in rows:
        padded = list(row) + [""] * max(0, len(clean_headers) - len(row))
        clean_row = [clean_inline_markdown(c) for c in padded[: len(clean_headers)]]
        lines.append(" | ".join(clean_row))
    return "\n".join(lines)


def _strip_page1_preamble(lines: list[str]) -> list[str]:
    """Remove the Page 1 title block, metadata lines, and placeholder TOC before Section 1."""
    for idx, line in enumerate(lines):
        if _SECTION_RE.match(line.strip()):
            return lines[idx:]
    # Fallback: just strip TOC links and header metadata lines
    return [
        ln
        for ln in lines
        if not _TOC_LINK_RE.match(ln.strip())
        and ln.strip().lower() != "table of contents"
        and not _HEADER_META_RE.match(ln.strip())
    ]


def _reflow_lines(lines: list[str]) -> list[str]:
    """Join wrapped PDF lines belonging to the same paragraph, bullet, or FAQ answer."""
    merged: list[str] = []
    for raw_line in lines:
        line = clean_inline_markdown(raw_line)
        if not line:
            continue
        if _TOC_LINK_RE.match(line):
            continue

        is_structural = bool(
            _SECTION_RE.match(line)
            or _SUBSECTION_RE.match(line)
            or _FAQ_RE.match(line)
            or _BULLET_RE.match(line)
            or _NUMBERED_RE.match(line)
        )
        if is_structural or not merged:
            merged.append(line)
            continue

        prev = merged[-1]
        # Don't merge into a heading, subsection title, or FAQ question line.
        if _SECTION_RE.match(prev) or _SUBSECTION_RE.match(prev):
            merged.append(line)
            continue
        if _FAQ_RE.match(prev):
            # Only join continuation of the FAQ question itself (e.g., wrapped trailing "(... case 1)").
            if not re.search(r"\)\s*$", prev) and re.search(r"\)\s*$", line) and len(line) <= 60:
                merged[-1] = f"{prev} {line}"
                continue
            merged.append(line)
            continue

        # De-hyphenate words split cleanly across line breaks (e.g., "trans- action").
        if prev.endswith("-") and len(prev) > 1 and prev[-2].isalpha() and line[0].islower():
            merged[-1] = prev[:-1] + line
        else:
            merged[-1] = f"{prev} {line}"

    return merged


def _build_table_text_lookup(tables: list[dict[str, Any]]) -> set[str]:
    """Collect normalized cell strings on a page so inline duplicate table lines can be skipped."""
    tokens: set[str] = set()
    for tbl in tables:
        for h in tbl.get("headers", []):
            ch = clean_inline_markdown(h)
            if ch:
                tokens.add(ch)
        for row in tbl.get("rows", []):
            for c in row:
                cc = clean_inline_markdown(c)
                if cc:
                    tokens.add(cc)
    return tokens


def _filter_raw_table_lines(lines: list[str], tables: list[dict[str, Any]]) -> list[str]:
    """Remove raw flattened cell lines that belong to structured pdfplumber tables on the same page."""
    if not tables:
        return lines

    table_tokens = _build_table_text_lookup(tables)
    # Build individual wrapped fragments from multi-line table cells too.
    fragment_tokens: set[str] = set(table_tokens)
    for tok in list(table_tokens):
        for part in tok.split():
            if len(part) > 2:
                fragment_tokens.add(part)

    filtered: list[str] = []
    i = 0
    n = len(lines)
    while i < n:
        line = clean_inline_markdown(lines[i])
        if not line:
            i += 1
            continue
        # Never filter section headings, subsections, bullets, numbered items, or FAQs.
        if (
            _SECTION_RE.match(line)
            or _SUBSECTION_RE.match(line)
            or _FAQ_RE.match(line)
            or _BULLET_RE.match(line)
            or _NUMBERED_RE.match(line)
        ):
            filtered.append(line)
            i += 1
            continue

        if line in table_tokens:
            # Skip consecutive lines that match exact table cells.
            i += 1
            continue

        # Handle cells that PyMuPDF wrapped across 2 lines (e.g., "Executive Tier (Income >" / "₹1.5L/mo)").
        if i + 1 < n:
            next_line = clean_inline_markdown(lines[i + 1])
            joined = f"{line} {next_line}".strip()
            if joined in table_tokens:
                i += 2
                continue

        filtered.append(line)
        i += 1

    return filtered


def _finalize_section(section: dict[str, Any]) -> dict[str, Any]:
    """Attach a normalized FAQ list and ensure clean block ordering inside a section."""
    blocks: list[dict[str, Any]] = section.get("blocks", [])
    # Deduplicate identical continuation tables merged into a single table block when headers match.
    merged_blocks: list[dict[str, Any]] = []
    for block in blocks:
        if (
            block["content_type"] == "table"
            and merged_blocks
            and merged_blocks[-1]["content_type"] == "table"
            and block.get("is_continuation")
            and block.get("headers") == merged_blocks[-1].get("headers")
        ):
            prev = merged_blocks[-1]
            prev["rows"].extend(block["rows"])
            prev["text"] = format_table_as_text(prev["headers"], prev["rows"])
            prev["page_end"] = max(prev["page_end"], block["page_end"])
        else:
            merged_blocks.append(block)

    section["blocks"] = merged_blocks
    section["text"] = "\n\n".join(b["text"] for b in merged_blocks if b.get("text"))
    return section


def _deduplicate_faqs(faq_blocks: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Collapse exact duplicate FAQ Q&A templates (different audit IDs only) while preserving source Q IDs."""
    canonical: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    duplicate_count = 0

    for block in faq_blocks:
        question_norm = _FAQ_SUFFIX_RE.sub("", block.get("question", "")).strip()
        answer_lines = block.get("answer_lines", [])
        # Collect the prose answer lines before the boilerplate audit bullet lines.
        prose_parts: list[str] = []
        for al in answer_lines:
            if _BULLET_RE.match(al):
                break
            prose_parts.append(al)
        core_answer = " ".join(prose_parts).strip()
        # Strip trailing "[Reference ...]" containing variable clause numbers (e.g. PL-REG-001).
        core_answer = re.sub(r"\s*\[Reference[^\]]+\]\.?\s*", " ", core_answer).strip()
        core_answer = re.sub(r"\s+", " ", core_answer)
        key = f"{question_norm.lower()}||{core_answer.lower()}"

        if key in canonical:
            duplicate_count += 1
            existing = canonical[key]
            existing["duplicate_q_ids"].append(block["faq_id"])
            existing["page_end"] = max(existing["page_end"], block["page_end"])
        else:
            canonical_block = {
                **block,
                "question_clean": question_norm,
                "core_answer": core_answer,
                "duplicate_q_ids": [block["faq_id"]],
                "text": f"Q: {question_norm}\nA: {core_answer}",
            }
            canonical[key] = canonical_block
            order.append(key)

    return [canonical[k] for k in order], duplicate_count


def _assign_page_tables_to_sections(
    page_tables: list[dict[str, Any]],
    page_blocks: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Estimate which section header vertically precedes each table on a page using PyMuPDF block bboxes."""
    if not page_tables:
        return []
    # Collect (y_top, section_id, section_title) for all Section headers on this page.
    sec_markers: list[tuple[float, str, str]] = []
    for blk in page_blocks:
        btext = blk.get("text", "").strip()
        first_line = btext.splitlines()[0].strip() if btext else ""
        m = _SECTION_RE.match(first_line)
        if m and "." not in m.group(1):
            y_top = float(blk["bbox"][1])
            sec_markers.append((y_top, m.group(1), m.group(2).strip()))
    sec_markers.sort(key=lambda x: x[0])

    assigned: list[dict[str, Any]] = []
    for tbl in page_tables:
        tbl_copy = dict(tbl)
        target_sec_id: str | None = None
        bbox = tbl.get("bbox")
        if bbox and sec_markers:
            tbl_top = float(bbox[1])
            for y_top, sid, _ in sec_markers:
                if y_top <= tbl_top + 4.0:
                    target_sec_id = sid
        tbl_copy["target_section_id"] = target_sec_id
        assigned.append(tbl_copy)
    return assigned


def preprocess_document(raw_doc: dict[str, Any]) -> dict[str, Any]:
    """Parse an extracted PDF dict into structured sections, subsections, paragraphs, lists, tables, and FAQs."""
    source_file = raw_doc["source_file"]
    doc_meta = raw_doc["document_metadata"]
    pages = raw_doc["pages"]

    sections: list[dict[str, Any]] = []
    current_section: dict[str, Any] | None = None
    current_subsection: str = ""
    current_faq: dict[str, Any] | None = None

    def flush_faq() -> None:
        nonlocal current_faq
        if current_faq is not None and current_section is not None:
            current_section["blocks"].append(current_faq)
            current_faq = None

    def start_section(section_id: str, title: str, page_number: int) -> None:
        nonlocal current_section, current_subsection
        flush_faq()
        if current_section is not None:
            sections.append(_finalize_section(current_section))
        current_subsection = ""
        current_section = {
            "section_id": section_id,
            "section_title": title.strip(),
            "page_start": page_number,
            "page_end": page_number,
            "blocks": [],
        }

    for page in pages:
        page_number = page["page_number"]
        raw_lines = (page.get("content") or "").splitlines()
        if page_number == 1:
            raw_lines = _strip_page1_preamble(raw_lines)

        # Track the active section at the start of this page (for continuation tables above the first heading).
        page_start_section = current_section

        page_tables_raw = page.get("tables") or []
        page_tables = _assign_page_tables_to_sections(page_tables_raw, page.get("blocks") or [])
        lines_no_tables = _filter_raw_table_lines(raw_lines, page_tables)
        cleaned_lines = _reflow_lines(lines_no_tables)

        list_buffer: list[str] = []

        def flush_list() -> None:
            nonlocal list_buffer
            if list_buffer and current_section is not None:
                current_section["blocks"].append(
                    {
                        "content_type": "list",
                        "subsection": current_subsection,
                        "page_start": page_number,
                        "page_end": page_number,
                        "text": "\n".join(list_buffer),
                    }
                )
                list_buffer = []

        for line in cleaned_lines:
            sec_match = _SECTION_RE.match(line)
            if sec_match:
                flush_list()
                sec_num, sec_title = sec_match.group(1), sec_match.group(2).strip()
                # Subsection formatted as "Section 6.1: Part-Prepayment Terms"
                if "." in sec_num and current_section is not None and current_section["section_id"].split(".")[0] == sec_num.split(".")[0]:
                    flush_faq()
                    current_subsection = f"{sec_num} {sec_title}"
                    current_section["page_end"] = max(current_section["page_end"], page_number)
                    continue
                start_section(sec_num, sec_title, page_number)
                continue

            sub_match = _SUBSECTION_RE.match(line)
            if sub_match and current_section is not None:
                flush_list()
                flush_faq()
                current_subsection = f"{sub_match.group(1)} {sub_match.group(2).strip()}"
                current_section["page_end"] = max(current_section["page_end"], page_number)
                continue

            faq_match = _FAQ_RE.match(line)
            if faq_match:
                flush_list()
                flush_faq()
                if current_section is None:
                    start_section("FAQ", "Frequently Asked Questions", page_number)
                current_section["page_end"] = max(current_section["page_end"], page_number)
                current_faq = {
                    "content_type": "faq",
                    "faq_id": faq_match.group(1),
                    "question": faq_match.group(2).strip(),
                    "answer_lines": [],
                    "subsection": current_subsection,
                    "page_start": page_number,
                    "page_end": page_number,
                    "text": "",
                }
                continue

            if current_section is None:
                start_section("0", "Overview", page_number)

            current_section["page_end"] = max(current_section["page_end"], page_number)

            if current_faq is not None:
                current_faq["answer_lines"].append(line)
                current_faq["page_end"] = max(current_faq["page_end"], page_number)
                continue

            if _BULLET_RE.match(line) or _NUMBERED_RE.match(line):
                list_buffer.append(line)
            else:
                flush_list()
                current_section["blocks"].append(
                    {
                        "content_type": "paragraph",
                        "subsection": current_subsection,
                        "page_start": page_number,
                        "page_end": page_number,
                        "text": line,
                    }
                )

        flush_list()

        # Attach structured tables extracted by pdfplumber to their exact owning section.
        if page_tables:
            flush_faq()
            sec_by_id: dict[str, dict[str, Any]] = {
                str(s["section_id"]): s for s in sections
            }
            if current_section is not None:
                sec_by_id[str(current_section["section_id"])] = current_section
            for tbl in page_tables:
                table_text = format_table_as_text(tbl["headers"], tbl["rows"])
                if not table_text:
                    continue
                target_id = tbl.get("target_section_id")
                if target_id and target_id in sec_by_id:
                    target_section = sec_by_id[target_id]
                elif target_id is None and page_start_section is not None:
                    target_section = page_start_section
                else:
                    target_section = current_section
                if target_section is None:
                    continue
                target_section["blocks"].append(
                    {
                        "content_type": "table",
                        "subsection": "",
                        "headers": tbl["headers"],
                        "rows": tbl["rows"],
                        "is_continuation": tbl.get("is_continuation", False),
                        "page_start": page_number,
                        "page_end": page_number,
                        "text": table_text,
                    }
                )
                target_section["page_end"] = max(target_section["page_end"], page_number)

    flush_faq()
    if current_section is not None:
        sections.append(_finalize_section(current_section))

    # Deduplicate repeated FAQ templates within FAQ sections to prevent top-K crowding.
    total_faqs_raw = 0
    total_faqs_unique = 0
    total_faqs_deduped = 0
    for section in sections:
        faq_blocks = [b for b in section["blocks"] if b["content_type"] == "faq"]
        if not faq_blocks:
            continue
        other_blocks = [b for b in section["blocks"] if b["content_type"] != "faq"]
        unique_faqs, deduped = _deduplicate_faqs(faq_blocks)
        total_faqs_raw += len(faq_blocks)
        total_faqs_unique += len(unique_faqs)
        total_faqs_deduped += deduped
        section["blocks"] = other_blocks + unique_faqs
        section["text"] = "\n\n".join(b["text"] for b in section["blocks"] if b.get("text"))

    logger.info(
        "Preprocessed %s: %d sections, %d FAQs (%d unique, %d duplicate templates collapsed)",
        source_file,
        len(sections),
        total_faqs_raw,
        total_faqs_unique,
        total_faqs_deduped,
    )

    return {
        "source_file": source_file,
        "document_title": raw_doc["document_title"],
        "document_metadata": doc_meta,
        "sections": sections,
        "stats": {
            "page_count": len(pages),
            "section_count": len(sections),
            "faq_raw_count": total_faqs_raw,
            "faq_unique_count": total_faqs_unique,
            "faq_duplicates_collapsed": total_faqs_deduped,
            "table_count": sum(
                1 for s in sections for b in s["blocks"] if b["content_type"] == "table"
            ),
        },
        "warnings": raw_doc.get("warnings", []),
    }
