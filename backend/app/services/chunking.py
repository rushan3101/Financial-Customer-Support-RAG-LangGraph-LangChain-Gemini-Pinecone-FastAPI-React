"""Section-aware document chunking returning LangChain Document objects."""

from __future__ import annotations

import hashlib
import logging
from typing import Any

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

logger = logging.getLogger(__name__)


def build_chunk_id(source_file: str, section_id: str, chunk_index: int, content: str) -> str:
    """Generate a stable, deterministic chunk ID from source, section, index, and content hash."""
    stem = source_file.replace(".pdf", "")
    digest = hashlib.sha256(
        f"{source_file}|{section_id}|{chunk_index}|{content}".encode("utf-8")
    ).hexdigest()[:10]
    safe_section = section_id.replace(".", "_")
    return f"{stem}_sec{safe_section}_c{chunk_index:03d}_{digest}"


def format_chunk_text(
    document_title: str,
    category: str,
    section_id: str,
    section_title: str,
    content: str,
    subsection: str = "",
) -> str:
    """Prepend compact contextual header to chunk text for standalone readability and retrieval."""
    header_lines = [
        f"Document: {document_title}",
        f"Category: {category}",
        f"Section: Section {section_id}: {section_title}",
    ]
    if subsection:
        header_lines.append(f"Subsection: {subsection}")
    return "\n".join(header_lines) + "\n\nContent:\n" + content.strip()


def _make_document(
    *,
    source_file: str,
    document_title: str,
    document_code: str,
    category: str,
    section_id: str,
    section_title: str,
    subsection: str,
    page_start: int,
    page_end: int,
    chunk_index: int,
    content_type: str,
    raw_content: str,
) -> Document:
    text = format_chunk_text(
        document_title=document_title,
        category=category,
        section_id=section_id,
        section_title=section_title,
        subsection=subsection,
        content=raw_content,
    )
    chunk_id = build_chunk_id(source_file, section_id, chunk_index, raw_content)
    metadata: dict[str, Any] = {
        "chunk_id": chunk_id,
        "source_file": source_file,
        "document_title": document_title,
        "document_code": document_code,
        "category": category,
        "section_id": str(section_id),
        "section_title": section_title,
        "subsection": subsection or "",
        "page_start": int(page_start),
        "page_end": int(page_end),
        "chunk_index": int(chunk_index),
        "content_type": content_type,
    }
    return Document(id=chunk_id, page_content=text, metadata=metadata)


def _split_table_preserving_header(
    headers: list[str],
    rows: list[list[str]],
    max_body_chars: int,
) -> list[str]:
    """Split a large table into row groups while repeating the header row on every chunk."""
    header_line = " | ".join(headers)
    formatted_rows = [" | ".join(r) for r in rows]
    full_table = "\n".join([header_line] + formatted_rows)
    if len(full_table) <= max_body_chars:
        return [full_table]

    parts: list[str] = []
    current_rows: list[str] = []
    current_len = len(header_line)

    for row_line in formatted_rows:
        added = len(row_line) + 1
        if current_rows and current_len + added > max_body_chars:
            parts.append("\n".join([header_line] + current_rows))
            current_rows = [row_line]
            current_len = len(header_line) + added
        else:
            current_rows.append(row_line)
            current_len += added

    if current_rows:
        parts.append("\n".join([header_line] + current_rows))
    return parts


