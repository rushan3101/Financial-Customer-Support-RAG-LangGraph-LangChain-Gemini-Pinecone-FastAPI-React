"""Unit tests for PDF discovery, extraction, preprocessing, and section-aware chunking."""

from __future__ import annotations

from pathlib import Path

from app.config import ALLOWED_CATEGORIES, ALLOWED_CONTENT_TYPES, get_settings
from app.services.chunking import build_chunk_id, chunk_document
from app.services.document_loader import discover_pdfs, load_pdf, normalize_rupee_glyph
from app.services.preprocessing import preprocess_document


DATA_DIR = get_settings().data_path


def test_discover_all_six_pdfs() -> None:
    pdfs = discover_pdfs(DATA_DIR)
    names = [p.name for p in pdfs]
    assert len(pdfs) == 6
    assert names == [f"sample_{i}.pdf" for i in range(1, 7)]


def test_rupee_glyph_normalization() -> None:
    assert normalize_rupee_glyph("Deposit I1,000 up to I50,00,000", "pymupdf") == "Deposit ₹1,000 up to ₹50,00,000"
    assert normalize_rupee_glyph("Fee n199 + GST, min n10", "pdfplumber") == "Fee ₹199 + GST, min ₹10"
    # Should not alter ordinary English words.
    assert normalize_rupee_glyph("IFSC ISO India net loan", "pymupdf") == "IFSC ISO India net loan"


def test_extract_preprocess_and_chunk_sample_1() -> None:
    raw = load_pdf(DATA_DIR / "sample_1.pdf")
    assert raw["source_file"] == "sample_1.pdf"
    assert raw["document_metadata"]["page_count"] == 25
    assert raw["document_metadata"]["document_code"] == "FB-POL-FDW-2026-V3"
    assert raw["document_metadata"]["category"] == "fixed_deposits_wealth"
    assert all(p["page_number"] == i + 1 for i, p in enumerate(raw["pages"]))
    assert all(len(p["content"].strip()) > 0 for p in raw["pages"])

    preprocessed = preprocess_document(raw)
    stats = preprocessed["stats"]
    assert stats["section_count"] >= 20
    assert stats["table_count"] >= 10
    assert stats["faq_raw_count"] == 100
    assert stats["faq_unique_count"] == 10

    chunks_run_1 = chunk_document(preprocessed, chunk_size=1000, chunk_overlap=150)
    chunks_run_2 = chunk_document(preprocessed, chunk_size=1000, chunk_overlap=150)
    assert len(chunks_run_1) > 0
    # Deterministic chunk IDs across repeated runs (LangChain Document objects).
    assert [d.id for d in chunks_run_1] == [d.id for d in chunks_run_2]

    for doc in chunks_run_1:
        meta = doc.metadata
        assert meta["source_file"] == "sample_1.pdf"
        assert meta["category"] in ALLOWED_CATEGORIES
        assert meta["content_type"] in ALLOWED_CONTENT_TYPES
        assert meta["page_start"] >= 1
        assert meta["page_end"] >= meta["page_start"]
        assert meta["chunk_id"] == doc.id
        assert "Document:" in doc.page_content
        assert "Section:" in doc.page_content

    # Check table chunks retain header context.
    table_chunks = [d for d in chunks_run_1 if d.metadata["content_type"] == "table"]
    assert len(table_chunks) > 0
    assert any(
        "Tenure Bucket" in d.page_content and "Senior Citizen Rate" in d.page_content
        for d in table_chunks
    )

    # Check FAQ chunks keep Q and A together.
    faq_chunks = [d for d in chunks_run_1 if d.metadata["content_type"] == "faq"]
    assert len(faq_chunks) == 10
    for fc in faq_chunks:
        assert "Q:" in fc.page_content and "A:" in fc.page_content


def test_sample_4_and_5_deduplicate_faqs_to_10() -> None:
    for fname in ("sample_4.pdf", "sample_5.pdf"):
        raw = load_pdf(DATA_DIR / fname)
        preprocessed = preprocess_document(raw)
        stats = preprocessed["stats"]
        assert stats["faq_raw_count"] == 100
        assert stats["faq_unique_count"] == 10
        docs = chunk_document(preprocessed, chunk_size=1000, chunk_overlap=150)
        faq_docs = [d for d in docs if d.metadata["content_type"] == "faq"]
        assert len(faq_docs) == 10


def test_deterministic_chunk_id_changes_with_content() -> None:
    id1 = build_chunk_id("sample_1.pdf", "1", 0, "hello world")
    id2 = build_chunk_id("sample_1.pdf", "1", 0, "hello world")
    id3 = build_chunk_id("sample_1.pdf", "1", 0, "hello universe")
    assert id1 == id2
    assert id1 != id3


def test_evaluation_dataset_validates() -> None:
    from app.evaluation.evaluate import validate_dataset

    ok, errors, data = validate_dataset()
    assert ok, f"Evaluation dataset errors: {errors}"
    assert 30 <= len(data) <= 45
