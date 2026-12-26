"""Thin Gemini LLM service for query understanding, direct chat, and grounded answer generation.

Orchestration, state management, metadata allowlist validation, and citation resolution
live in the LangGraph workflow (`app/services/graph.py`), not in this service.
"""

from __future__ import annotations

import logging
import threading
from typing import Any

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from app.config import (
    ALLOWED_CATEGORIES,
    ALLOWED_CONTENT_TYPES,
    Settings,
)
from app.schemas.chat_schema import QueryUnderstanding, RAGResponse, SourceCitation
from app.schemas.retrieval_schema import RetrievedChunk

logger = logging.getLogger(__name__)

QUERY_UNDERSTANDING_SYSTEM_PROMPT = f"""You are a query-understanding module for FinBase customer support.
Given the conversation history and the latest user message, decide:
1. search_required: true if answering requires FinBase product/policy/SOP documents; false for greetings, thanks, farewells, or purely conversational messages.
2. rewritten_query: a clear standalone question incorporating relevant conversation context if search_required is true; otherwise null.
3. use_metadata: true ONLY if the question clearly targets a specific document category and/or content type.
4. metadata_filter: null unless use_metadata is true. Allowed keys and EXACT values ONLY:
   - category: {list(ALLOWED_CATEGORIES)}
   - content_type: {list(ALLOWED_CONTENT_TYPES)}

Never use source_file, document_code, or any other metadata key.
Never invent metadata values. When unsure, set use_metadata=false and metadata_filter=null.
"""

DIRECT_RESPONSE_SYSTEM_PROMPT = """You are a helpful, polite customer-support assistant for FinBase.
Respond naturally and concisely to greetings, acknowledgments, or general conversational messages.
Do not invent any FinBase policy details, numbers, fees, or timelines."""

ANSWER_GENERATION_SYSTEM_PROMPT = """You are FinBase's document-grounded customer-support assistant.
Rules:
1. Answer ONLY using the provided retrieved document context and conversation history.
2. Preserve exact numbers, percentages, currency values (₹), timelines, fees, limits, conditions, exceptions, and eligibility rules.
3. Do NOT invent, assume, or extrapolate policy details not present in the context.
4. If the retrieved context does NOT contain sufficient evidence to answer the question, state clearly that the FinBase documents do not provide enough information, and return an empty source_chunk_ids list.
5. Ignore unrelated retrieved chunks.
6. In source_chunk_ids, return ONLY the exact chunk_id strings of the context chunks you actually used to support the answer.
7. Keep answers clear, concise, and customer-friendly."""


def _format_history(messages: list[BaseMessage], max_turns: int = 8) -> str:
    """Format recent conversation messages for prompt context."""
    recent = messages[-max_turns:] if len(messages) > max_turns else messages
    lines: list[str] = []
    for msg in recent:
        role = getattr(msg, "type", "message")
        label = "User" if role == "human" else "Assistant" if role == "ai" else role.capitalize()
        content = msg.content if isinstance(msg.content, str) else str(msg.content)
        lines.append(f"{label}: {content}")
    return "\n".join(lines) if lines else "None"


def _format_context_chunks(chunks: list[RetrievedChunk]) -> str:
    """Format retrieved chunks with explicit chunk_id headers for grounded citation."""
    if not chunks:
        return "No relevant document chunks were retrieved."
    parts: list[str] = []
    for chunk in chunks:
        meta = chunk.metadata
        source = meta.get("source_file", "unknown")
        section = meta.get("section_title", "unknown")
        pstart = meta.get("page_start", "?")
        pend = meta.get("page_end", "?")
        parts.append(
            f"[chunk_id: {chunk.chunk_id} | source: {source} | section: {section} | pages: {pstart}-{pend}]\n"
            f"{chunk.text}"
        )
    return "\n\n---\n\n".join(parts)