def chunk_document(
    preprocessed_doc: dict[str, Any],
    chunk_size: int = 1000,
    chunk_overlap: int = 150,
) -> list[Document]:
    """Convert a preprocessed document into section-aware LangChain Document chunks."""
    source_file = preprocessed_doc["source_file"]
    doc_title = preprocessed_doc["document_title"]
    doc_meta = preprocessed_doc["document_metadata"]
    doc_code = doc_meta.get("document_code", "")
    category = doc_meta.get("category", "general")

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    chunks: list[Document] = []
    # Reserve space for the contextual header so final chunk stays reasonably sized.
    max_table_body_chars = max(400, chunk_size - 160)

    for section in preprocessed_doc.get("sections", []):
        section_id = str(section["section_id"])
        section_title = section["section_title"]
        section_chunk_index = 0
        blocks = section.get("blocks", [])

        text_buffer: list[str] = []
        text_buffer_types: list[str] = []
        text_buffer_sub: str = ""
        text_buffer_pstart: int = section["page_start"]
        text_buffer_pend: int = section["page_start"]

        def flush_text_buffer() -> None:
            nonlocal text_buffer, text_buffer_types, section_chunk_index
            if not text_buffer:
                return
            combined = "\n\n".join(text_buffer).strip()
            if len(combined) < 20:
                text_buffer = []
                text_buffer_types = []
                return

            content_type = "list" if all(t == "list" for t in text_buffer_types) else "paragraph"
            splits = splitter.split_text(combined) if len(combined) > chunk_size else [combined]
            for part in splits:
                part_clean = part.strip()
                if len(part_clean) < 20:
                    continue
                chunks.append(
                    _make_document(
                        source_file=source_file,
                        document_title=doc_title,
                        document_code=doc_code,
                        category=category,
                        section_id=section_id,
                        section_title=section_title,
                        subsection=text_buffer_sub,
                        page_start=text_buffer_pstart,
                        page_end=text_buffer_pend,
                        chunk_index=section_chunk_index,
                        content_type=content_type,
                        raw_content=part_clean,
                    )
                )
                section_chunk_index += 1
            text_buffer = []
            text_buffer_types = []

        for block in blocks:
            btype = block["content_type"]
            bsub = block.get("subsection", "")
            bpstart = block.get("page_start", section["page_start"])
            bpend = block.get("page_end", bpstart)

            if btype == "table":
                flush_text_buffer()
                headers = block.get("headers") or []
                rows = block.get("rows") or []
                if headers and rows:
                    table_parts = _split_table_preserving_header(
                        headers, rows, max_body_chars=max_table_body_chars
                    )
                else:
                    table_parts = [block.get("text", "")]
                for tpart in table_parts:
                    if not tpart.strip():
                        continue
                    chunks.append(
                        _make_document(
                            source_file=source_file,
                            document_title=doc_title,
                            document_code=doc_code,
                            category=category,
                            section_id=section_id,
                            section_title=section_title,
                            subsection=bsub,
                            page_start=bpstart,
                            page_end=bpend,
                            chunk_index=section_chunk_index,
                            content_type="table",
                            raw_content=f"Table:\n{tpart.strip()}",
                        )
                    )
                    section_chunk_index += 1
                continue

            if btype == "faq":
                flush_text_buffer()
                faq_text = block.get("text", "").strip()
                if not faq_text:
                    continue
                # Keep each FAQ Q&A pair atomic unless it far exceeds chunk_size.
                faq_parts = [faq_text] if len(faq_text) <= chunk_size * 1.5 else splitter.split_text(faq_text)
                for fpart in faq_parts:
                    chunks.append(
                        _make_document(
                            source_file=source_file,
                            document_title=doc_title,
                            document_code=doc_code,
                            category=category,
                            section_id=section_id,
                            section_title=section_title,
                            subsection=bsub,
                            page_start=bpstart,
                            page_end=bpend,
                            chunk_index=section_chunk_index,
                            content_type="faq",
                            raw_content=fpart.strip(),
                        )
                    )
                    section_chunk_index += 1
                continue

            btext = block.get("text", "").strip()
            if not btext:
                continue
            if text_buffer and bsub != text_buffer_sub:
                flush_text_buffer()
            if not text_buffer:
                text_buffer_sub = bsub
                text_buffer_pstart = bpstart
                text_buffer_pend = bpend
            else:
                text_buffer_pend = max(text_buffer_pend, bpend)
            text_buffer.append(btext)
            text_buffer_types.append(btype)

        flush_text_buffer()

    logger.info("Chunked %s into %d Document chunk(s)", source_file, len(chunks))
    return chunks


def chunk_all_documents(
    preprocessed_docs: list[dict[str, Any]],
    chunk_size: int = 1000,
    chunk_overlap: int = 150,
) -> list[Document]:
    """Chunk a list of preprocessed documents and return the combined list of LangChain Documents."""
    all_chunks: list[Document] = []
    for doc in preprocessed_docs:
        all_chunks.extend(chunk_document(doc, chunk_size=chunk_size, chunk_overlap=chunk_overlap))
    logger.info(
        "Total Document chunks generated across %d documents: %d",
        len(preprocessed_docs),
        len(all_chunks),
    )
    return all_chunks
