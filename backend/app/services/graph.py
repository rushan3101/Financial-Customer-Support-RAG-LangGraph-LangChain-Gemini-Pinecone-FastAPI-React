"""State-driven LangGraph workflow for the FinBase Customer Support RAG backend.

Graph flow:
    START
      -> query_understanding
      -> (conditional) direct_response -> END
      -> (conditional) retrieve_documents
           -> (conditional) retrieve_documents_metadata -> rerank_documents
           -> (conditional) rerank_documents
           -> generate_answer -> validate_sources -> END
"""

from __future__ import annotations

import logging
from typing import Annotated, Any, TypedDict

from langchain_core.messages import AIMessage, BaseMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from app.schemas.chat_schema import SourceCitation
from app.schemas.retrieval_schema import RetrievedChunk
from app.services.llm_service import GeminiLLMService, validate_and_resolve_sources
from app.services.retriever import (
    PineconeRetrieverService,
    deduplicate_chunks,
    sanitize_metadata_filter,
)

logger = logging.getLogger(__name__)


# =============================================================================
# Central Graph State (single source of truth for the entire execution)
# =============================================================================

class ChatState(TypedDict):
    # Conversation history (merged automatically by add_messages reducer)
    messages: Annotated[list[BaseMessage], add_messages]

    # Current query
    original_question: str
    rewritten_query: str | None

    # Query understanding
    search_required: bool
    use_metadata: bool
    metadata_filter: dict[str, Any] | None

    # Retrieval
    retrieved_docs: list[RetrievedChunk]
    reranked_docs: list[RetrievedChunk]

    # Final response
    answer: str | None
    source_chunk_ids: list[str]
    sources: list[SourceCitation]

    # Optional error information
    error: str | None


def _latest_human_text(messages: list[BaseMessage]) -> str:
    """Return the text content of the most recent human message in state."""
    msg = messages[-1] if messages else None
    if msg and getattr(msg, "type", None) == "human":
        return msg.content if isinstance(msg.content, str) else str(msg.content)
    return ""


# =============================================================================
# Graph Builder (6 explicit nodes + conditional routing)
# =============================================================================