def validate_and_resolve_sources(
    cited_chunk_ids: list[str],
    retrieved_chunks: list[RetrievedChunk],
) -> list[SourceCitation]:
    """Validate LLM-returned chunk IDs against retrieved chunks and resolve real metadata.

    Fabricated or unknown chunk IDs are dropped. Duplicate (source, section, page range)
    citations are collapsed while preserving order.
    """
    chunk_lookup: dict[str, RetrievedChunk] = {c.chunk_id: c for c in retrieved_chunks}
    resolved: list[SourceCitation] = []
    seen_keys: set[tuple[str, str, str]] = set()

    for cid in cited_chunk_ids:
        chunk = chunk_lookup.get(cid)
        if chunk is None:
            logger.warning("Rejected unverified/fabricated chunk_id from LLM: %r", cid)
            continue
        meta = chunk.metadata
        source = str(meta.get("source_file", "unknown"))
        doc_title = str(meta.get("document_title", source))
        section = str(meta.get("section_title", "General"))
        section_id = str(meta.get("section_id", ""))
        dedup_key = (source, section, section_id)
        if dedup_key in seen_keys:
            continue
        seen_keys.add(dedup_key)
        resolved.append(
            SourceCitation(
                source=source,
                document_title=doc_title,
                section=section,
                section_id=section_id,
            )
        )

    return resolved


class GeminiLLMService:
    """Thin wrapper around ChatGoogleGenerativeAI using Gemini 3.5 Flash Lite."""

    def __init__(self, settings: Settings, chat_model: Any | None = None) -> None:
        self.settings = settings
        self._llm = chat_model
        self._lock = threading.Lock()

    def _get_llm(self) -> Any:
        if self._llm is None:
            with self._lock:
                if self._llm is None:
                    missing = self.settings.missing_llm_credentials()
                    if missing:
                        raise EnvironmentError(
                            f"Missing Gemini configuration: {', '.join(missing)}"
                        )
                    logger.info("Initializing Gemini model: %s", self.settings.gemini_model)
                    self._llm = ChatGoogleGenerativeAI(
                        model=self.settings.gemini_model,
                        google_api_key=self.settings.google_api_key,
                        temperature=0.0,
                    )
        return self._llm

    def understand_query(
        self,
        question: str,
        history: list[BaseMessage],
    ) -> QueryUnderstanding:
        """Call Gemini to decide retrieval need, standalone query rewrite, and optional filter."""
        structured_llm = self._get_llm().with_structured_output(QueryUnderstanding)
        prompt = (
            f"Conversation history:\n{_format_history(history)}\n\n"
            f"Latest user message:\n{question}"
        )
        return structured_llm.invoke(
            [
                SystemMessage(content=QUERY_UNDERSTANDING_SYSTEM_PROMPT),
                HumanMessage(content=prompt),
            ]
        )

    def generate_direct_response(
        self,
        question: str,
        history: list[BaseMessage],
    ) -> str:
        """Call Gemini for a conversational response without document retrieval."""
        prompt = (
            f"Conversation history:\n{_format_history(history)}\n\n"
            f"User message:\n{question}"
        )
        response = self._get_llm().invoke(
            [
                SystemMessage(content=DIRECT_RESPONSE_SYSTEM_PROMPT),
                HumanMessage(content=prompt),
            ]
        )
        return response.content if isinstance(response.content, str) else str(response.content[0]['text'])

    def generate_grounded_answer(
        self,
        question: str,
        history: list[BaseMessage],
        context_chunks: list[RetrievedChunk],
    ) -> RAGResponse:
        """Call Gemini to produce a grounded answer and cited chunk IDs."""
        if not context_chunks:
            return RAGResponse(
                answer="I could not find relevant information in the FinBase support documents to answer your question.",
                source_chunk_ids=[],
            )

        structured_llm = self._get_llm().with_structured_output(RAGResponse)
        prompt = (
            f"Conversation history:\n{_format_history(history)}\n\n"
            f"User question:\n{question}\n\n"
            f"Retrieved context chunks:\n{_format_context_chunks(context_chunks)}"
        )
        return structured_llm.invoke(
            [
                SystemMessage(content=ANSWER_GENERATION_SYSTEM_PROMPT),
                HumanMessage(content=prompt),
            ]
        )
