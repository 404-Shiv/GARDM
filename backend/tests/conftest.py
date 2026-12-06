"""Pytest fixtures for GARDM backend tests."""

from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path
from typing import Any

import fitz
import numpy as np
import pytest
from fastapi.testclient import TestClient

# Ensure backend/ is on sys.path
BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import Settings, update_runtime_settings
from app.database.db import init_db
from app.main import app
from app.services.embeddings.embedder import EmbeddingService, set_embedding_service
from app.services.embeddings.vector_store import LocalVectorStore, set_vector_store
from app.services.generation.ollama_client import OllamaService, set_ollama_service


class DeterministicMockEmbedder(EmbeddingService):
    """Fast deterministic 384-d bag-of-words hash embedder for unit/integration tests."""

    def _encode_text(self, text: str) -> np.ndarray:
        vec = np.zeros(384, dtype=np.float32)
        words = [w.strip(".,!?;:\"'()[]{}").lower() for w in text.split()]
        for word in words:
            if not word:
                continue
            digest = hashlib.sha256(word.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "little") % 384
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vec[idx] += sign
        norm = float(np.linalg.norm(vec))
        if norm > 0:
            vec /= norm
        return vec

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, 384), dtype=np.float32)
        return np.vstack([self._encode_text(t) for t in texts])

    def embed_query(self, query: str) -> np.ndarray:
        return self._encode_text(query)

    def status(self) -> dict[str, Any]:
        return {
            "model_name": "BAAI/bge-small-en-v1.5",
            "dimension": 384,
            "loaded": True,
            "cached": True,
            "last_error": None,
        }


class MockOllamaService(OllamaService):
    """Mocked Ollama service returning grounded answers without needing a running daemon."""

    def __init__(self, available: bool = True) -> None:
        self.available = available

    def check_status(self) -> dict[str, Any]:
        return {
            "ollama_available": self.available,
            "model_available": self.available,
            "installed_models": ["qwen3:4b"] if self.available else [],
            "configured_model": "qwen3:4b",
            "message": "Mock Ollama ready." if self.available else "Ollama is not running.",
        }

    def chat(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        if not self.available:
            from app.services.generation.ollama_client import OllamaUnavailableError
            raise OllamaUnavailableError(
                "Ollama is not running. Start Ollama to enable document question answering."
            )
        return (
            "Based on the retrieved document context, GARDM uses hybrid retrieval "
            "combining BGE semantic embeddings and BM25 keyword search (research.pdf, Page 2)."
        )


def make_sample_pdf_bytes(pages: list[str], title: str = "Sample Research") -> bytes:
    """Create a valid multi-page PDF in memory using PyMuPDF."""
    doc = fitz.open()
    doc.set_metadata({"title": title, "author": "GARDM Test"})
    for text in pages:
        page = doc.new_page()
        page.insert_text((72, 72), text, fontsize=11)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


@pytest.fixture()
def isolated_env(tmp_path: Path):
    data_dir = tmp_path / "data"
    models_dir = tmp_path / "models"
    eval_dir = tmp_path / "evaluation"
    (eval_dir / "datasets").mkdir(parents=True, exist_ok=True)
    (eval_dir / "results").mkdir(parents=True, exist_ok=True)

    cfg = Settings(
        data_dir=str(data_dir),
        models_dir=str(models_dir),
        evaluation_dir=str(eval_dir),
        similarity_threshold=0.10,
    )
    update_runtime_settings(cfg)
    init_db(cfg.db_path)

    set_embedding_service(DeterministicMockEmbedder())
    set_vector_store(LocalVectorStore(cfg.indexes_dir))
    set_ollama_service(MockOllamaService(available=True))

    yield cfg

    set_embedding_service(None)
    set_vector_store(None)
    set_ollama_service(None)


@pytest.fixture()
def client(isolated_env: Settings):
    with TestClient(app) as tc:
        yield tc
