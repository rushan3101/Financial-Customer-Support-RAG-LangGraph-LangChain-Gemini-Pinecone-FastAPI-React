"""Chat and ingestion-status endpoints."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request, status
from langchain_core.messages import HumanMessage

from app.schemas.chat_schema import ChatRequest, ChatResponse
from app.services.thread_manager import ThreadManager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["chat"])


def _read_manifest_readonly(manifest_path: Path) -> dict[str, Any]:
    """Read local ingestion manifest JSON without importing ingestion/PDF libraries."""
    if not manifest_path.exists():
        return {"last_ingestion": None, "summary": {}, "documents": {}}
    try:
        return json.loads(manifest_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {"last_ingestion": None, "summary": {}, "documents": {}}


@router.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest, request: Request) -> ChatResponse:
    """Process a user message inside an active conversation thread via the LangGraph RAG workflow."""
    thread_manager: ThreadManager | None = getattr(request.app.state, "thread_manager", None)
    graph: Any | None = getattr(request.app.state, "rag_graph", None)
    settings = getattr(request.app.state, "settings", None)

    if thread_manager is None or graph is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Chat service is not initialized.",
        )

    if not thread_manager.thread_exists(payload.thread_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Thread '{payload.thread_id}' was not found or has been deleted. Create a new thread first.",
        )

    message_text = payload.message.strip()
    if not message_text:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Message cannot be empty.",
        )

    try:
        result = graph.invoke(
            {"messages": [HumanMessage(content=message_text)]},
            config={"configurable": {"thread_id": payload.thread_id}},
        )
    except EnvironmentError as exc:
        logger.error("Missing service configuration during chat: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Required external service credentials are not configured.",
        ) from exc
    except Exception as exc:
        logger.exception("Unhandled error during chat execution for thread %s", payload.thread_id)
        if settings and settings.environment == "development":
            detail = f"Failed to process chat request: {type(exc).__name__}"
        else:
            detail = "An error occurred while processing your request. Please try again."
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=detail,
        ) from exc

    return ChatResponse(
        thread_id=payload.thread_id,
        answer=result.get("answer") or "",
        sources=result.get("sources") or [],
    )


@router.get("/ingestion/status")
def ingestion_status(request: Request) -> dict[str, Any]:
    """Return read-only metadata from the latest local ingestion manifest (never triggers ingestion)."""
    settings = request.app.state.settings
    manifest = _read_manifest_readonly(settings.manifest_path)
    docs_summary = {
        fname: {
            "document_title": info.get("document_title"),
            "document_code": info.get("document_code"),
            "category": info.get("category"),
            "page_count": info.get("page_count"),
            "section_count": info.get("section_count"),
            "chunk_count": info.get("chunk_count"),
            "upserted_count": info.get("upserted_count"),
            "ingested_at": info.get("ingested_at"),
        }
        for fname, info in (manifest.get("documents") or {}).items()
    }
    return {
        "index_name": settings.pinecone_index_name,
        "last_ingestion": manifest.get("last_ingestion"),
        "summary": manifest.get("summary") or {},
        "documents": docs_summary,
    }
