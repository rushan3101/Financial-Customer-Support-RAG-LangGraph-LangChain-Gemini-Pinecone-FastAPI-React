"""Thread creation and deletion endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status

from app.schemas.chat_schema import ThreadCreateResponse, ThreadDeleteResponse
from app.services.thread_manager import ThreadManager

router = APIRouter(prefix="/api/threads", tags=["threads"])


def _get_thread_manager(request: Request) -> ThreadManager:
    manager = getattr(request.app.state, "thread_manager", None)
    if manager is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Thread manager is not initialized.",
        )
    return manager


@router.post("", response_model=ThreadCreateResponse, status_code=status.HTTP_201_CREATED)
def create_thread(request: Request) -> ThreadCreateResponse:
    """Create a new isolated conversation thread and return its UUID."""
    manager = _get_thread_manager(request)
    thread_id = manager.create_thread()
    return ThreadCreateResponse(thread_id=thread_id)


@router.delete("/{thread_id}", response_model=ThreadDeleteResponse)
def delete_thread(thread_id: str, request: Request) -> ThreadDeleteResponse:
    """Delete a conversation thread and purge its in-memory LangGraph state."""
    manager = _get_thread_manager(request)
    deleted = manager.delete_thread(thread_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Thread '{thread_id}' was not found or has already been deleted.",
        )
    return ThreadDeleteResponse(
        thread_id=thread_id,
        deleted=True,
        message="Conversation thread and memory cleared successfully.",
    )