def build_rag_graph(
    *,
    llm_service: GeminiLLMService,
    retriever_service: PineconeRetrieverService,
    checkpointer: InMemorySaver | None = None,
) -> tuple[Any, InMemorySaver]:
    """Compile and return the FinBase conversational RAG StateGraph and checkpointer."""
    saver = checkpointer if checkpointer is not None else InMemorySaver()

    # Node 1: Understand the latest user message in conversation context
    def query_understanding_node(state: ChatState) -> dict[str, Any]:
        messages = state.get("messages", [])
        original_question = _latest_human_text(messages)
        history = messages[:-1] if messages else []

        understanding = llm_service.understand_query(original_question, history)
        safe_filter = (
            sanitize_metadata_filter(understanding.metadata_filter)
            if understanding.use_metadata
            else None
        )
        rewritten_query = (
            understanding.rewritten_query or original_question
            if understanding.search_required
            else None
        )

        logger.info(
            "query_understanding: search_required=%s use_metadata=%s filter=%s rewritten=%r",
            understanding.search_required,
            bool(safe_filter),
            safe_filter,
            rewritten_query,
        )
        return {
            "original_question": original_question,
            "rewritten_query": rewritten_query,
            "search_required": understanding.search_required,
            "use_metadata": bool(safe_filter),
            "metadata_filter": safe_filter,
            "retrieved_docs": [],
            "reranked_docs": [],
            "answer": None,
            "source_chunk_ids": [],
            "sources": [],
            "error": None,
        }

    # Conditional router
    def route_after_understanding(state: ChatState) -> str:
        if state["search_required"]:
            return "retrieve_documents"
        return "direct_response"

    # Node 2: Handle greetings / conversational messages without retrieval
    def direct_response_node(state: ChatState) -> dict[str, Any]:
        messages = state.get("messages", [])
        history = messages[:-1] if messages else []
        reply = llm_service.generate_direct_response(state["original_question"], history)
        return {
            "answer": reply,
            "source_chunk_ids": [],
            "sources": [],
            "messages": [AIMessage(content=reply)],
        }

    # Node 3.1: Semantic retrieval
    def retrieve_documents_node(state: ChatState) -> dict[str, Any]:
        query = state.get("rewritten_query") or state["original_question"]
        semantic_docs = retriever_service.retrieve_semantic(query)

        logger.info(
            "retrieve_documents: semantic=%d",
            len(semantic_docs),
        )
        return {"retrieved_docs": semantic_docs}
    
    def route_after_retrieval(state: ChatState) -> str:
        if state.get("use_metadata") and state.get("metadata_filter"):
            return "retrieve_documents_metadata"
        return "rerank_documents"
    
    # Node 3.2: Optional metadata-filtered retrieval (if enabled)
    def retrieve_documents_with_metadata_node(state: ChatState) -> dict[str, Any]:
        query = state.get("rewritten_query") or state["original_question"]
        semantic_docs = state.get("retrieved_docs") or []
        metadata_docs: list[RetrievedChunk] = []
        if state.get("use_metadata") and state.get("metadata_filter"):
            metadata_docs = retriever_service.retrieve_with_metadata(
                query,
                metadata_filter=state["metadata_filter"],
            )

        dedup_docs = deduplicate_chunks(semantic_docs, metadata_docs)
        
        logger.info(
            "retrieve_documents_with_metadata: retrieved=%d deduplicated=%d",
            len(metadata_docs),
            len(dedup_docs),
        )
        return {"retrieved_docs": dedup_docs}

    # Node 4: Deduplication and CrossEncoder reranking
    def rerank_documents_node(state: ChatState) -> dict[str, Any]:
        query = state.get("rewritten_query") or state["original_question"]
        candidates = state.get("retrieved_docs") or []

        reranked = retriever_service.reranker_service.rerank(
            query,
            candidates,
            top_k=retriever_service.settings.final_top_k,
        )
        logger.info(
            "dedup_rerank_documents: candidates=%d top_k=%d",
            len(candidates),
            len(reranked),
        )
        return {"reranked_docs": reranked}

    # Node 5: Generate grounded answer and cited chunk IDs
    def generate_answer_node(state: ChatState) -> dict[str, Any]:
        messages = state.get("messages", [])
        history = messages[:-1] if messages else []
        rag_response = llm_service.generate_grounded_answer(
            question=state["original_question"],
            history=history,
            context_chunks=state.get("reranked_docs") or [],
        )
        return {
            "answer": rag_response.answer.strip(),
            "source_chunk_ids": list(rag_response.source_chunk_ids),
        }

    # Node 6: Validate cited chunk IDs against retrieved metadata & record AI message
    def validate_sources_node(state: ChatState) -> dict[str, Any]:
        sources = validate_and_resolve_sources(
            cited_chunk_ids=state.get("source_chunk_ids") or [],
            retrieved_chunks=state.get("reranked_docs") or [],
        )
        answer = state.get("answer") or ""
        logger.info(
            "validate_sources: llm_cited=%d validated=%d",
            len(state.get("source_chunk_ids") or []),
            len(sources),
        )
        return {
            "sources": sources,
            "messages": [AIMessage(content=answer)],
        }

    # =========================================================================
    # Graph wiring
    # =========================================================================
    workflow = StateGraph(ChatState)

    workflow.add_node("query_understanding", query_understanding_node)
    workflow.add_node("direct_response", direct_response_node)
    workflow.add_node("retrieve_documents", retrieve_documents_node)
    workflow.add_node("retrieve_documents_metadata", retrieve_documents_with_metadata_node)
    workflow.add_node("rerank_documents", rerank_documents_node)
    workflow.add_node("generate_answer", generate_answer_node)
    workflow.add_node("validate_sources", validate_sources_node)

    workflow.add_edge(START, "query_understanding")
    workflow.add_conditional_edges(
        "query_understanding",
        route_after_understanding,
        {
            "direct_response": "direct_response",
            "retrieve_documents": "retrieve_documents",
        },
    )
    workflow.add_edge("direct_response", END)
    workflow.add_conditional_edges(
        "retrieve_documents",
        route_after_retrieval,
        {
            "retrieve_documents_metadata": "retrieve_documents_metadata",
            "rerank_documents": "rerank_documents",
        },
    )
    workflow.add_edge("retrieve_documents_metadata", "rerank_documents")
    workflow.add_edge("rerank_documents", "generate_answer")
    workflow.add_edge("generate_answer", "validate_sources")
    workflow.add_edge("validate_sources", END)

    compiled = workflow.compile(checkpointer=saver)
    return compiled, saver
