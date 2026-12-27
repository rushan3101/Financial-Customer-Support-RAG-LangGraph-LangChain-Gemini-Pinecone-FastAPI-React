"""PineconeVectorStore retrieval (semantic + metadata-filtered), deduplication, and Pinecone Reranker."""

from __future__ import annotations

import logging
import threading
from typing import Any

from langchain_core.documents import Document
from langchain_pinecone import PineconeVectorStore
from pinecone import Pinecone

from app.config import ALLOWED_METADATA_FILTER_VALUES, Settings
from app.schemas.retrieval_schema import RetrievedChunk
from app.services.embeddings import EmbeddingService

logger = logging.getLogger(__name__)


def sanitize_metadata_filter(raw_filter: dict[str, Any] | None) -> dict[str, Any] | None:
    """Validate an LLM-suggested filter against the explicit two-field allowlist.

    Only simple equality matches on `category` and `content_type` with known values
    are permitted. Unsupported keys (such as `source_file` or `document_code`) and
    unknown values are discarded. Returns None if nothing valid remains.
    """
    if not raw_filter or not isinstance(raw_filter, dict):
        return None

    sanitized: dict[str, Any] = {}
    for key, value in raw_filter.items():
        if key not in ALLOWED_METADATA_FILTER_VALUES:
            logger.warning("Ignoring disallowed metadata filter key: %s", key)
            continue
        if isinstance(value, str):
            val_clean = value.strip()
            if val_clean in ALLOWED_METADATA_FILTER_VALUES[key]:
                sanitized[key] = {"$eq": val_clean}
            else:
                logger.warning(
                    "Ignoring unsupported metadata filter value %r for key '%s'",
                    value,
                    key,
                )
        else:
            logger.warning("Ignoring non-string metadata filter value for key '%s'", key)

    return sanitized or None


def deduplicate_chunks(
    semantic_chunks: list[RetrievedChunk],
    metadata_chunks: list[RetrievedChunk],
) -> list[RetrievedChunk]:
    """Combine retrieval branches and deduplicate strictly by deterministic chunk_id."""
    merged: dict[str, RetrievedChunk] = {}

    for chunk in semantic_chunks:
        merged[chunk.chunk_id] = chunk.model_copy(deep=True)

    for chunk in metadata_chunks:
        if chunk.chunk_id in merged:
            existing = merged[chunk.chunk_id]
            existing.retrieval_source = "both"
            if chunk.score > existing.score:
                existing.score = chunk.score
        else:
            copy_chunk = chunk.model_copy(deep=True)
            copy_chunk.retrieval_source = "metadata"
            merged[chunk.chunk_id] = copy_chunk

    return list(merged.values())


def _doc_to_retrieved_chunk(
    doc: Document,
    score: float,
    retrieval_source: str,
) -> RetrievedChunk:
    metadata = dict(doc.metadata or {})
    chunk_id = str(doc.id or metadata.get("chunk_id", ""))
    return RetrievedChunk(
        chunk_id=chunk_id,
        text=doc.page_content,
        metadata=metadata,
        score=float(score),
        retrieval_source=retrieval_source,
    )


class RerankerService:
    """Reranks candidate chunks via Pinecone's hosted Inference Reranker (zero local PyTorch RAM)."""

    def __init__(
        self,
        model_name: str,
        pinecone_api_key: str = "",
        pinecone_client: Any | None = None,
    ) -> None:
        self.model_name = model_name
        self.pinecone_api_key = pinecone_api_key
        self._client: Any | None = pinecone_client
        self._lock = threading.Lock()

    @property
    def is_loaded(self) -> bool:
        return self._client is not None

    def load(self) -> Any:
        if self._client is None:
            with self._lock:
                if self._client is None:
                    if not self.pinecone_api_key.strip():
                        raise EnvironmentError(
                            "Missing PINECONE_API_KEY required for Pinecone Reranker."
                        )
                    logger.info("Initializing Pinecone Reranker client (model=%s)", self.model_name)
                    self._client = Pinecone(api_key=self.pinecone_api_key)
        return self._client

    def rerank(
        self,
        query: str,
        candidates: list[RetrievedChunk],
        top_k: int,
    ) -> list[RetrievedChunk]:
        """Score query-document pairs with Pinecone Inference Reranker and return top_k."""
        if not candidates:
            return []
        pc = self.load()
        documents = [{"id": c.chunk_id, "text": c.text} for c in candidates]
        response = pc.inference.rerank(
            model=self.model_name,
            query=query,
            documents=documents,
            top_n=min(top_k, len(candidates)),
            return_documents=False,
        )
        items = getattr(response, "data", None) or []
        reranked: list[RetrievedChunk] = []
        for item in items:
            idx = int(item.index)
            if 0 <= idx < len(candidates):
                copy_chunk = candidates[idx].model_copy(deep=True)
                copy_chunk.rerank_score = float(item.score)
                reranked.append(copy_chunk)
        return reranked


