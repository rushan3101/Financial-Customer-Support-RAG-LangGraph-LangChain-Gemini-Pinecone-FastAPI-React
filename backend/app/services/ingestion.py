"""Idempotent PDF ingestion pipeline using LangChain Documents and PineconeVectorStore."""

from __future__ import annotations

import json
import logging
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from langchain_pinecone import PineconeVectorStore
from pinecone import Pinecone, ServerlessSpec

from app.config import EXPECTED_EMBEDDING_DIMENSION, Settings
from app.services.chunking import chunk_document
from app.services.document_loader import discover_pdfs, load_pdf
from app.services.embeddings import EmbeddingService, create_embedding_service
from app.services.preprocessing import preprocess_document

logger = logging.getLogger(__name__)


def load_manifest(manifest_path: Path) -> dict[str, Any]:
    """Load the local ingestion manifest if present, otherwise return an empty structure."""
    if not manifest_path.exists():
        return {"last_ingestion": None, "config": {}, "documents": {}}
    try:
        return json.loads(manifest_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("Could not read manifest %s (%s); starting fresh.", manifest_path, exc)
        return {"last_ingestion": None, "config": {}, "documents": {}}


def save_manifest(manifest_path: Path, manifest: dict[str, Any]) -> None:
    """Persist the ingestion manifest atomically."""
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = manifest_path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp_path.replace(manifest_path)


def _current_chunk_config(settings: Settings) -> dict[str, Any]:
    return {
        "embedding_model": settings.embedding_model,
        "chunk_size": settings.chunk_size,
        "chunk_overlap": settings.chunk_overlap,
        "index_name": settings.pinecone_index_name,
        "namespace": settings.pinecone_namespace,
    }


def _ensure_pinecone_index(pc: Pinecone, settings: Settings) -> Any:
    """Create the Pinecone serverless index if absent, or validate existing index dimension."""
    index_name = settings.pinecone_index_name
    existing_indexes = {idx.name for idx in pc.list_indexes()}

    if index_name not in existing_indexes:
        logger.info(
            "Creating Pinecone index '%s' (dim=%d, metric=cosine, cloud=%s, region=%s)",
            index_name,
            EXPECTED_EMBEDDING_DIMENSION,
            settings.pinecone_cloud,
            settings.pinecone_region,
        )
        pc.create_index(
            name=index_name,
            dimension=EXPECTED_EMBEDDING_DIMENSION,
            metric="cosine",
            spec=ServerlessSpec(
                cloud=settings.pinecone_cloud,
                region=settings.pinecone_region,
            ),
        )
    else:
        desc = pc.describe_index(index_name)
        dim = getattr(desc, "dimension", None)
        if dim is not None and int(dim) != EXPECTED_EMBEDDING_DIMENSION:
            raise ValueError(
                f"Existing Pinecone index '{index_name}' has dimension {dim}, "
                f"expected {EXPECTED_EMBEDDING_DIMENSION}."
            )
        logger.info("Validated existing Pinecone index '%s' (dim=%s)", index_name, dim)

    return pc.Index(index_name)


_RETRY_DELAY_RE = re.compile(r"retry(?: in| after)?\s*(\d+(?:\.\d+)?)\s*s", re.IGNORECASE)


def _upsert_documents_with_retry(
    vector_store: PineconeVectorStore,
    docs: list[Any],
    chunk_ids: list[str],
    batch_size: int = 25,
    max_retries: int = 5,
) -> None:
    """Upsert documents in small batches, retrying transparently on Gemini 429 rate limits."""
    for i in range(0, len(docs), batch_size):
        batch_docs = docs[i : i + batch_size]
        batch_ids = chunk_ids[i : i + batch_size]
        for attempt in range(max_retries + 1):
            try:
                vector_store.add_documents(documents=batch_docs, ids=batch_ids)
                break
            except Exception as exc:
                text = str(exc)
                is_rate_limit = "429" in text or "RESOURCE_EXHAUSTED" in text
                if attempt >= max_retries or not is_rate_limit:
                    raise
                m = _RETRY_DELAY_RE.search(text)
                wait_s = float(m.group(1)) + 3.0 if m else 35.0
                logger.warning(
                    "Embedding rate limit hit (attempt %d/%d). Sleeping %.1fs before retry...",
                    attempt + 1,
                    max_retries,
                    wait_s,
                )
                time.sleep(wait_s)
        # Keep free-tier Gemini embedding requests spaced cleanly under 100 chunks/min.
        if i + batch_size < len(docs):
            time.sleep(16.0)
def _delete_stale_ids(vector_store: PineconeVectorStore, source_file: str, stale_ids: list[str]) -> None:
    if not stale_ids:
        return
    try:
        vector_store.delete(ids=stale_ids)
        logger.info("Deleted %d stale vector(s) for %s", len(stale_ids), source_file)
    except Exception as exc:
        logger.warning("Failed deleting stale vectors for %s: %s", source_file, exc)


def run_ingestion(
    settings: Settings,
    *,
    force: bool = False,
    dry_run: bool = False,
    embedding_service: EmbeddingService | None = None,
    pinecone_client: Any | None = None,
) -> dict[str, Any]:
    """Execute the ingestion pipeline: load -> preprocess -> chunk (Document) -> PineconeVectorStore."""
    data_dir = settings.data_path
    pdf_files = discover_pdfs(data_dir)
    if not pdf_files:
        raise FileNotFoundError(f"No PDF files found in {data_dir}")

    manifest = load_manifest(settings.manifest_path)
    prev_docs: dict[str, Any] = manifest.get("documents", {})
    prev_config: dict[str, Any] = manifest.get("config", {})
    curr_config = _current_chunk_config(settings)
    config_changed = prev_config != curr_config

    if not dry_run:
        missing = settings.missing_pinecone_credentials()
        if missing and pinecone_client is None:
            raise EnvironmentError(
                f"Missing required Pinecone environment variable(s): {', '.join(missing)}. "
                "Set them in backend/.env or run with --dry-run to verify extraction and chunking."
            )

    vector_store: PineconeVectorStore | None = None
    index_is_empty = False
    if not dry_run:
        emb_service = embedding_service or create_embedding_service(settings)
        lc_embeddings = emb_service.load()
        pc = pinecone_client or Pinecone(api_key=settings.pinecone_api_key)
        index = _ensure_pinecone_index(pc, settings)
        try:
            stats = index.describe_index_stats()
            if getattr(stats, "total_vector_count", None) == 0:
                index_is_empty = True
                logger.info(
                    "Pinecone index '%s' is empty (0 vectors); ignoring stale manifest and re-ingesting all documents.",
                    settings.pinecone_index_name,
                )
        except Exception as exc:
            logger.warning("Could not read Pinecone index stats: %s", exc)
        vector_store = PineconeVectorStore(
            index=index,
            embedding=lc_embeddings,
            namespace=settings.pinecone_namespace or None,
        )

    summary_docs: dict[str, Any] = {}
    total_sections = 0
    total_chunks = 0
    total_upserted = 0
    skipped_docs = 0

    present_files = {p.name for p in pdf_files}
    if not dry_run and vector_store is not None:
        for old_file, old_entry in list(prev_docs.items()):
            if old_file not in present_files:
                _delete_stale_ids(vector_store, old_file, old_entry.get("chunk_ids", []))

    for pdf_path in pdf_files:
        raw_doc = load_pdf(pdf_path)
        file_hash = raw_doc["document_metadata"]["file_hash"]
        source_file = raw_doc["source_file"]

        prev_entry = prev_docs.get(source_file)
        if (
            not force
            and not dry_run
            and not config_changed
            and not index_is_empty
            and prev_entry
            and prev_entry.get("file_hash") == file_hash
        ):
            logger.info("Skipping unchanged document: %s", source_file)
            skipped_docs += 1
            summary_docs[source_file] = prev_entry
            total_sections += int(prev_entry.get("section_count", 0))
            total_chunks += int(prev_entry.get("chunk_count", 0))
            continue

        preprocessed = preprocess_document(raw_doc)
        docs = chunk_document(
            preprocessed,
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        )
        section_count = preprocessed["stats"]["section_count"]
        chunk_count = len(docs)
        chunk_ids = [str(d.id or d.metadata["chunk_id"]) for d in docs]

        total_sections += section_count
        total_chunks += chunk_count

        upserted_count = 0
        if not dry_run and vector_store is not None:
            if prev_entry:
                old_ids = set(prev_entry.get("chunk_ids", []))
                stale_ids = sorted(old_ids - set(chunk_ids))
                _delete_stale_ids(vector_store, source_file, stale_ids)

            _upsert_documents_with_retry(vector_store, docs, chunk_ids)
            upserted_count = len(docs)
            total_upserted += upserted_count
            logger.info(
                "Upserted %d Document(s) for %s into Pinecone index '%s'",
                upserted_count,
                source_file,
                settings.pinecone_index_name,
            )
            # Space out documents to stay comfortably within free-tier embedding quotas.
            time.sleep(16.0)

        summary_docs[source_file] = {
            "source_file": source_file,
            "document_title": preprocessed["document_title"],
            "document_code": preprocessed["document_metadata"].get("document_code", ""),
            "category": preprocessed["document_metadata"].get("category", ""),
            "file_hash": file_hash,
            "page_count": preprocessed["stats"]["page_count"],
            "section_count": section_count,
            "table_count": preprocessed["stats"]["table_count"],
            "faq_raw_count": preprocessed["stats"]["faq_raw_count"],
            "faq_unique_count": preprocessed["stats"]["faq_unique_count"],
            "chunk_count": chunk_count,
            "upserted_count": upserted_count,
            "chunk_ids": chunk_ids,
            "warnings": preprocessed.get("warnings", []),
            "ingested_at": datetime.now(timezone.utc).isoformat(),
        }

    result_manifest = {
        "last_ingestion": datetime.now(timezone.utc).isoformat(),
        "dry_run": dry_run,
        "config": curr_config,
        "summary": {
            "documents_processed": len(pdf_files),
            "documents_skipped_unchanged": skipped_docs,
            "total_sections": total_sections,
            "total_chunks": total_chunks,
            "total_upserted": total_upserted,
        },
        "documents": summary_docs,
    }

    if not dry_run:
        save_manifest(settings.manifest_path, result_manifest)
        logger.info("Saved ingestion manifest to %s", settings.manifest_path)

    return result_manifest
