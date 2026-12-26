"""Singleton embedding service backed by langchain_huggingface.HuggingFaceEmbeddings."""

from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING

from app.config import EXPECTED_EMBEDDING_DIMENSION, Settings

if TYPE_CHECKING:
    from langchain_huggingface import HuggingFaceEmbeddings

logger = logging.getLogger(__name__)


class EmbeddingService:
    """Loads HuggingFaceEmbeddings once and reuses it across ingestion and retrieval."""

    def __init__(self, model_name: str, expected_dim: int = EXPECTED_EMBEDDING_DIMENSION) -> None:
        self.model_name = model_name
        self.expected_dim = expected_dim
        self._embeddings: HuggingFaceEmbeddings | None = None
        self._lock = threading.Lock()

    @property
    def is_loaded(self) -> bool:
        return self._embeddings is not None

    def load(self) -> HuggingFaceEmbeddings:
        """Lazily initialize HuggingFaceEmbeddings and validate the vector dimension."""
        if self._embeddings is None:
            with self._lock:
                if self._embeddings is None:
                    # Lazy import keeps FastAPI startup fast and avoids loading PyTorch until needed.
                    from langchain_huggingface import HuggingFaceEmbeddings

                    logger.info("Loading HuggingFaceEmbeddings model: %s", self.model_name)
                    embeddings = HuggingFaceEmbeddings(
                        model_name=self.model_name,
                        encode_kwargs={"normalize_embeddings": True},
                    )
                    # Verify embedding dimension once at load time.
                    sample_vec = embeddings.embed_query("dimension check")
                    if len(sample_vec) != self.expected_dim:
                        raise ValueError(
                            f"Embedding model '{self.model_name}' produced dimension {len(sample_vec)}, "
                            f"expected {self.expected_dim}."
                        )
                    self._embeddings = embeddings
                    logger.info(
                        "Loaded HuggingFaceEmbeddings '%s' (dimension=%d)",
                        self.model_name,
                        len(sample_vec),
                    )
        return self._embeddings

    def embed_query(self, text: str) -> list[float]:
        return self.load().embed_query(text)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return self.load().embed_documents(texts)


def create_embedding_service(settings: Settings) -> EmbeddingService:
    """Create an EmbeddingService configured from application settings."""
    return EmbeddingService(
        model_name=settings.embedding_model,
        expected_dim=EXPECTED_EMBEDDING_DIMENSION,
    )