class PineconeRetrieverService:
    """Retrieves chunks using LangChain's PineconeVectorStore."""

    def __init__(
        self,
        settings: Settings,
        embedding_service: EmbeddingService,
        reranker_service: RerankerService,
        vector_store: PineconeVectorStore | None = None,
    ) -> None:
        self.settings = settings
        self.embedding_service = embedding_service
        self.reranker_service = reranker_service
        self._vector_store = vector_store
        self._lock = threading.Lock()

    def _get_vector_store(self) -> PineconeVectorStore:
        if self._vector_store is None:
            with self._lock:
                if self._vector_store is None:
                    missing = self.settings.missing_pinecone_credentials()
                    if missing:
                        raise EnvironmentError(
                            f"Missing Pinecone configuration: {', '.join(missing)}"
                        )
                    self._vector_store = PineconeVectorStore(
                        index_name=self.settings.pinecone_index_name,
                        embedding=self.embedding_service.load(),
                        pinecone_api_key=self.settings.pinecone_api_key,
                        namespace=self.settings.pinecone_namespace or None,
                    )
        return self._vector_store

    def retrieve_semantic(
        self,
        query: str,
        top_k: int | None = None,
    ) -> list[RetrievedChunk]:
        k = top_k if top_k is not None else self.settings.semantic_top_k
        results = self._get_vector_store().similarity_search_with_score(query, k=k)
        return [
            _doc_to_retrieved_chunk(doc, score, retrieval_source="semantic")
            for doc, score in results
            if (doc.id or doc.metadata.get("chunk_id"))
        ]

    def retrieve_with_metadata(
        self,
        query: str,
        metadata_filter: dict[str, Any] | None,
        top_k: int | None = None,
    ) -> list[RetrievedChunk]:
        sanitized = sanitize_metadata_filter(metadata_filter)
        if not sanitized:
            logger.info("Metadata filter invalid or empty; skipping metadata-filtered retrieval.")
            return []
        k = top_k if top_k is not None else self.settings.metadata_top_k
        try:
            results = self._get_vector_store().similarity_search_with_score(
                query,
                k=k,
                filter=sanitized,
            )
            return [
                _doc_to_retrieved_chunk(doc, score, retrieval_source="metadata")
                for doc, score in results
                if (doc.id or doc.metadata.get("chunk_id"))
            ]
        except Exception as exc:
            logger.warning(
                "Metadata-filtered Pinecone query failed (%s); falling back to semantic-only.",
                exc,
            )
            return []

    def retrieve_and_rerank(
        self,
        query: str,
        *,
        use_metadata: bool = False,
        metadata_filter: dict[str, Any] | None = None,
        semantic_top_k: int | None = None,
        metadata_top_k: int | None = None,
        final_top_k: int | None = None,
    ) -> tuple[list[RetrievedChunk], list[RetrievedChunk]]:
        """Run semantic retrieval, optional metadata retrieval, deduplication, and reranking."""
        semantic_chunks = self.retrieve_semantic(query, top_k=semantic_top_k)
        metadata_chunks: list[RetrievedChunk] = []
        if use_metadata and metadata_filter:
            metadata_chunks = self.retrieve_with_metadata(
                query,
                metadata_filter=metadata_filter,
                top_k=metadata_top_k,
            )

        candidates = deduplicate_chunks(semantic_chunks, metadata_chunks)
        k_final = final_top_k if final_top_k is not None else self.settings.final_top_k
        reranked = self.reranker_service.rerank(query, candidates, top_k=k_final)
        return candidates, reranked
