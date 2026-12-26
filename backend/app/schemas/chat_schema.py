"""Schemas for chat, threads, health, and LLM structured outputs."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ThreadCreateResponse(BaseModel):
    thread_id: str = Field(..., description="Unique UUID for the conversation thread")


class ThreadDeleteResponse(BaseModel):
    thread_id: str
    deleted: bool
    message: str


class ChatRequest(BaseModel):
    thread_id: str = Field(..., min_length=1, description="Active conversation thread ID")
    message: str = Field(..., min_length=1, max_length=4000, description="User message")


class SourceCitation(BaseModel):
    source: str = Field(..., description="Source PDF filename")
    document_title: str = Field(..., description="Title of the source document")
    section: str = Field(..., description="Section title from chunk metadata")
    section_id: str = Field(..., description="Section ID from chunk metadata")


class ChatResponse(BaseModel):
    thread_id: str
    answer: str
    sources: list[SourceCitation] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: str
    environment: str
    gemini_configured: bool
    pinecone_configured: bool
    models_loaded: bool


class QueryUnderstanding(BaseModel):
    """Structured output returned by the query-understanding node."""

    search_required: bool = Field(
        ...,
        description="True if the message needs document retrieval from FinBase PDFs.",
    )
    rewritten_query: str | None = Field(
        default=None,
        description="Standalone rewritten query incorporating conversation context when needed.",
    )
    use_metadata: bool = Field(
        default=False,
        description="True if a metadata filter should narrow retrieval by category and/or content_type.",
    )
    metadata_filter: dict[str, str] | None = Field(
        default=None,
        description="Simple equality filter dict using ONLY allowed keys: category, content_type.",
    )


class RAGResponse(BaseModel):
    """Structured output returned by the answer-generation LLM."""

    answer: str = Field(..., description="Clear, grounded customer-support answer.")
    source_chunk_ids: list[str] = Field(
        default_factory=list,
        description="Exact chunk_id values from the provided context that support the answer.",
    )
