# FinBase – AI-Powered Customer Support Assistant

A document-grounded conversational customer-support application built using Retrieval-Augmented Generation (RAG). Users interact with a floating AI support assistant on the FinBase landing page to get accurate, cited answers derived directly from FinBase's official financial policy PDFs.

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-StateGraph-1C3C3C)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.7-3178C6?logo=typescript&logoColor=white)
![Pinecone](https://img.shields.io/badge/Pinecone-Vector_DB-000000)

> **Component Documentation:** [Backend README](./backend/README.md) · [Frontend README](./frontend/README.md)

---

## Table of Contents

- [FinBase – AI-Powered Customer Support Assistant](#finbase--ai-powered-customer-support-assistant)
  - [Table of Contents](#table-of-contents)
  - [1. Project Title](#1-project-title)
  - [2. Problem Statement](#2-problem-statement)
  - [3. Project Overview](#3-project-overview)
  - [4. Features](#4-features)
    - [RAG Features](#rag-features)
    - [Conversational Features](#conversational-features)
    - [Frontend Features](#frontend-features)
  - [5. Technology Stack](#5-technology-stack)
  - [6. System Architecture](#6-system-architecture)
    - [Offline Document Ingestion (`scripts/ingest_documents.py`)](#offline-document-ingestion-scriptsingest_documentspy)
    - [Online Customer Support (FastAPI + React)](#online-customer-support-fastapi--react)
  - [7. RAG Pipeline Explanation](#7-rag-pipeline-explanation)
  - [8. Dataset Description](#8-dataset-description)
  - [9. Document Preprocessing](#9-document-preprocessing)
  - [10. Chunking Strategy](#10-chunking-strategy)
  - [11. Embedding Model](#11-embedding-model)
  - [12. Vector Database](#12-vector-database)
    - [Metadata Schema](#metadata-schema)
  - [13. Retrieval Strategy](#13-retrieval-strategy)
  - [14. LLM and Prompt Strategy](#14-llm-and-prompt-strategy)
  - [15. API Documentation](#15-api-documentation)
    - [`POST /api/chat` Example](#post-apichat-example)
  - [16. Installation Instructions](#16-installation-instructions)
    - [Prerequisites](#prerequisites)
  - [17. Environment Variables](#17-environment-variables)
    - [Backend (`backend/.env` from `backend/.env.example`)](#backend-backendenv-from-backendenvexample)
    - [Frontend (`frontend/.env` from `frontend/.env.example`)](#frontend-frontendenv-from-frontendenvexample)
  - [18. Running the Backend](#18-running-the-backend)
  - [19. Running the Frontend](#19-running-the-frontend)
  - [20. Evaluation Methodology](#20-evaluation-methodology)
  - [21. Evaluation Results](#21-evaluation-results)
    - [Retrieval Stage Comparison](#retrieval-stage-comparison)
    - [Final LLM Citation Evaluation (Validated Sources)](#final-llm-citation-evaluation-validated-sources)
    - [Improvements Made After Testing](#improvements-made-after-testing)
  - [22. Deployment URL](#22-deployment-url)
  - [23. Limitations](#23-limitations)
  - [24. Future Improvements](#24-future-improvements)

---

## 1. Project Title

**FinBase – AI-Powered Customer Support Assistant**

A full-stack, document-grounded conversational RAG assistant for FinBase customer support across Fixed Deposits & Wealth, Payments & UPI, Credit Cards, Digital Savings Accounts, Personal Loans, and KYC & Security.

---

## 2. Problem Statement

Financial service providers maintain extensive product guidelines, Standard Operating Procedures (SOPs), fee schedules, interest-rate matrices, and compliance rules spread across long PDF documents.

- **Scale & fragmentation:** Across six policy documents totaling 152 pages, policies, exceptions, and tabular fee schedules are interspersed with operational clauses and repeated FAQs.
- **Manual search friction:** Customers and support agents struggle to quickly pinpoint exact rules (e.g., premature withdrawal penalties, cooling-period limits, foreclosure charges, or fraud liability windows).
- **Need for contextual support:** Customers ask follow-up questions that depend on prior turns (e.g., *"Does this change after resetting my PIN?"*).
- **Hallucination risk:** Answering financial questions without strict source grounding risks fabricating fees, interest rates, or timelines.

---

## 3. Project Overview

The repository contains two applications:

- **[`backend/`](./backend/README.md):** FastAPI REST API orchestrating a 7-node LangGraph `StateGraph` workflow backed by Gemini 3.5 Flash Lite, `models/gemini-embedding-001` embeddings (384 dims), Pinecone serverless vector search, and Pinecone's hosted `bge-reranker-v2-m3` reranker. Document ingestion runs offline via a standalone CLI script.
- **[`frontend/`](./frontend/README.md):** React + Vite + TypeScript + Tailwind CSS landing page featuring a bottom-right floating AI customer-support assistant with Markdown rendering, collapsible source citations, multi-thread history stored in `localStorage`, and responsive desktop/mobile layouts.

---

## 4. Features

### RAG Features
- Standalone offline PDF ingestion with PyMuPDF and `pdfplumber` table fallback.
- Structure-aware preprocessing (Indian Rupee glyph normalization, section/subsection detection, cross-page table merging, and duplicate FAQ template collapsing).
- Section-aware chunking returning LangChain `Document` objects with deterministic chunk IDs.
- Semantic retrieval from Pinecone (`top_k=10`).
- Conditional metadata-filtered retrieval from Pinecone (`top_k=10`) restricted to allowlisted `category` and `content_type` fields.
- Chunk deduplication by deterministic `chunk_id`.
- CrossEncoder reranking (`top_k=8`).
- Document-grounded answer generation with structured `source_chunk_ids` output.
- Backend citation validation that drops fabricated chunk IDs and resolves source metadata from actual retrieved chunks.

### Conversational Features
- Multi-turn conversations scoped by UUID `thread_id`.
- Structured query understanding (`search_required`, `rewritten_query`, `use_metadata`, `metadata_filter`).
- Follow-up query rewriting using prior conversation history.
- Direct conversational routing for greetings and acknowledgments without unnecessary retrieval.
- In-memory thread persistence via LangGraph's `InMemorySaver` with explicit thread deletion (`delete_thread`).

### Frontend Features
- FinBase landing page (Header, Hero, four Product Cards, Support section, Footer).
- Floating AI customer-support assistant in the bottom-right corner.
- **New Chat** (reuses an existing valid empty thread instead of creating duplicate blank threads).
- **Clear Chat** (confirmation dialog, deletes active thread on backend, starts a fresh thread).
- **Chat History** (stored locally in `localStorage`, supports switching and per-conversation deletion; empty `0 msg` threads are not persisted).
- Markdown rendering (headings, lists, bold, inline code, and GFM tables).
- Collapsible source reference cards displaying verified backend metadata.
- Honest generic processing indicator (`"Processing your question..."`).
- Graceful handling of backend unavailability and expired threads (`404` after restart).
- Responsive desktop and mobile interface.

---

## 5. Technology Stack

| Category | Technology | Version / Model |
|---|---|---|
| Backend API | FastAPI + Uvicorn | `fastapi>=0.115.0`, `uvicorn[standard]>=0.30.0` |
| Config & Validation | Pydantic / Pydantic Settings | `pydantic>=2.9.0`, `pydantic-settings>=2.5.0` |
| Workflow Orchestration | LangGraph (`StateGraph`, `InMemorySaver`) | `langgraph>=1.0.0` |
| LLM | Google Gemini via `langchain-google-genai` | `gemini-3.5-flash-lite` |
| Embeddings | Google Gemini via `langchain-google-genai` | `models/gemini-embedding-001` (`output_dimensionality=384`) |
| Vector Database | Pinecone via `langchain-pinecone` | `pinecone>=6.0.0,<9.0.0` (installed `8.1.2`), `langchain-pinecone>=0.2.0` |
| Reranker | Pinecone Hosted Inference Reranker | `bge-reranker-v2-m3` (`pc.inference.rerank`) |
| PDF Extraction | PyMuPDF + `pdfplumber` fallback | `pymupdf>=1.25.0`, `pdfplumber>=0.11.0` |
| Text Splitting | LangChain Text Splitters | `RecursiveCharacterTextSplitter` (`langchain-text-splitters>=0.3.0`) |
| Observability | LangSmith (optional, via `.env`) | Enabled when `LANGCHAIN_TRACING_V2=true` |
| Frontend | React + Vite + TypeScript | `react@^19.0.0`, `vite@^6.0.7`, `typescript@^5.7.2` |
| Styling & Icons | Tailwind CSS + Lucide React | `tailwindcss@^4.0.0`, `lucide-react@^0.469.0` |
| HTTP & Markdown | Axios + React Markdown + `remark-gfm` | `axios@^1.7.9`, `react-markdown@^9.0.1`, `remark-gfm@^4.0.0` |
| Testing | pytest + httpx | `pytest>=8.3.0`, `httpx>=0.27.0` |
| Deployment Target | Render (Web Service + Static Site) | Live on Render free tier |

---

## 6. System Architecture

### Offline Document Ingestion (`scripts/ingest_documents.py`)

```mermaid
flowchart LR
    A[6 FinBase PDFs] --> B[PyMuPDF + pdfplumber]
    B --> C[Preprocessing]
    C --> D[Section-Aware Chunking]
    D --> E["Gemini Embeddings<br/>(gemini-embedding-001)"]
    E --> F[(Pinecone Vector Store)]
```

### Online Customer Support (FastAPI + React)

```mermaid
flowchart TD
    Q([User Query]) --> QU[query_understanding]

    QU -->|No retrieval| DR[direct_response]
    DR --> OUT([Answer])

    QU -->|Retrieval needed| SEM[Semantic Retrieval]
    SEM --> VS[(Pinecone Vector Store)]
    VS --> CHK{Metadata filter?}

    CHK -->|Yes| META["Metadata Retrieval<br/>(category / content_type)"]
    META --> VS2[(Pinecone Vector Store)]
    VS2 --> DEDUP["Deduplicate"]
    DEDUP --> RERANK["Rerank<br/>(bge-reranker-v2-m3)"]
    RERANK --> GEM[Gemini 3.5 Flash Lite]

    CHK -->|No| RERANK
    RERANK --> GEM
    GEM --> VAL[Source Validation]
    VAL --> OUT2([Answer + Citations])
```

---

## 7. RAG Pipeline Explanation

1. **User submits a question** via the floating assistant to `POST /api/chat` with `thread_id` and `message`.
2. **Query understanding (`query_understanding`):** Gemini inspects the latest user message alongside conversation history from `state["messages"]`.
3. **Retrieval routing:** If the message is a greeting, acknowledgment, or purely conversational, the graph routes to `direct_response` and skips retrieval.
4. **Query rewriting:** Follow-up questions are rewritten into standalone queries incorporating conversation context.
5. **Semantic retrieval (`retrieve_documents`):** Queries Pinecone with `models/gemini-embedding-001` embeddings (`output_dimensionality=384`, `SEMANTIC_TOP_K=10`).
6. **Optional metadata-filtered retrieval (`retrieve_documents_metadata`):** If Gemini suggested a valid `category` and/or `content_type` filter (validated against the backend allowlist), performs a second Pinecone similarity search (`METADATA_TOP_K=10`).
7. **Deduplication:** Combines semantic and metadata results strictly by deterministic `chunk_id`.
8. **Reranking (`rerank_documents`):** Scores `(query, chunk.text)` pairs using Pinecone's hosted `bge-reranker-v2-m3` reranker and retains the top `FINAL_TOP_K=8` chunks.
9. **Context construction:** Formats the top 8 chunks with explicit `chunk_id`, `source`, `section`, and page headers.
10. **Grounded answer generation (`generate_answer`):** Gemini 3.5 Flash Lite generates a structured `RAGResponse` (`answer` + `source_chunk_ids`), constrained strictly to the retrieved context.
11. **Citation validation (`validate_sources`):** Verifies every returned `chunk_id` against the actual reranked chunks, drops any unknown/fabricated IDs, and resolves `source`, `document_title`, `section`, and `section_id` from real metadata.
12. **Final response:** Appends the `AIMessage` via LangGraph's `add_messages` reducer and returns `{ thread_id, answer, sources }` to the frontend.

---

## 8. Dataset Description

The knowledge base in `backend/data/` consists of **6 FinBase PDF documents** (**152 pages total**, ~337 KB on disk):

| Filename | Size | Pages | Document Title | Document Code | Category |
|---|---:|---:|---|---|---|
| `sample_1.pdf` | 56 KB | 25 | FinBase Fixed Deposits & Wealth Products Master Guidelines | `FB-POL-FDW-2026-V3` | `fixed_deposits_wealth` |
| `sample_2.pdf` | 55 KB | 25 | FinBase Payments, UPI & Refund Settlement SOP | `FB-SOP-PAY-2026-V4` | `payments_upi` |
| `sample_3.pdf` | 58 KB | 26 | FinBase Credit Cards Comprehensive Handbook & Cardholder Agreement | `FB-POL-CC-2026-V5` | `credit_cards` |
| `sample_4.pdf` | 54 KB | 25 | FinBase Digital Savings Accounts & Banking Operations Manual | `FB-POL-SAV-2026-V3` | `savings_accounts` |
| `sample_5.pdf` | 59 KB | 26 | FinBase Personal Loans Master Policy & Operational Manual | `FB-POL-PL-2026-V4` | `personal_loans` |
| `sample_6.pdf` | 56 KB | 25 | FinBase KYC Verification, Compliance & Security Master Document | `FB-POL-KYC-SEC-2026-V5` | `kyc_security` |

Each PDF contains core policy sections, numbered operational/standards sections with structured tables, summary fee/SLA matrices (in most documents), and 100 FAQ entries (10 unique core questions repeated 10 times with different clause/audit reference IDs).

---

## 9. Document Preprocessing

Implemented in `backend/app/services/document_loader.py` and `backend/app/services/preprocessing.py`:

- **Primary extraction:** `pymupdf` extracts page text and bounding-box layout blocks page by page, preserving 1-indexed page numbers.
- **Table & low-text fallback:** `pdfplumber` extracts tables with headers/rows and provides text extraction fallback if a page yields fewer than 50 characters from PyMuPDF.
- **Cross-page table handling:** Continuation rows spanning page breaks are detected and merged under the preceding table's header.
- **Rupee glyph normalization:** Fixes font-encoded `₹` artifacts (`I<digit>` from PyMuPDF and `n<digit>` from `pdfplumber` → `₹<digit>`).
- **Heading & section parsing:** Deterministic regex detection for `Section N: <Title>`, subsections (`N.M <Title>`), and FAQs (`Q###:`). Tables are assigned to their owning section using vertical `bbox` positions.
- **Cleanup:** Removes Page 1 placeholder TOC links and literal `**`/backtick markdown artifacts while preserving numeric values, identifiers, and policy conditions.
- **FAQ deduplication:** Collapses the 100 repeated FAQ templates per PDF into **10 unique canonical Q&A entries** per document (60 total across 6 PDFs).
- **Metadata extraction:** Parses `document_title`, `document_code`, `effective_date`, `issuing_authority`, and `classification` from Page 1 text (since embedded PDF metadata titles are `(anonymous)`).

---

## 10. Chunking Strategy

Implemented in `backend/app/services/chunking.py` using LangChain's `RecursiveCharacterTextSplitter` and returning LangChain `Document` objects:

- **Configured values:** `CHUNK_SIZE=1000`, `CHUNK_OVERLAP=150`.
- **Section-aware splitting:** Splits strictly within individual sections so unrelated policies are never combined.
- **Table preservation:** Formats tables as pipe-delimited rows with column headers repeated whenever a large table is split.
- **Atomic FAQs:** Keeps each FAQ question-answer pair together in a single chunk.
- **Contextual header:** Prepends `Document`, `Category`, `Section`, and optional `Subsection` to `page_content` for standalone readability.
- **Deterministic IDs:** Generated from `source_file`, `section_id`, `chunk_index`, and a SHA-256 content hash prefix.
- **Total indexed chunks:** **308 chunks** across 132 sections (50 + 50 + 57 + 51 + 54 + 46).

---

## 11. Embedding Model

- **Model:** `models/gemini-embedding-001` via `langchain_google_genai.GoogleGenerativeAIEmbeddings`.
- **Dimension:** `384` (configured via `output_dimensionality=384` and verified on every call).
- **Consistency:** The exact same model and dimension are used for both offline document ingestion and online query embedding.
- **Why changed:** Migrated from local `sentence-transformers/all-MiniLM-L6-v2` to fit within Render's free 512 MiB RAM limit without loading PyTorch at runtime. All 308 chunks in Pinecone were re-ingested with `models/gemini-embedding-001` using rate-limited batching (`25` chunks/batch, `16s` spacing, automatic `429` retry/backoff).

---

## 12. Vector Database

- **Provider:** Pinecone Serverless (cosine similarity, dimension `384`, index `finbase-knowledge-base`, default `aws` / `us-east-1`).
- **Integration:** `langchain_pinecone.PineconeVectorStore` (`add_documents`, `similarity_search_with_score`, `delete`).
- **Idempotency:** Tracks SHA-256 file hashes, chunk IDs, and configuration in `backend/vector_store/ingestion_manifest.json`. Automatically re-ingests if the Pinecone index is empty (`total_vector_count == 0`).

### Metadata Schema

| Field | Stored in Pinecone | Allowed for Filtering | Purpose |
|---|:---:|:---:|---|
| `category` | Yes | **Yes** | Document domain slug (`fixed_deposits_wealth`, `payments_upi`, `credit_cards`, `savings_accounts`, `personal_loans`, `kyc_security`) |
| `content_type` | Yes | **Yes** | Block type (`paragraph`, `list`, `table`, `faq`) |
| `chunk_id` | Yes | No | Deterministic vector/chunk identifier & deduplication key |
| `source_file` | Yes | No | Source PDF filename for citations |
| `document_code` | Yes | No | Official policy code |
| `document_title` | Yes | No | Human-readable title for citations |
| `section_id` | Yes | No | Section number/ID for citations |
| `section_title` | Yes | No | Section heading for citations |
| `subsection` | Yes | No | Optional subsection label |
| `page_start` / `page_end` | Yes | No | Source PDF page span |
| `chunk_index` | Yes | No | Ordering within section |

---

## 13. Retrieval Strategy

- **Semantic retrieval:** Cosine similarity search against Pinecone with `SEMANTIC_TOP_K=10`.
- **Metadata-filtered retrieval:** Executed conditionally when `query_understanding` sets `use_metadata=true` with a valid filter. Only `category` and `content_type` are permitted by `sanitize_metadata_filter()`; any unsupported key (such as `source_file` or `document_code`) or unknown value is discarded, falling back to semantic-only retrieval (`METADATA_TOP_K=10`).
- **Deduplication:** Merges semantic and metadata results strictly by `chunk_id`, retaining the higher vector score and marking overlap as `retrieval_source="both"`.
- **Reranking:** Scores all unique candidates via Pinecone's hosted Inference Reranker (`bge-reranker-v2-m3`) and keeps `FINAL_TOP_K=8` chunks for answer generation (zero local PyTorch/GPU memory usage).

---

## 14. LLM and Prompt Strategy

- **Model:** `gemini-3.5-flash-lite` via `ChatGoogleGenerativeAI` (`temperature=0.0`).
- **Query understanding prompt:** Uses structured output (`QueryUnderstanding`) to decide `search_required`, rewrite follow-up questions into standalone queries using conversation history, and optionally suggest `category`/`content_type` filters.
- **Direct response prompt:** Handles greetings, thanks, and conversational turns without inventing policy details or hitting Pinecone.
- **Grounded answer generation prompt:** Uses structured output (`RAGResponse` with `answer` and `source_chunk_ids`). Instructs Gemini to answer only from retrieved context, preserve exact numbers/fees/₹ amounts/timelines/exceptions, avoid extrapolating, and return an empty `source_chunk_ids` list when evidence is insufficient.
- **Citation validation:** The backend's `validate_sources` node checks every returned `chunk_id` against `state["reranked_docs"]` and drops any unverified ID before building the final `SourceCitation` list.

---

## 15. API Documentation

Base URL (local): `http://localhost:8000`

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/health` | Service health and configuration flags (no secrets exposed) |
| `POST` | `/api/threads` | Create a new UUID conversation thread (`201 Created`) |
| `DELETE` | `/api/threads/{thread_id}` | Delete a thread and clear its `InMemorySaver` state |
| `POST` | `/api/chat` | Send a user message through the LangGraph RAG workflow |
| `GET` | `/api/ingestion/status` | Read-only summary from `vector_store/ingestion_manifest.json` |

### `POST /api/chat` Example

Request:
```json
{
  "thread_id": "550e8400-e29b-41d4-a716-446655440000",
  "message": "What is my liability if I report unauthorized fraud within 3 days?"
}
```

Response (`200 OK`):
```json
{
  "thread_id": "550e8400-e29b-41d4-a716-446655440000",
  "answer": "If you report unauthorized electronic fraud within 3 calendar days of receiving the transaction alert, you have Zero Liability (100% refund)...",
  "sources": [
    {
      "source": "sample_6.pdf",
      "document_title": "FinBase KYC Verification, Compliance & Security Master Document",
      "section": "Electronic Fraud & Zero Liability Policy",
      "section_id": "5"
    }
  ]
}
```

Error codes: `404` (unknown/deleted/expired thread), `422` (empty/invalid message), `502` (upstream LLM/vector error), `503` (missing credentials or uninitialized service).

**Frontend communication:** The React app uses Axios (`frontend/src/services/api.ts`) for all JSON requests. In local development, Vite proxies `/api` and `/health` to `http://localhost:8000`. The backend does not currently implement SSE/token streaming.

---

## 16. Installation Instructions

### Prerequisites
- Python `3.11+`
- Node.js `18+` (developed on `v24.11.1`) and `npm`
- Google Gemini API key
- Pinecone API key and account

See [Backend README](./backend/README.md) and [Frontend README](./frontend/README.md) for detailed component setup.

---

## 17. Environment Variables

### Backend (`backend/.env` from `backend/.env.example`)

| Variable | Description | Required |
|---|---|---|
| `GOOGLE_API_KEY` | Google AI Studio API key for Gemini | Yes |
| `GEMINI_MODEL` | Gemini model ID (default: `gemini-3.5-flash-lite`) | No |
| `PINECONE_API_KEY` | Pinecone API key | Yes |
| `PINECONE_INDEX_NAME` | Pinecone index name (default: `finbase-knowledge-base`) | Yes |
| `PINECONE_CLOUD` | Serverless cloud (default: `aws`) | No |
| `PINECONE_REGION` | Serverless region (default: `us-east-1`) | No |
| `PINECONE_NAMESPACE` | Optional Pinecone namespace (default: empty) | No |
| `EMBEDDING_MODEL` | Gemini embedding model (default: `models/gemini-embedding-001`) | No |
| `RERANKER_MODEL` | Pinecone hosted reranker model (default: `bge-reranker-v2-m3`) | No |
| `SEMANTIC_TOP_K` | Semantic search top-K (default: `10`) | No |
| `METADATA_TOP_K` | Metadata-filtered search top-K (default: `10`) | No |
| `FINAL_TOP_K` | Top-K kept after reranking (default: `8`) | No |
| `CHUNK_SIZE` | Text splitter chunk size (default: `1000`) | No |
| `CHUNK_OVERLAP` | Text splitter overlap (default: `150`) | No |
| `DATA_DIR` | PDF source directory (default: `data`) | No |
| `VECTOR_STORE_DIR` | Local manifest directory (default: `vector_store`) | No |
| `ENVIRONMENT` | `development`, `staging`, `production`, or `test` | No |
| `LOG_LEVEL` | Logging level (default: `INFO`) | No |
| `LANGCHAIN_TRACING_V2` | Enable LangSmith tracing (`true`/`false`) | No |
| `LANGCHAIN_ENDPOINT` | LangSmith endpoint (`https://api.smith.langchain.com`) | No |
| `LANGCHAIN_API_KEY` | LangSmith API key (required only if tracing enabled) | No |
| `LANGCHAIN_PROJECT` | LangSmith project name | No |

### Frontend (`frontend/.env` from `frontend/.env.example`)

| Variable | Description | Required |
|---|---|---|
| `VITE_API_BASE_URL` | Backend API base URL (leave empty in dev to use Vite proxy) | Production only |

---

## 18. Running the Backend

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux/macOS:
source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env  # Populate GOOGLE_API_KEY and PINECONE_API_KEY

# Run ingestion separately (never runs automatically on API startup)
python scripts/ingest_documents.py

# Start FastAPI server (single worker required for InMemorySaver)
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

---

## 19. Running the Frontend

```bash
cd frontend
npm install
cp .env.example .env  # Optional in dev (Vite proxies /api and /health to :8000)

# Start development server at http://localhost:5173
npm run dev

# Build for production
npm run build
```

---

## 20. Evaluation Methodology

Implemented in `backend/app/evaluation/evaluate.py` using the manually curated and verified dataset `backend/app/evaluation/test_questions.json` (**36 questions**: 35 answerable across all 6 PDFs + 1 `insufficient_evidence` question).

- **Retrieval metrics** (strictly matching `document` + `section`): `Recall@10`, `Hit Rate@8`, `Precision@8`, and `MRR`, comparing 3 stages:
  1. `semantic_only`
  2. `semantic_plus_metadata`
  3. `semantic_metadata_reranked`
- **Citation evaluation** (`--include-generation`, rate-limited for Gemini free tier with exponential backoff & `--resume`): `Recall`, `Hit Rate`, `Precision`, and `MRR` computed on the LLM's final validated sources from `validate_and_resolve_sources`.
- **Answer correctness, groundedness/faithfulness, completeness:** Not automatically scored by an LLM judge in the current script.
- **Unsupported question handling:** Included in the dataset (`Q036`), not quantitatively scored by the automated retrieval runner because it has no `expected_sources`.

---

## 21. Evaluation Results

Actual measured results recorded in `backend/evaluation_results.json` across **35 evaluated questions** *(captured on the earlier local `all-MiniLM-L6-v2` + `ms-marco-MiniLM-L-6-v2` stack prior to migrating to hosted `gemini-embedding-001` + `bge-reranker-v2-m3` for Render 512 MiB deployment; re-running evaluation on the hosted stack is pending)*:

### Retrieval Stage Comparison

| Stage | Recall@10 | Hit Rate@8 | Precision@8 | MRR |
|---|---:|---:|---:|---:|
| `semantic_only` | `0.9429` | `0.9429` | `0.1893` | `0.5667` |
| `semantic_plus_metadata` | `0.9429` | `0.9429` | `0.1893` | `0.5690` |
| `semantic_metadata_reranked` | **`0.9714`** | **`0.9714`** | `0.1893` | **`0.6381`** |

### Final LLM Citation Evaluation (Validated Sources)

| Metric | Measured Score |
|---|---:|
| Recall | `0.8857` |
| Hit Rate | `0.8857` |
| Precision | `0.5500` |
| MRR | `0.6952` |

### Improvements Made After Testing
- Fixed Rupee glyph extraction (`I<digit>` / `n<digit>` → `₹<digit>`) so monetary values embed and match accurately.
- Fixed FAQ suffix regex to collapse `sample_4.pdf` `(Operational inquiry N)` duplicates, reducing total chunks from 398 to **308**.
- Restricted metadata filtering strictly to `category` and `content_type` (excluding `source_file` and `document_code` from LLM filters).
- Added CrossEncoder reranking, improving `Recall@10` from `0.9429` → **`0.9714`** and `MRR` from `0.5690` → **`0.6381`**.
- Added rate limiting, exponential-backoff retries, checkpointing, and final citation evaluation in `evaluate.py`.
- Note: `Precision@8` is low (`0.1893`) because 8 chunks are passed into context while each question expects only 1–2 sections; evaluating the LLM's final cited sources raises precision to **`0.5500`** and MRR to **`0.6952`**.

---

## 22. Deployment URL

- **Frontend URL (Render Static Site):** https://finbase-customer-support-frontend-rk3h.onrender.com
- **Backend URL (Render Web Service, 512 MiB Free Tier):** https://financial-customer-support-rag-langgraph.onrender.com
- **API Documentation (Swagger UI):** https://financial-customer-support-rag-langgraph.onrender.com/docs

> Deployed with `backend/requirements-render.txt` (**84 MiB** build, down from **3.5 GiB** with CUDA PyTorch) and `CORSMiddleware` allowing `localhost:5173`, `127.0.0.1:5173`, and `https://*.onrender.com`.

---

## 23. Limitations

- **In-memory conversation state:** `InMemorySaver` stores checkpoints in RAM only; threads are lost on restart and not shared across multiple workers (requires `--workers 1`).
- **No response streaming:** `POST /api/chat` returns a single JSON response; token/SSE streaming is not yet implemented.
- **No authentication:** The header Login button is visual only; threads are not bound to user accounts.
- **External API dependency:** Chat relies on live Google Gemini (free tier limited to 15 RPM / 500 RPD for generation and 100 embeds/min for `gemini-embedding-001`) and Pinecone availability.
- **Render free-tier spin-down:** Free Web Services sleep after inactivity, so the first request after idle may take extra time to wake up.
- **Small evaluation dataset:** 36 questions covering the 6 provided PDFs; automated answer-quality grading and re-evaluation on the hosted embedding/reranker stack are not yet completed.

---

## 24. Future Improvements

- Replace `InMemorySaver` with a persistent LangGraph checkpointer (`PostgresSaver` or Redis) for multi-worker production deployments.
- Add SSE streaming (`POST /api/chat/stream`) using LangGraph `stream_mode=["updates", "messages"]` for live node status updates and token streaming.
- Add `CORSMiddleware` with environment-configured allowed origins.
- Expand the evaluation dataset and add automated groundedness/faithfulness evaluation.
- Add hybrid search (BM25/sparse + dense vectors) to improve exact code/number lookup.
- Add user authentication and server-side conversation history storage.
- Configure production deployment on Render (backend) and Vercel/Netlify (frontend) with monitoring.
