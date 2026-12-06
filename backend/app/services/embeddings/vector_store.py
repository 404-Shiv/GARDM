"""Local persisted NumPy vector store for cosine similarity retrieval."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

import numpy as np

from app.core.config import get_settings


class LocalVectorStore:
    """Persists normalized embeddings and chunk IDs locally on disk."""

    def __init__(self, indexes_dir: Path | None = None) -> None:
        self._lock = threading.Lock()
        self._indexes_dir = indexes_dir
        self._embeddings: np.ndarray | None = None
        self._chunk_ids: list[str] = []
        self._document_ids: list[str] = []
        self._model_name: str | None = None
        self._loaded = False

    @property
    def indexes_dir(self) -> Path:
        return self._indexes_dir or get_settings().indexes_dir

    @property
    def vectors_path(self) -> Path:
        return self.indexes_dir / "vectors.npy"

    @property
    def meta_path(self) -> Path:
        return self.indexes_dir / "vector_meta.json"

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        self.load()

    def load(self) -> None:
        with self._lock:
            self.indexes_dir.mkdir(parents=True, exist_ok=True)
            if self.vectors_path.exists() and self.meta_path.exists():
                meta = json.loads(self.meta_path.read_text(encoding="utf-8"))
                self._chunk_ids = list(meta.get("chunk_ids", []))
                self._document_ids = list(meta.get("document_ids", []))
                self._model_name = meta.get("model_name")
                arr = np.load(str(self.vectors_path))
                self._embeddings = np.asarray(arr, dtype=np.float32)
            else:
                dim = get_settings().embedding_dimension
                self._embeddings = np.zeros((0, dim), dtype=np.float32)
                self._chunk_ids = []
                self._document_ids = []
                self._model_name = get_settings().embedding_model
            self._loaded = True

    def _save_locked(self) -> None:
        self.indexes_dir.mkdir(parents=True, exist_ok=True)
        if self._embeddings is None:
            dim = get_settings().embedding_dimension
            self._embeddings = np.zeros((0, dim), dtype=np.float32)
        np.save(str(self.vectors_path), self._embeddings)
        meta = {
            "model_name": self._model_name or get_settings().embedding_model,
            "dimension": int(self._embeddings.shape[1]) if self._embeddings.ndim == 2 else get_settings().embedding_dimension,
            "count": len(self._chunk_ids),
            "chunk_ids": self._chunk_ids,
            "document_ids": self._document_ids,
        }
        self.meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    def upsert_document_vectors(
        self,
        document_id: str,
        chunk_ids: list[str],
        embeddings: np.ndarray,
        model_name: str,
    ) -> None:
        self._ensure_loaded()
        with self._lock:
            # Remove existing vectors for this document
            self._remove_document_locked(document_id)
            if len(chunk_ids) > 0 and embeddings.shape[0] == len(chunk_ids):
                arr = np.asarray(embeddings, dtype=np.float32)
                if self._embeddings is None or self._embeddings.shape[0] == 0:
                    self._embeddings = arr
                else:
                    self._embeddings = np.vstack([self._embeddings, arr])
                self._chunk_ids.extend(chunk_ids)
                self._document_ids.extend([document_id] * len(chunk_ids))
            self._model_name = model_name
            self._save_locked()

    def delete_document_vectors(self, document_id: str) -> None:
        self._ensure_loaded()
        with self._lock:
            self._remove_document_locked(document_id)
            self._save_locked()

    def _remove_document_locked(self, document_id: str) -> None:
        if not self._chunk_ids or self._embeddings is None:
            return
        keep_indices = [i for i, doc_id in enumerate(self._document_ids) if doc_id != document_id]
        if len(keep_indices) == len(self._chunk_ids):
            return
        if keep_indices:
            self._embeddings = self._embeddings[keep_indices]
            self._chunk_ids = [self._chunk_ids[i] for i in keep_indices]
            self._document_ids = [self._document_ids[i] for i in keep_indices]
        else:
            dim = self._embeddings.shape[1] if self._embeddings.ndim == 2 else get_settings().embedding_dimension
            self._embeddings = np.zeros((0, dim), dtype=np.float32)
            self._chunk_ids = []
            self._document_ids = []

    def clear(self) -> None:
        with self._lock:
            dim = get_settings().embedding_dimension
            self._embeddings = np.zeros((0, dim), dtype=np.float32)
            self._chunk_ids = []
            self._document_ids = []
            self._model_name = get_settings().embedding_model
            self._loaded = True
            self._save_locked()

    def search(
        self,
        query_embedding: np.ndarray,
        top_k: int = 8,
        document_ids: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        self._ensure_loaded()
        with self._lock:
            if self._embeddings is None or len(self._chunk_ids) == 0:
                return []

            if document_ids:
                allowed = set(document_ids)
                indices = [i for i, d in enumerate(self._document_ids) if d in allowed]
                if not indices:
                    return []
                sub_emb = self._embeddings[indices]
                sub_chunk_ids = [self._chunk_ids[i] for i in indices]
                sub_doc_ids = [self._document_ids[i] for i in indices]
            else:
                sub_emb = self._embeddings
                sub_chunk_ids = self._chunk_ids
                sub_doc_ids = self._document_ids

            q = np.asarray(query_embedding, dtype=np.float32).reshape(-1)
            scores = sub_emb @ q
            k = min(top_k, len(scores))
            if k <= 0:
                return []

            top_idx = np.argsort(-scores)[:k]
            results: list[dict[str, Any]] = []
            for rank, idx in enumerate(top_idx, start=1):
                results.append(
                    {
                        "chunk_id": sub_chunk_ids[int(idx)],
                        "document_id": sub_doc_ids[int(idx)],
                        "semantic_score": float(scores[int(idx)]),
                        "semantic_rank": rank,
                    }
                )
            return results

    def stats(self) -> dict[str, Any]:
        self._ensure_loaded()
        with self._lock:
            return {
                "vector_count": len(self._chunk_ids),
                "model_name": self._model_name,
                "dimension": int(self._embeddings.shape[1]) if self._embeddings is not None and self._embeddings.ndim == 2 else 0,
            }


_vector_store: LocalVectorStore | None = None


def get_vector_store() -> LocalVectorStore:
    global _vector_store
    if _vector_store is None:
        _vector_store = LocalVectorStore()
    return _vector_store


def set_vector_store(store: LocalVectorStore | None) -> None:
    global _vector_store
    _vector_store = store
