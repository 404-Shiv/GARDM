"""Application configuration and runtime settings management."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from dotenv import load_dotenv
from pydantic import BaseModel, Field, field_validator

# Resolve project root: D:\GAR\GARDM
BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent

load_dotenv(BACKEND_DIR / ".env", override=False)


class Settings(BaseModel):
    """Runtime settings for GARDM."""

    app_name: str = "GARDM"
    app_env: str = Field(default_factory=lambda: os.getenv("APP_ENV", "development"))
    host: str = Field(default_factory=lambda: os.getenv("HOST", "127.0.0.1"))
    port: int = Field(default_factory=lambda: int(os.getenv("PORT", "8000")))

    # Storage paths
    data_dir: str = Field(default_factory=lambda: os.getenv("DATA_DIR", str(PROJECT_ROOT / "data")))
    models_dir: str = Field(default_factory=lambda: os.getenv("MODELS_DIR", str(PROJECT_ROOT / "models")))
    evaluation_dir: str = Field(
        default_factory=lambda: os.getenv("EVALUATION_DIR", str(PROJECT_ROOT / "evaluation"))
    )

    # Ollama / LLM
    ollama_base_url: str = Field(
        default_factory=lambda: os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    )
    llm_model: str = Field(default_factory=lambda: os.getenv("LLM_MODEL", "qwen3:4b"))
    llm_timeout_seconds: int = Field(
        default_factory=lambda: int(os.getenv("LLM_TIMEOUT_SECONDS", "120")), ge=10, le=600
    )
    llm_temperature: float = Field(
        default_factory=lambda: float(os.getenv("LLM_TEMPERATURE", "0.2")), ge=0.0, le=2.0
    )
    llm_max_tokens: int = Field(
        default_factory=lambda: int(os.getenv("LLM_MAX_TOKENS", "512")), ge=64, le=8192
    )

    # Embeddings
    embedding_model: str = Field(
        default_factory=lambda: os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
    )
    embedding_dimension: int = Field(
        default_factory=lambda: int(os.getenv("EMBEDDING_DIMENSION", "384")), ge=64, le=4096
    )
    embedding_batch_size: int = Field(
        default_factory=lambda: int(os.getenv("EMBEDDING_BATCH_SIZE", "32")), ge=1, le=256
    )

    # Chunking
    chunk_size_tokens: int = Field(
        default_factory=lambda: int(os.getenv("CHUNK_SIZE_TOKENS", "500")), ge=100, le=2000
    )
    chunk_overlap_tokens: int = Field(
        default_factory=lambda: int(os.getenv("CHUNK_OVERLAP_TOKENS", "100")), ge=0, le=500
    )

    # Retrieval
    retrieval_top_k: int = Field(
        default_factory=lambda: int(os.getenv("RETRIEVAL_TOP_K", "6")), ge=1, le=50
    )
    rrf_constant: int = Field(
        default_factory=lambda: int(os.getenv("RRF_CONSTANT", "60")), ge=1, le=200
    )
    context_max_chunks: int = Field(
        default_factory=lambda: int(os.getenv("CONTEXT_MAX_CHUNKS", "4")), ge=1, le=20
    )
    context_max_chars: int = Field(
        default_factory=lambda: int(os.getenv("CONTEXT_MAX_CHARS", "4500")), ge=500, le=32000
    )
    similarity_threshold: float = Field(
        default_factory=lambda: float(os.getenv("SIMILARITY_THRESHOLD", "0.30")), ge=0.0, le=1.0
    )

    # Upload
    max_upload_size_mb: int = Field(
        default_factory=lambda: int(os.getenv("MAX_UPLOAD_SIZE_MB", "50")), ge=1, le=500
    )

    @field_validator("chunk_overlap_tokens")
    @classmethod
    def validate_overlap(cls, v: int, info: Any) -> int:
        chunk_size = info.data.get("chunk_size_tokens", 500)
        if v >= chunk_size:
            raise ValueError("chunk_overlap_tokens must be smaller than chunk_size_tokens")
        return v

    @field_validator("ollama_base_url")
    @classmethod
    def normalize_ollama_url(cls, v: str) -> str:
        return v.strip().rstrip("/")

    @property
    def uploads_dir(self) -> Path:
        return Path(self.data_dir) / "uploads"

    @property
    def extracted_dir(self) -> Path:
        return Path(self.data_dir) / "extracted"

    @property
    def chunks_dir(self) -> Path:
        return Path(self.data_dir) / "chunks"

    @property
    def indexes_dir(self) -> Path:
        return Path(self.data_dir) / "indexes"

    @property
    def database_dir(self) -> Path:
        return Path(self.data_dir) / "database"

    @property
    def db_path(self) -> Path:
        return self.database_dir / "gardm.db"

    @property
    def eval_data_dir(self) -> Path:
        return Path(self.data_dir) / "evaluation"

    @property
    def datasets_dir(self) -> Path:
        return Path(self.evaluation_dir) / "datasets"

    @property
    def results_dir(self) -> Path:
        return Path(self.evaluation_dir) / "results"

    def ensure_directories(self) -> None:
        for d in [
            self.uploads_dir,
            self.extracted_dir,
            self.chunks_dir,
            self.indexes_dir,
            self.database_dir,
            self.eval_data_dir,
            Path(self.models_dir),
            self.datasets_dir,
            self.results_dir,
        ]:
            d.mkdir(parents=True, exist_ok=True)


_settings: Settings | None = None


def get_settings() -> Settings:
    """Return the singleton Settings instance and ensure HF_HOME & directories."""
    global _settings
    if _settings is None:
        _settings = Settings()
        os.environ.setdefault("HF_HOME", str(Path(_settings.models_dir)))
        _settings.ensure_directories()
    return _settings


def update_runtime_settings(new_settings: Settings) -> Settings:
    """Replace the active runtime settings."""
    global _settings
    new_settings.ensure_directories()
    os.environ["HF_HOME"] = str(Path(new_settings.models_dir))
    _settings = new_settings
    return _settings
