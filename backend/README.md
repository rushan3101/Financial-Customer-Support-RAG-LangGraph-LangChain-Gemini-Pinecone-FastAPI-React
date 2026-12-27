# FinBase Backend – Customer Support RAG API

FastAPI backend powering the FinBase Customer Support Assistant using a state-driven LangGraph workflow, Gemini 3.5 Flash Lite, `models/gemini-embedding-001` embeddings (384 dims), Pinecone serverless vector search, and Pinecone's hosted `bge-reranker-v2-m3` reranker.

**Live Backend:** https://financial-customer-support-rag-langgraph.onrender.com  
**OpenAPI Docs:** https://financial-customer-support-rag-langgraph.onrender.com/docs

> See also: [Root README](../README.md) · [Frontend README](../frontend/README.md)

---

## 1. Backend Overview

The backend separates **offline document ingestion** (run via CLI) from **online conversational serving** (FastAPI + LangGraph). Document ingestion never executes automatically on API startup.

## 2. Backend Architecture

```text
backend/
├── app/
│   ├── main.py                  # FastAPI entrypoint, lifespan singletons, GET /health
│   ├── config.py                # Pydantic Settings, load_dotenv(), filter allowlists
│   ├── routes/
│   │   ├── chat.py              # POST /api/chat, GET /api/ingestion/status
│   │   └── threads.py           # POST /api/threads, DELETE /api/threads/{thread_id}
│   ├── services/
│   │   ├── document_loader.py   # PyMuPDF + pdfplumber fallback & ₹ normalization
│   │   ├── preprocessing.py     # Section/subsection parsing, table assignment, FAQ dedup
│   │   ├── chunking.py          # Section-aware RecursiveCharacterTextSplitter -> Document[]
│   │   ├── embeddings.py        # Singleton HuggingFaceEmbeddings (384-d check)
│   │   ├── ingestion.py         # Idempotent PineconeVectorStore upsert + manifest
│   │   ├── retriever.py         # Semantic/filtered search, dedup, CrossEncoder reranker
│   │   ├── llm_service.py       # Thin ChatGoogleGenerativeAI wrapper + source validator
│   │   ├── thread_manager.py    # Thread UUID registry & InMemorySaver.delete_thread()
│   │   └── graph.py             # Compiled LangGraph StateGraph workflow
│   ├── schemas/
│   │   ├── chat_schema.py       # API & LLM structured output Pydantic models
│   │   └── retrieval_schema.py  # RetrievedChunk schema
│   └── evaluation/
│       ├── test_questions.json  # 36 PDF-grounded evaluation questions
│       └── evaluate.py          # 3-stage retrieval + citation evaluation pipeline
├── scripts/
│   └── ingest_documents.py      # Standalone CLI ingestion script
├── tests/
│   ├── test_extraction_and_chunking.py
│   └── test_rag_and_api.py
├── data/                        # sample_1.pdf .. sample_6.pdf
├── vector_store/                # Local ingestion manifest (NOT the vector DB)
├── data_inspection_report.md
├── requirements.txt             # Full local dev + PDF ingestion dependencies
├── requirements-render.txt      # Lightweight Render runtime deps (84 MiB, no PyTorch/PDF libs)
└── .env.example
```

## 3. LangGraph Workflow

Defined in `app/services/graph.py` as a single `StateGraph(ChatState)` compiled with `InMemorySaver`:

```mermaid
flowchart TD
    START([START]) --> QU[query_understanding]
    QU --> ROUTE1{search_required?}

    ROUTE1 -->|No| DIRECT[direct_response]
    DIRECT --> END1([END])

    ROUTE1 -->|Yes| SEM["retrieve_documents<br/>(Semantic Search, top_k=10)"]
    SEM --> ROUTE2{"use_metadata and<br/>metadata_filter?"}

    ROUTE2 -->|Yes| META["retrieve_documents_metadata<br/>(Filtered Search + Deduplicate)"]
    ROUTE2 -->|No| RERANK["rerank_documents<br/>(Pinecone bge-reranker-v2-m3, top_k=8)"]
    META --> RERANK

    RERANK --> GENERATE[generate_answer]
    GENERATE --> VALIDATE[validate_sources]
    VALIDATE --> END2([END])
```

`retrieve_documents_metadata` executes **conditionally** only when `query_understanding` produces a valid allowlisted `category` and/or `content_type` filter.

## 4. Central `ChatState`

Every node reads from and writes partial updates to a single `ChatState` TypedDict:

