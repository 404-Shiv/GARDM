"""Singleton CPU-optimized BGE embedding engine."""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any

import numpy as np

from app.core.config import get_settings


class EmbeddingModelError(RuntimeError):
    """Raised when the embedding model cannot be loaded or invoked."""


class EmbeddingService:
    """Thread-safe singleton wrapper around SentenceTransformer (BAAI/bge-small-en-v1.5)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._model: Any = None
        self._loaded_model_name: str | None = None
        self._last_error: str | None = None

    def _ensure_loaded(self) -> Any:
        settings = get_settings()
        with self._lock:
            if self._model is not None and self._loaded_model_name == settings.embedding_model:
                return self._model

            os.environ["HF_HOME"] = str(Path(settings.models_dir))
            try:
                from sentence_transformers import SentenceTransformer

                self._model = SentenceTransformer(
                    settings.embedding_model,
                    device="cpu",
                    cache_folder=str(Path(settings.models_dir)),
                )
                self._loaded_model_name = settings.embedding_model
                self._last_error = None
                return self._model
            except Exception as exc:
                self._last_error = (
                    f"Embedding model '{settings.embedding_model}' is not available: {exc}"
                )
                raise EmbeddingModelError(self._last_error) from exc

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        """Generate L2-normalized float32 embeddings for document chunks."""
        settings = get_settings()
        if not texts:
            return np.zeros((0, settings.embedding_dimension), dtype=np.float32)

        model = self._ensure_loaded()
        vectors = model.encode(
            texts,
            batch_size=settings.embedding_batch_size,
            show_progress_bar=False,
            normalize_embeddings=True,
            convert_to_numpy=True,
        )
        return np.asarray(vectors, dtype=np.float32)

    def embed_query(self, query: str) -> np.ndarray:
        """Generate a normalized float32 embedding for a search query."""
        model = self._ensure_loaded()
        # BGE v1.5 retrieval instruction for queries
        instructed = f"Represent this sentence for searching relevant passages: {query.strip()}"
        vector = model.encode(
            [instructed],
            batch_size=1,
            show_progress_bar=False,
            normalize_embeddings=True,
            convert_to_numpy=True,
        )[0]
        return np.asarray(vector, dtype=np.float32)

    def is_model_cached(self) -> bool:
        """Check whether the configured embedding model is already cached locally."""
        settings = get_settings()
        models_dir = Path(settings.models_dir)
        slug = settings.embedding_model.replace("/", "--")
        if not models_dir.exists():
            return False
        for path in models_dir.rglob("*"):
            if slug in path.name:
                return True
        return False

    def status(self) -> dict[str, Any]:
        settings = get_settings()
        loaded = self._model is not None and self._loaded_model_name == settings.embedding_model
        cached = self.is_model_cached()
        return {
            "model_name": settings.embedding_model,
            "dimension": settings.embedding_dimension,
            "loaded": loaded,
            "cached": cached,
            "last_error": self._last_error,
        }


_embedding_service: EmbeddingService | None = None


def get_embedding_service() -> EmbeddingService:
    global _embedding_service
    if _embedding_service is None:
        _embedding_service = EmbeddingService()
    return _embedding_service


def set_embedding_service(service: EmbeddingService | None) -> None:
    """Allow dependency injection for testing."""
    global _embedding_service
    _embedding_service = service
