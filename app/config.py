"""Central application settings, loaded from environment variables / .env."""
from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[1]
_VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Secrets (required / optional) ---
    adops_api_key: SecretStr = SecretStr("")
    adops_admin_key: SecretStr = SecretStr("")
    hybrid: bool = False
    generate: bool = False
    groq_api_key: SecretStr = SecretStr("")
    qdrant_api_key: Optional[SecretStr] = None

    # --- LLM ---
    groq_model: str = "openai/gpt-oss-120b"
    llm_temperature: float = Field(0.0, ge=0.0, le=2.0)
    # Generous: gpt-oss is a reasoning model, reasoning tokens count toward this.
    llm_max_tokens: int = Field(2048, gt=0)

    # --- Qdrant ---
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "adops_docs"

    # --- Models ---
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_dim: int = 384
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    # --- Chunking (characters) ---
    chunk_size: int = Field(1000, gt=100)
    chunk_overlap: int = Field(150, ge=0)

    # --- Retrieval ---
    dense_top_k: int = Field(20, gt=0)
    bm25_top_k: int = Field(20, gt=0)
    rrf_k: int = Field(60, gt=0)          # standard RRF constant
    rerank_top_n: int = Field(20, gt=0)   # candidates passed to the cross-encoder
    final_top_k: int = Field(5, gt=0)     # chunks sent to the LLM

    # --- Agent ---
    max_generation_retries: int = Field(1, ge=0, le=3)

    # --- Paths ---
    raw_data_dir: Path = PROJECT_ROOT / "data" / "raw"
    index_dir: Path = PROJECT_ROOT / "data" / "indexes"

    log_level: str = "INFO"

    @field_validator("groq_api_key")
    @classmethod
    def _groq_key_must_be_real(cls, v: SecretStr) -> SecretStr:
        value = v.get_secret_value().strip()
        return SecretStr("" if value == "your_groq_api_key_here" else value)

    @field_validator("qdrant_api_key", mode="before")
    @classmethod
    def _blank_qdrant_key_is_none(cls, v):
        # `QDRANT_API_KEY=` in .env arrives as "" -> treat as "no key" (local Qdrant).
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        return v

    @field_validator("log_level")
    @classmethod
    def _valid_log_level(cls, v: str) -> str:
        v = v.upper()
        if v not in _VALID_LOG_LEVELS:
            raise ValueError(f"log_level must be one of {sorted(_VALID_LOG_LEVELS)}")
        return v

    @model_validator(mode="after")
    def _cross_field_checks(self) -> "Settings":
        if self.generate and not self.groq_api_key.get_secret_value():
            raise ValueError("Generation requires GROQ_API_KEY")
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        if self.final_top_k > self.rerank_top_n:
            raise ValueError("final_top_k cannot exceed rerank_top_n")
        return self

    def ensure_dirs(self) -> None:
        self.raw_data_dir.mkdir(parents=True, exist_ok=True)
        self.index_dir.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    return settings