| Field | Type | Purpose |
|---|---|---|
| `messages` | `Annotated[list[BaseMessage], add_messages]` | Conversation history merged automatically by LangGraph's `add_messages` reducer |
| `original_question` | `str` | Latest user message text extracted from `messages` |
| `rewritten_query` | `str \| None` | Standalone rewritten query incorporating history (when retrieval is needed) |
| `search_required` | `bool` | Routing flag deciding retrieval vs. `direct_response` |
| `use_metadata` | `bool` | Whether a valid allowlisted metadata filter is active |
| `metadata_filter` | `dict[str, Any] \| None` | Sanitized Pinecone equality filter (`category` / `content_type` only) |
| `retrieved_docs` | `list[RetrievedChunk]` | Semantic results (and deduplicated metadata results if executed) |
| `reranked_docs` | `list[RetrievedChunk]` | Final top-K chunks sorted by CrossEncoder relevance score |
| `answer` | `str \| None` | Generated customer-support answer |
| `source_chunk_ids` | `list[str]` | Raw chunk IDs cited by Gemini before validation |
| `sources` | `list[SourceCitation]` | Verified citations resolved from actual chunk metadata |
| `error` | `str \| None` | Optional error information |

**`add_messages` reducer:** The API invokes the graph with only the new `HumanMessage`. `direct_response` and `validate_sources` return only `{"messages": [AIMessage(content=...)]}`, preventing duplicate user messages.

## 5. Query Understanding

The `query_understanding` node calls `GeminiLLMService.understand_query(original_question, history)` using structured output (`QueryUnderstanding`), then sanitizes `metadata_filter` via `sanitize_metadata_filter()`.

- Greetings/thanks/conversational messages → `search_required=False`.
- Follow-ups → rewritten into standalone queries using prior messages.
- Allowed filter fields → `category` and `content_type` only.

## 6. Retrieval Nodes

1. **`retrieve_documents`:** Executes semantic similarity search via `PineconeVectorStore.similarity_search_with_score`.
2. **`retrieve_documents_metadata`:** Runs conditionally when `use_metadata` and `metadata_filter` are set, then deduplicates against `state["retrieved_docs"]`.

## 7. Semantic Retrieval

Queries `finbase-knowledge-base` using `GoogleGenerativeAIEmbeddings` (`models/gemini-embedding-001`, 384 dims) with `SEMANTIC_TOP_K=10`.

## 8. Metadata-Based Retrieval

Uses the same Pinecone index with a filter restricted strictly to:
- `category`: `fixed_deposits_wealth`, `payments_upi`, `credit_cards`, `savings_accounts`, `personal_loans`, `kyc_security`
- `content_type`: `paragraph`, `list`, `table`, `faq`

Disallowed fields (including `source_file` and `document_code`) and invalid values are discarded; if nothing valid remains, the graph routes straight to `rerank_documents` (semantic-only).

## 9. Deduplication

`deduplicate_chunks(semantic_chunks, metadata_chunks)` merges strictly by deterministic `chunk_id`. When a chunk appears in both branches, the higher vector score is kept and `retrieval_source` is marked `"both"`.

## 10. Reranking

`RerankerService` uses Pinecone's hosted Inference Reranker (`pc.inference.rerank` with `bge-reranker-v2-m3`), eliminating local PyTorch memory overhead while returning the top `FINAL_TOP_K=8` chunks.

## 11. Answer Generation

`generate_answer` calls `GeminiLLMService.generate_grounded_answer(question, history, context_chunks)` using `gemini-3.5-flash-lite` (`temperature=0.0`) and structured output (`RAGResponse`: `answer`, `source_chunk_ids`). Prompts enforce strict grounding, exact financial values, and returning no chunk IDs when evidence is insufficient.

## 12. Source Validation

`validate_sources` runs `validate_and_resolve_sources(source_chunk_ids, reranked_docs)`. Any `chunk_id` not present in `reranked_docs` is rejected and logged; valid citations are resolved from actual metadata (`source`, `document_title`, `section`, `section_id`) and deduplicated. The final `AIMessage` is then appended to `messages`.

## 13. Conversation Memory and Thread Management

- **Checkpointer:** LangGraph `InMemorySaver` keyed by `config={"configurable": {"thread_id": thread_id}}`.
- **Thread manager (`thread_manager.py`):** Tracks active UUIDs and calls `checkpointer.delete_thread(thread_id)` on deletion.
- **Isolation:** Each thread has its own checkpoint state; messages never leak across threads.
- **Deployment note:** `InMemorySaver` is RAM-only (lost on restart, not shared across workers). Deploy with `--workers 1`.

## 14. Document Ingestion Pipeline

Executed separately via `python scripts/ingest_documents.py` (`--dry-run` and `--force` flags supported). Tracks file SHA-256 hashes, config, and chunk IDs in `vector_store/ingestion_manifest.json`. Uses rate-limited batching (`25` chunks/batch, `16s` spacing, automatic `429` retry/backoff) for Gemini's free-tier embedding quota (`100` embeds/min) and automatically re-ingests if the Pinecone index is empty (`total_vector_count == 0`).

## 15. PDF Extraction and Preprocessing

- Primary text/block extraction: `pymupdf` (1-indexed page numbers).
- Table & low-text fallback: `pdfplumber` (merges cross-page continuation tables).
- Rupee glyph fix: `I<digit>` / `n<digit>` → `₹<digit>`.
- Strips Page 1 placeholder TOC links and literal markdown symbols.
- Assigns tables to owning sections via vertical bounding-box position.
- Deduplicates repeated FAQ templates across all 6 PDFs (100 → 10 unique FAQs per document).

