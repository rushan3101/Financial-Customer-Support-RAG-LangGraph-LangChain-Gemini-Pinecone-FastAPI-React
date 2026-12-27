"""Unit tests for two-field metadata filtering, retrieval, reranking, citation validation,
state-driven 6-node LangGraph workflow, conversation memory, and FastAPI routes."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient
from langchain_core.messages import HumanMessage

from app.config import Settings
from app.main import create_app
from app.schemas.chat_schema import QueryUnderstanding, RAGResponse
from app.schemas.retrieval_schema import RetrievedChunk
from app.services.graph import build_rag_graph
from app.services.llm_service import validate_and_resolve_sources
from app.services.retriever import (
    RerankerService,
    deduplicate_chunks,
    sanitize_metadata_filter,
)
from app.services.thread_manager import ThreadManager


def _make_chunk(
    chunk_id: str,
    *,
    source_file: str = "sample_2.pdf",
    doc_title: str = "FinBase Payments SOP",
    section_title: str = "UPI Limits and 24-Hour Security Cooling Period",
    page_start: int = 1,
    page_end: int = 1,
    score: float = 0.8,
    retrieval_source: str = "semantic",
    text: str = "Standard daily UPI limit is ₹1,00,000.",
) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk_id,
        text=text,
        metadata={
            "chunk_id": chunk_id,
            "source_file": source_file,
            "document_title": doc_title,
            "section_title": section_title,
            "page_start": page_start,
            "page_end": page_end,
            "category": "payments_upi",
            "content_type": "paragraph",
        },
        score=score,
        retrieval_source=retrieval_source,
    )


class _FakeRerankItem:
    def __init__(self, index: int, score: float) -> None:
        self.index = index
        self.score = score


class _FakeRerankResponse:
    def __init__(self, data: list[_FakeRerankItem]) -> None:
        self.data = data


class _FakeInference:
    def rerank(
        self,
        *,
        model: str,
        query: str,
        documents: list[dict[str, str]],
        top_n: int,
        return_documents: bool = False,
    ) -> _FakeRerankResponse:
        scored = [
            _FakeRerankItem(i, 0.98 if "cooling" in d["text"].lower() else 0.12)
            for i, d in enumerate(documents)
        ]
        scored.sort(key=lambda item: item.score, reverse=True)
        return _FakeRerankResponse(scored[:top_n])


class _FakePineconeClient:
    def __init__(self) -> None:
        self.inference = _FakeInference()


class _FakeReranker(RerankerService):
    def __init__(self) -> None:
        super().__init__("fake-reranker", pinecone_client=_FakePineconeClient())


class _FakeRetriever:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.reranker_service = _FakeReranker()
        self.semantic_calls: list[str] = []
        self.metadata_calls: list[tuple[str, dict[str, Any] | None]] = []

    def retrieve_semantic(self, query: str, **kwargs: Any) -> list[RetrievedChunk]:
        self.semantic_calls.append(query)
        return [
            _make_chunk("c1", score=0.75, text="General UPI limit is ₹1,00,000."),
            _make_chunk("c2", score=0.80, text="24-hour cooling period limit is ₹5,000."),
        ]

    def retrieve_with_metadata(
        self, query: str, metadata_filter: dict[str, Any] | None = None, **kwargs: Any
    ) -> list[RetrievedChunk]:
        self.metadata_calls.append((query, metadata_filter))
        return [
            _make_chunk(
                "c2",
                score=0.90,
                retrieval_source="metadata",
                text="24-hour cooling period limit is ₹5,000.",
            ),
            _make_chunk(
                "c3",
                score=0.70,
                retrieval_source="metadata",
                text="Max 20 outbound UPI transactions.",
            ),
        ]


class _FakeLLM:
    def __init__(self, forced_filter: dict[str, Any] | None = None) -> None:
        self.forced_filter = forced_filter
        self.understand_calls: list[tuple[str, int]] = []
        self.direct_calls: list[str] = []
        self.answer_calls: list[tuple[str, int, int]] = []

    def understand_query(self, question: str, history: list[Any]) -> QueryUnderstanding:
        self.understand_calls.append((question, len(history)))
        low = question.lower().strip()
        if low in {"hello", "hi", "thanks!", "thanks"}:
            return QueryUnderstanding(
                search_required=False,
                rewritten_query=None,
                use_metadata=False,
                metadata_filter=None,
            )
        if "reset" in low or "this" in low:
            return QueryUnderstanding(
                search_required=True,
                rewritten_query="What is the UPI limit during the 24-hour cooling period after PIN reset?",
                use_metadata=True,
                metadata_filter=self.forced_filter or {"category": "payments_upi"},
            )
        return QueryUnderstanding(
            search_required=True,
            rewritten_query=question,
            use_metadata=True,
            metadata_filter=self.forced_filter or {"category": "payments_upi"},
        )

    def generate_direct_response(self, question: str, history: list[Any]) -> str:
        self.direct_calls.append(question)
        return "Hello! How can I help you with FinBase today?"

    def generate_grounded_answer(
        self,
        question: str,
        history: list[Any],
        context_chunks: list[RetrievedChunk],
    ) -> RAGResponse:
        self.answer_calls.append((question, len(history), len(context_chunks)))
        # Intentionally include a fabricated ID so validate_sources node must filter it out.
        cited = [context_chunks[0].chunk_id, "fabricated_id_999"] if context_chunks else []
        return RAGResponse(
            answer=f"Grounded answer for: {question}",
            source_chunk_ids=cited,
        )


def test_metadata_filter_only_allows_category_and_content_type() -> None:
    # Valid category filter
    assert sanitize_metadata_filter({"category": "payments_upi"}) == {
        "category": {"$eq": "payments_upi"}
    }
    # Valid content_type filter
    assert sanitize_metadata_filter({"content_type": "table"}) == {
        "content_type": {"$eq": "table"}
    }
    # Combined valid filters
    assert sanitize_metadata_filter({"category": "credit_cards", "content_type": "table"}) == {
        "category": {"$eq": "credit_cards"},
        "content_type": {"$eq": "table"},
    }
    # Disallowed source_file and document_code filters MUST be rejected
    assert sanitize_metadata_filter({"source_file": "sample_1.pdf"}) is None
    assert sanitize_metadata_filter({"document_code": "FB-POL-FDW-2026-V3"}) is None
    assert sanitize_metadata_filter(
        {"category": "payments_upi", "source_file": "sample_2.pdf", "document_code": "FB-SOP-PAY-2026-V4"}
    ) == {"category": {"$eq": "payments_upi"}}
    # Unknown category / arbitrary field / None fall back to None
    assert sanitize_metadata_filter({"category": "invented_category"}) is None
    assert sanitize_metadata_filter({"arbitrary_field": "foo"}) is None
    assert sanitize_metadata_filter(None) is None


def test_invalid_llm_metadata_filter_falls_back_to_semantic_only() -> None:
    settings = Settings(environment="test")
    # LLM tries to filter by source_file (disallowed)
    fake_llm = _FakeLLM(forced_filter={"source_file": "sample_2.pdf"})
    fake_retriever = _FakeRetriever(settings)
    graph, saver = build_rag_graph(llm_service=fake_llm, retriever_service=fake_retriever)
    manager = ThreadManager(saver)
    tid = manager.create_thread()

    result = graph.invoke(
        {"messages": [HumanMessage(content="What is the UPI limit?")]},
        config={"configurable": {"thread_id": tid}},
    )
    assert result["use_metadata"] is False
    assert result["metadata_filter"] is None
    assert len(fake_retriever.semantic_calls) == 1
    assert len(fake_retriever.metadata_calls) == 0


def test_deduplication_and_reranking() -> None:
    sem = [_make_chunk("a", score=0.7), _make_chunk("b", score=0.8, text="24-hour cooling period")]
    meta = [
        _make_chunk("b", score=0.9, retrieval_source="metadata"),
        _make_chunk("c", score=0.6, retrieval_source="metadata"),
    ]
    deduped = deduplicate_chunks(sem, meta)
    ids = {c.chunk_id for c in deduped}
    assert ids == {"a", "b", "c"}
    b_chunk = next(c for c in deduped if c.chunk_id == "b")
    assert b_chunk.retrieval_source == "both"
    assert b_chunk.score == 0.9

    reranker = _FakeReranker()
    ranked = reranker.rerank("cooling period", deduped, top_k=2)
    assert len(ranked) == 2
    assert ranked[0].chunk_id == "b"
    assert ranked[0].rerank_score is not None


def test_citation_validation_rejects_fabricated_ids() -> None:
    chunks = [_make_chunk("real_1", page_start=2, page_end=3)]
    chunks[0].metadata["section_id"] = "1"
    sources = validate_and_resolve_sources(["real_1", "fake_999", "real_1"], chunks)
    assert len(sources) == 1
    assert sources[0].source == "sample_2.pdf"
    assert sources[0].section_id == "1"


def test_langgraph_state_nodes_memory_isolation_and_deletion() -> None:
    settings = Settings(environment="test")
    fake_llm = _FakeLLM()
    fake_retriever = _FakeRetriever(settings)
    graph, saver = build_rag_graph(llm_service=fake_llm, retriever_service=fake_retriever)
    manager = ThreadManager(saver)

    t1 = manager.create_thread()
    t2 = manager.create_thread()

    # 1. Greeting follows direct_response path; 1 human + 1 AI message added
    r_greet = graph.invoke(
        {"messages": [HumanMessage(content="Hello")]},
        config={"configurable": {"thread_id": t1}},
    )
    assert r_greet["original_question"] == "Hello"
    assert r_greet["search_required"] is False
    assert r_greet["rewritten_query"] is None
    assert r_greet["sources"] == []
    assert len(fake_retriever.semantic_calls) == 0
    assert [m.type for m in r_greet["messages"]] == ["human", "ai"]

    # 2. Document question follows retrieval -> rerank -> generate -> validate_sources
    r_q1 = graph.invoke(
        {"messages": [HumanMessage(content="What is the UPI limit?")]},
        config={"configurable": {"thread_id": t1}},
    )
    assert r_q1["original_question"] == "What is the UPI limit?"
    assert r_q1["search_required"] is True
    assert r_q1["rewritten_query"] == "What is the UPI limit?"
    assert len(r_q1["retrieved_docs"]) == 3  # c1, c2, c3 deduplicated
    assert len(r_q1["reranked_docs"]) == 3
    assert "fabricated_id_999" in r_q1["source_chunk_ids"]
    assert len(r_q1["sources"]) == 1  # fabricated ID stripped by validate_sources node
    assert len(fake_retriever.semantic_calls) == 1
    assert len(fake_retriever.metadata_calls) == 1
    assert [m.type for m in r_q1["messages"]] == ["human", "ai", "human", "ai"]

    # 3. Follow-up question rewritten using prior conversation history
    r_q2 = graph.invoke(
        {"messages": [HumanMessage(content="Does this change after PIN reset?")]},
        config={"configurable": {"thread_id": t1}},
    )
    assert "cooling period" in (r_q2["rewritten_query"] or "").lower()
    assert len([m for m in r_q2["messages"] if m.type == "human"]) == 3
    assert len([m for m in r_q2["messages"] if m.type == "ai"]) == 3
    # query_understanding saw prior 4 messages before latest human message
    assert fake_llm.understand_calls[-1][1] == 4

    # 4. Separate thread is completely isolated
    r_t2 = graph.invoke(
        {"messages": [HumanMessage(content="Thanks!")]},
        config={"configurable": {"thread_id": t2}},
    )
    assert [m.type for m in r_t2["messages"]] == ["human", "ai"]

    # 5. Deleting thread clears its InMemorySaver state
    assert manager.delete_thread(t1) is True
    assert manager.thread_exists(t1) is False
    assert manager.delete_thread(t1) is False
    state_after_delete = graph.get_state({"configurable": {"thread_id": t1}})
    assert not state_after_delete.values


def test_fastapi_endpoints() -> None:
    settings = Settings(environment="test")
    app = create_app(
        settings=settings,
        llm_service=_FakeLLM(),
        retriever_service=_FakeRetriever(settings),
        preload_models=False,
    )

    with TestClient(app) as client:
        h = client.get("/health")
        assert h.status_code == 200
        assert h.json()["status"] == "healthy"

        ct = client.post("/api/threads")
        assert ct.status_code == 201
        thread_id = ct.json()["thread_id"]

        ch = client.post(
            "/api/chat",
            json={"thread_id": thread_id, "message": "What is the UPI limit?"},
        )
        assert ch.status_code == 200
        body = ch.json()
        assert body["thread_id"] == thread_id
        assert len(body["sources"]) == 1

        bad = client.post("/api/chat", json={"thread_id": thread_id, "message": ""})
        assert bad.status_code == 422

        unk = client.post("/api/chat", json={"thread_id": "unknown-id", "message": "Hi"})
        assert unk.status_code == 404

        st = client.get("/api/ingestion/status")
        assert st.status_code == 200
        assert "index_name" in st.json()

        dt = client.delete(f"/api/threads/{thread_id}")
        assert dt.status_code == 200
        assert dt.json()["deleted"] is True

        after_del = client.post("/api/chat", json={"thread_id": thread_id, "message": "Hi"})
        assert after_del.status_code == 404
