"""Thread lifecycle management backed by LangGraph's InMemorySaver checkpointer."""

from __future__ import annotations

import logging
import threading
import uuid

from langgraph.checkpoint.memory import InMemorySaver

logger = logging.getLogger(__name__)


class ThreadManager:
    """Tracks active conversation thread IDs and deletes thread checkpoints safely.

    Note: InMemorySaver stores state in process memory only. Threads do not persist
    across server restarts or across multiple worker processes. Deploy with a single
    worker when using InMemorySaver.
    """

    def __init__(self, checkpointer: InMemorySaver) -> None:
        self._checkpointer = checkpointer
        self._active_threads: set[str] = set()
        self._lock = threading.Lock()

    def create_thread(self) -> str:
        """Create and register a new UUID conversation thread."""
        thread_id = str(uuid.uuid4())
        with self._lock:
            self._active_threads.add(thread_id)
        logger.info("Created conversation thread: %s", thread_id)
        return thread_id

    def thread_exists(self, thread_id: str) -> bool:
        """Return True if the thread ID is currently registered and not deleted."""
        with self._lock:
            return thread_id in self._active_threads

    def delete_thread(self, thread_id: str) -> bool:
        """Delete a thread and purge all of its checkpoints and writes from InMemorySaver.

        Returns True if the thread existed and was deleted, False otherwise.
        """
        with self._lock:
            if thread_id not in self._active_threads:
                return False
            self._active_threads.remove(thread_id)

        # Official LangGraph InMemorySaver API (verified via LangGraph docs & installed version).
        if hasattr(self._checkpointer, "delete_thread"):
            self._checkpointer.delete_thread(thread_id)
        else:  # pragma: no cover - fallback for older checkpointer versions
            storage = getattr(self._checkpointer, "storage", None)
            if isinstance(storage, dict):
                storage.pop(thread_id, None)
            writes = getattr(self._checkpointer, "writes", None)
            if isinstance(writes, dict):
                stale_keys = [k for k in writes if isinstance(k, tuple) and k[0] == thread_id]
                for k in stale_keys:
                    writes.pop(k, None)

        logger.info("Deleted conversation thread and cleared memory: %s", thread_id)
        return True

    def list_active_threads(self) -> list[str]:
        """Return a snapshot of active thread IDs."""
        with self._lock:
            return sorted(self._active_threads)
