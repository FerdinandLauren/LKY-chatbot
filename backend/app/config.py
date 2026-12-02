"""Application configuration.

All settings come from environment variables (prefix ``LKY_``) or a local ``.env``
file so the same image runs locally and in a container. Nothing here reaches out
to the network: providers are only contacted when a chat request is served.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="LKY_",
        env_file=(BACKEND_DIR / ".env", BACKEND_DIR.parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- LLM provider -----------------------------------------------------
    # "openai"    -> any /chat/completions endpoint (OpenAI, Groq, Together,
    #                DeepSeek, OpenRouter, Ollama, LM Studio, vLLM ...)
    # "anthropic" -> Anthropic Messages API
    # "none"      -> no LLM; extractive answering over retrieved passages only
    llm_provider: str = "none"
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    # Optional comma-separated fallback chain. The primary model is tried first,
    # then these in order, but only on transport/model-availability failures.
    # Only models named here are ever tried: a paid model is never selected
    # automatically.
    llm_models: str = ""
    llm_timeout_seconds: float = 120.0
    llm_temperature: float = 0.2
    # Reasoning models spend tokens before answering; a low cap truncates them.
    llm_max_tokens: int = 4000
    # Local gateways such as 9Router can be run without authentication. When
    # true, an empty LKY_LLM_API_KEY no longer disables the provider.
    llm_api_key_optional: bool = False

    # --- Retrieval --------------------------------------------------------
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    # "auto"   -> try ChromaDB, fall back to the exact NumPy index
    # "chroma" -> require ChromaDB
    # "numpy"  -> exact cosine index, no native dependency
    vector_backend: str = "auto"
    collection_name: str = "lky_speeches"
    chroma_dir: Path = DATA_DIR / "chroma"
    corpus_dir: Path = DATA_DIR / "corpus"
    retrieval_k: int = 6
    # Cosine similarity floor. Below this the question is treated as
    # unsupported by the corpus and the pipeline refuses instead of guessing.
    min_relevance: float = 0.42
    max_context_chars: int = 9000

    # --- Chunking ---------------------------------------------------------
    chunk_size: int = 900
    chunk_overlap: int = 150

    # --- HTTP -------------------------------------------------------------
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ]
    )

    @field_validator("llm_provider")
    @classmethod
    def _known_provider(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in {"openai", "anthropic", "none"}:
            raise ValueError("llm_provider must be one of: openai, anthropic, none")
        return value

    @property
    def llm_enabled(self) -> bool:
        return self.llm_provider != "none" and (
            bool(self.llm_api_key) or self.llm_api_key_optional
        )

    @property
    def llm_model_chain(self) -> list[str]:
        """The primary model followed by the configured fallbacks, de-duplicated."""
        candidates = [self.llm_model, *self.llm_models.split(",")]
        chain: list[str] = []
        for candidate in candidates:
            model = candidate.strip()
            if model and model not in chain:
                chain.append(model)
        return chain

    @property
    def index_dir(self) -> Path:
        return self.chroma_dir


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
