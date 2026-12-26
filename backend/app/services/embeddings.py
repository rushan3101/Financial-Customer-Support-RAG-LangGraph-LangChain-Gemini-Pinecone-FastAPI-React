"""Singleton embedding service backed by Google Gemini Embeddings (gemini-embedding-001)."""

from __future__ import annotations

import logging
import threading

from langchain_google_genai import GoogleGenerativeAIEmbeddings

from app.config import EXPECTED_EMBEDDING_DIMENSION, Settings

logger = logging.getLogger(__name__)


class EmbeddingService:
    """Loads GoogleGenerativeAIEmbeddings once and reuses it across ingestion and retrieval."""

    def __init__(
        self,
        model_name: str,
        google_api_key: str,
        expected_dim: int = EXPECTED_EMBEDDING_DIMENSION,
    ) -> None:
        self.model_name = model_name
        self.google_api_key = google_api_key
        self.expected_dim = expected_dim
        self._embeddings: GoogleGenerativeAIEmbeddings | None = None
        self._lock = threading.Lock()

    @property
    def is_loaded(self) -> bool:
        return self._embeddings is not None

    def load(self) -> GoogleGenerativeAIEmbeddings:
        """Lazily initialize GoogleGenerativeAIEmbeddings with the configured output dimension."""
        if self._embeddings is None:
            with self._lock:
                if self._embeddings is None:
                    if not self.google_api_key.strip():
                        raise EnvironmentError(
                            "Missing GOOGLE_API_KEY required for Gemini embeddings."
                        )
                    logger.info(
                        "Initializing Gemini embeddings: model=%s (output_dimensionality=%d)",
                        self.model_name,
                        self.expected_dim,
                    )
                    self._embeddings = GoogleGenerativeAIEmbeddings(
                        model=self.model_name,
                        google_api_key=self.google_api_key,
                        output_dimensionality=self.expected_dim,
                    )
        return self._embeddings

    def embed_query(self, text: str) -> list[float]:
        vec = self.load().embed_query(text)
        if len(vec) != self.expected_dim:
            raise ValueError(
                f"Expected query embedding dimension {self.expected_dim}, got {len(vec)}"
            )
        return vec

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vecs = self.load().embed_documents(texts)
        if vecs and len(vecs[0]) != self.expected_dim:
            raise ValueError(
                f"Expected document embedding dimension {self.expected_dim}, got {len(vecs[0])}"
            )
        return vecs


def create_embedding_service(settings: Settings) -> EmbeddingService:
    """Create an EmbeddingService configured from application settings."""
    return EmbeddingService(
        model_name=settings.embedding_model,
        google_api_key=settings.google_api_key,
        expected_dim=EXPECTED_EMBEDDING_DIMENSION,
    )
