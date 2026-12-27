"""FastAPI application entrypoint with shared singleton resource lifecycle."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from langgraph.checkpoint.memory import InMemorySaver

from app.config import Settings, get_settings
from app.routes.chat import router as chat_router
from app.routes.threads import router as threads_router
from app.schemas.chat_schema import HealthResponse
from app.services.embeddings import create_embedding_service
from app.services.graph import build_rag_graph
from app.services.llm_service import GeminiLLMService
from app.services.retriever import PineconeRetrieverService, RerankerService
from app.services.thread_manager import ThreadManager


def _configure_logging(level_name: str) -> None:
    level = getattr(logging, level_name.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )


def create_app(
    *,
    settings: Settings | None = None,
    llm_service: GeminiLLMService | None = None,
    retriever_service: PineconeRetrieverService | None = None,
    preload_models: bool = False,
) -> FastAPI:
    """Create and configure the FastAPI application.

    Shared resources (embedding model, CrossEncoder reranker, Pinecone client, Gemini client,
    LangGraph workflow, and InMemorySaver checkpointer) are initialized once per app lifecycle.
    Document ingestion is intentionally NOT run on startup.
    """
    cfg = settings or get_settings()
    _configure_logging(cfg.log_level)
    logger = logging.getLogger(__name__)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        emb_service = create_embedding_service(cfg)
        reranker_service = RerankerService(
            model_name=cfg.reranker_model,
            pinecone_api_key=cfg.pinecone_api_key,
        )

        if preload_models:
            logger.info("Preloading embedding and reranker models...")
            emb_service.load()
            reranker_service.load()

        shared_retriever = retriever_service or PineconeRetrieverService(
            settings=cfg,
            embedding_service=emb_service,
            reranker_service=reranker_service,
        )
        shared_llm = llm_service or GeminiLLMService(settings=cfg)
        checkpointer = InMemorySaver()
        compiled_graph, saver = build_rag_graph(
            llm_service=shared_llm,
            retriever_service=shared_retriever,
            checkpointer=checkpointer,
        )

        app.state.settings = cfg
        app.state.embedding_service = emb_service
        app.state.reranker_service = reranker_service
        app.state.retriever_service = shared_retriever
        app.state.llm_service = shared_llm
        app.state.checkpointer = saver
        app.state.rag_graph = compiled_graph
        app.state.thread_manager = ThreadManager(saver)

        missing = cfg.missing_required_credentials()
        if missing:
            logger.warning(
                "Missing environment variable(s): %s. "
                "The API will start, but chat requests will fail until configured.",
                ", ".join(missing),
            )
        else:
            logger.info(
                "FinBase RAG backend initialized (model=%s, index=%s).",
                cfg.gemini_model,
                cfg.pinecone_index_name,
            )

        yield
        logger.info("Shutting down FinBase RAG backend.")

    app = FastAPI(
        title="FinBase Customer Support RAG API",
        description="Document-grounded customer support chatbot backend powered by FastAPI, LangGraph, Gemini, Pinecone, and Pinecone Reranker.",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ],
        allow_origin_regex=r"https://.*\.onrender\.com",
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization"],
    )

    app.include_router(threads_router)
    app.include_router(chat_router)

    @app.get("/health", response_model=HealthResponse, tags=["health"])
    def health() -> HealthResponse:
        app_settings: Settings = app.state.settings
        emb_loaded = getattr(app.state.embedding_service, "is_loaded", False)
        rerank_loaded = getattr(app.state.reranker_service, "is_loaded", False)
        return HealthResponse(
            status="healthy",
            environment=app_settings.environment,
            gemini_configured=not app_settings.missing_llm_credentials(),
            pinecone_configured=not app_settings.missing_pinecone_credentials(),
            models_loaded=bool(emb_loaded and rerank_loaded),
        )

    return app


app = create_app()