## 16. Chunking and Metadata

Uses `RecursiveCharacterTextSplitter` (`CHUNK_SIZE=1000`, `CHUNK_OVERLAP=150`) to produce **308 LangChain `Document` objects**:
- Sections are never mixed across chunks.
- Table headers are repeated on every split chunk.
- FAQ Q&A pairs remain atomic.
- Deterministic `id` derived from `source_file`, `section_id`, `chunk_index`, and SHA-256 hash.

## 17. Embedding Generation

`EmbeddingService` (`embeddings.py`) wraps `langchain_google_genai.GoogleGenerativeAIEmbeddings` (`models/gemini-embedding-001`, `output_dimensionality=384`) as a thread-safe singleton and verifies vector dimension equals `384`.

## 18. Pinecone Configuration

- Package versions: `pinecone>=6.0.0,<9.0.0` (aligned with `langchain-pinecone==0.3.0`).
- Index: `finbase-knowledge-base`, dimension `384`, metric `cosine`, serverless (`aws` / `us-east-1`).
- Operations use `PineconeVectorStore.add_documents`, `similarity_search_with_score`, and `delete`.

## 19. API Endpoints

- `GET /health` → `{ status, environment, gemini_configured, pinecone_configured, models_loaded }`
- `POST /api/threads` (`201`) → `{ thread_id }`
- `DELETE /api/threads/{thread_id}` → `{ thread_id, deleted, message }`
- `POST /api/chat` → Request `{ thread_id, message }` | Response `{ thread_id, answer, sources: [{ source, document_title, section, section_id }] }`
- `GET /api/ingestion/status` → Read-only metadata from `vector_store/ingestion_manifest.json`

## 20. Environment Variables

`app/config.py` calls `load_dotenv(BACKEND_ROOT / ".env", override=False)` so external SDKs (including LangSmith) pick up variables from `backend/.env` without overriding platform env vars.

Key variables in `backend/.env.example`: `GOOGLE_API_KEY`, `GEMINI_MODEL`, `PINECONE_API_KEY`, `PINECONE_INDEX_NAME`, `PINECONE_CLOUD`, `PINECONE_REGION`, `PINECONE_NAMESPACE`, `EMBEDDING_MODEL`, `RERANKER_MODEL`, `SEMANTIC_TOP_K`, `METADATA_TOP_K`, `FINAL_TOP_K`, `CHUNK_SIZE`, `CHUNK_OVERLAP`, `DATA_DIR`, `VECTOR_STORE_DIR`, `ENVIRONMENT`, `LOG_LEVEL`, `LANGCHAIN_TRACING_V2`, `LANGCHAIN_ENDPOINT`, `LANGCHAIN_API_KEY`, `LANGCHAIN_PROJECT`.

## 21. Installation

```bash
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1   # Windows PowerShell
# source .venv/bin/activate  # Linux/macOS
pip install -r requirements.txt
cp .env.example .env
```

## 22. Running the Backend

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

OpenAPI docs: `http://localhost:8000/docs`.

## 23. Running Document Ingestion

```bash
python scripts/ingest_documents.py --dry-run   # Extraction & chunking check only
python scripts/ingest_documents.py             # Live upsert (skips unchanged files unless index is empty)
python scripts/ingest_documents.py --force     # Force re-processing and upsert
```

## 24. Evaluation

```bash
# Validate test_questions.json
python -m app.evaluation.evaluate --validate-only

# Retrieval-only evaluation (0 Gemini calls)
python -m app.evaluation.evaluate --output evaluation_results.json

# Retrieval + final LLM citation evaluation (rate-limited for free tier)
python -m app.evaluation.evaluate --include-generation --requests-per-minute 10 --output evaluation_results.json

# Resume from checkpoint
python -m app.evaluation.evaluate --include-generation --resume --output evaluation_results.json
```

Latest measured results (`backend/evaluation_results.json`, 35 questions, *measured prior to switching to hosted `gemini-embedding-001` + `bge-reranker-v2-m3`*):
- **Retrieval (`semantic_metadata_reranked`):** `Recall@10=0.9714`, `Hit Rate@8=0.9714`, `Precision@8=0.1893`, `MRR=0.6381`.
- **Final LLM Citations (validated sources):** `Recall=0.8857`, `Hit Rate=0.8857`, `Precision=0.5500`, `MRR=0.6952`.

Unit tests (mocked external APIs):
```bash
pytest -v
```

## 25. Error Handling and Limitations

- Clear HTTP status codes (`404`, `422`, `502`, `503`) with safe error messages (no stack traces or secrets leaked).
- `CORSMiddleware` is enabled in `app/main.py` for `http://localhost:5173`, `http://127.0.0.1:5173`, and `https://*.onrender.com`.
- `InMemorySaver` does not persist across restarts or scale across multiple workers.
- No SSE/token streaming on `POST /api/chat`.
- **Render deployment:** Build command `pip install -r requirements-render.txt`, start command `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1` (**84 MiB** build, runs comfortably on the 512 MiB free tier with zero local PyTorch).
