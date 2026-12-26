"""Application configuration managed via environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent.parent

# Export variables from backend/.env into os.environ (without overriding shell/platform env vars)
# so external SDKs like LangSmith (LANGCHAIN_TRACING_V2 / LANGSMITH_TRACING, etc.) pick them up.
load_dotenv(BACKEND_ROOT / ".env", override=False)

# Canonical document categories derived directly from the 6 inspected FinBase PDFs.
ALLOWED_CATEGORIES: tuple[str, ...] = (
    "fixed_deposits_wealth",
    "payments_upi",
    "credit_cards",
    "savings_accounts",
    "personal_loans",
    "kyc_security",
)

ALLOWED_CONTENT_TYPES: tuple[str, ...] = (
    "paragraph",
    "list",
    "table",
    "faq",
)

ALLOWED_SOURCE_FILES: tuple[str, ...] = (
    "sample_1.pdf",
    "sample_2.pdf",
    "sample_3.pdf",
    "sample_4.pdf",
    "sample_5.pdf",
    "sample_6.pdf",
)

# Explicit allowlist for LLM-suggested Pinecone metadata filters.
# Only `category` and `content_type` may be used for metadata-filtered retrieval.
# `source_file` and `document_code` remain stored in chunk metadata for citations,
# but are intentionally excluded from filtering.
ALLOWED_METADATA_FILTER_VALUES: dict[str, set[str]] = {
    "category": set(ALLOWED_CATEGORIES),
    "content_type": set(ALLOWED_CONTENT_TYPES),
}

EXPECTED_EMBEDDING_DIMENSION = 384


class Settings(BaseSettings):
    """Typed application settings loaded from environment / `.env`."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    google_api_key: str = Field(default="", description="Google GenAI API key")
    gemini_model: str = Field(
        default="gemini-3.5-flash-lite",
        description="Gemini model identifier",
    )

    pinecone_api_key: str = Field(default="", description="Pinecone API key")
    pinecone_index_name: str = Field(
        default="finbase-knowledge-base",
        description="Pinecone index name",
    )
    pinecone_cloud: str = Field(default="aws", description="Pinecone serverless cloud")
    pinecone_region: str = Field(default="us-east-1", description="Pinecone serverless region")
    pinecone_namespace: str = Field(default="", description="Optional Pinecone namespace")

    embedding_model: str = Field(
        default="models/gemini-embedding-001",
        description="Google Gemini embedding model name (output_dimensionality=384)",
    )
    reranker_model: str = Field(
        default="cross-encoder/ms-marco-MiniLM-L-6-v2",
        description="CrossEncoder reranker model name",
    )

    semantic_top_k: int = Field(default=10, ge=1, le=50)
    metadata_top_k: int = Field(default=10, ge=1, le=50)
    final_top_k: int = Field(default=8, ge=1, le=20)

    chunk_size: int = Field(default=1000, ge=200, le=4000)
    chunk_overlap: int = Field(default=150, ge=0, le=1000)

    data_dir: str = Field(default="data")
    vector_store_dir: str = Field(default="vector_store")
    environment: Literal["development", "staging", "production", "test"] = "development"
    log_level: str = Field(default="INFO")

    @field_validator("chunk_overlap")
    @classmethod
    def _validate_overlap(cls, v: int, info) -> int:
        chunk_size = info.data.get("chunk_size", 1000)
        if v >= chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        return v

    @property
    def data_path(self) -> Path:
        p = Path(self.data_dir)
        return p if p.is_absolute() else BACKEND_ROOT / p

    @property
    def vector_store_path(self) -> Path:
        p = Path(self.vector_store_dir)
        return p if p.is_absolute() else BACKEND_ROOT / p

    @property
    def manifest_path(self) -> Path:
        return self.vector_store_path / "ingestion_manifest.json"

    def missing_llm_credentials(self) -> list[str]:
        return [] if self.google_api_key.strip() else ["GOOGLE_API_KEY"]

    def missing_pinecone_credentials(self) -> list[str]:
        missing: list[str] = []
        if not self.pinecone_api_key.strip():
            missing.append("PINECONE_API_KEY")
        if not self.pinecone_index_name.strip():
            missing.append("PINECONE_INDEX_NAME")
        return missing

    def missing_required_credentials(self) -> list[str]:
        return self.missing_llm_credentials() + self.missing_pinecone_credentials()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached singleton Settings instance."""
    return Settings()
