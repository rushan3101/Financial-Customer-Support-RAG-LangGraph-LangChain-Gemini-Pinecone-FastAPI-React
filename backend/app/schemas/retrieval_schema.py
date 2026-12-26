"""Schemas representing retrieved and reranked chunks."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class RetrievedChunk(BaseModel):
    """A single document chunk returned by Pinecone retrieval and optional reranking."""

    chunk_id: str
    text: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    score: float = Field(default=0.0, description="Vector similarity score from Pinecone")
    rerank_score: float | None = Field(
        default=None,
        description="Raw CrossEncoder relevance score (not a calibrated probability)",
    )
    retrieval_source: str = Field(
        default="semantic",
        description="Which branch retrieved this chunk: semantic, metadata, or both",
    )
