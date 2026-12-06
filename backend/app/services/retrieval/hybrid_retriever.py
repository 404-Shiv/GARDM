"""Hybrid retrieval combining semantic (BGE) and keyword (BM25) via Reciprocal Rank Fusion."""

from __future__ import annotations

import re
from typing import Any, Literal

from app.core.config import get_settings
from app.database import repositories as repo
from app.services.embeddings.embedder import get_embedding_service
from app.services.embeddings.vector_store import get_vector_store
from app.services.retrieval.bm25_retriever import BM25Retriever


def clean_query(query: str) -> str:
    """Normalize user query whitespace."""
    return re.sub(r"\s+", " ", query or "").strip()


class HybridRetriever:
    """Executes semantic, keyword, or RRF hybrid retrieval with document filtering."""

    def __init__(self) -> None:
        self._bm25 = BM25Retriever()

    def retrieve(
        self,
        query: str,
        *,
        mode: Literal["hybrid", "semantic", "keyword"] = "hybrid",
        top_k: int | None = None,
        document_ids: list[str] | None = None,
        rrf_constant: int | None = None,
    ) -> list[dict[str, Any]]:
        settings = get_settings()
        cleaned = clean_query(query)
        if not cleaned:
            return []

        k = top_k or settings.retrieval_top_k
        rrf_k = rrf_constant or settings.rrf_constant
        # Fetch slightly deeper candidate pool for fusion
        candidate_k = max(k * 2, k)

        semantic_hits: list[dict[str, Any]] = []
        bm25_hits: list[dict[str, Any]] = []

        if mode in ("hybrid", "semantic"):
            embedder = get_embedding_service()
            q_vec = embedder.embed_query(cleaned)
            semantic_hits = get_vector_store().search(
                q_vec, top_k=candidate_k, document_ids=document_ids
            )

        if mode in ("hybrid", "keyword"):
            bm25_hits = self._bm25.search(
                cleaned, top_k=candidate_k, document_ids=document_ids
            )

        merged: dict[str, dict[str, Any]] = {}

        for hit in semantic_hits:
            cid = hit["chunk_id"]
            merged[cid] = {
                "chunk_id": cid,
                "document_id": hit["document_id"],
                "semantic_score": hit["semantic_score"],
                "semantic_rank": hit["semantic_rank"],
                "bm25_score": None,
                "bm25_rank": None,
            }

        for hit in bm25_hits:
            cid = hit["chunk_id"]
            if cid not in merged:
                merged[cid] = {
                    "chunk_id": cid,
                    "document_id": hit["document_id"],
                    "semantic_score": None,
                    "semantic_rank": None,
                    "bm25_score": hit["bm25_score"],
                    "bm25_rank": hit["bm25_rank"],
                }
            else:
                merged[cid]["bm25_score"] = hit["bm25_score"]
                merged[cid]["bm25_rank"] = hit["bm25_rank"]

        if not merged:
            return []

        chunk_map = repo.get_chunks_by_ids(list(merged.keys()))
        ranked_items: list[dict[str, Any]] = []

        for cid, info in merged.items():
            chunk = chunk_map.get(cid)
            if chunk is None:
                continue

            sem_rank = info["semantic_rank"]
            bm_rank = info["bm25_rank"]

            if mode == "semantic":
                score = float(info["semantic_score"] or 0.0)
                rrf_score = None
                method = "semantic"
            elif mode == "keyword":
                score = float(info["bm25_score"] or 0.0)
                rrf_score = None
                method = "keyword"
            else:
                rrf_score = 0.0
                if sem_rank is not None:
                    rrf_score += 1.0 / (rrf_k + sem_rank)
                if bm_rank is not None:
                    rrf_score += 1.0 / (rrf_k + bm_rank)
                score = rrf_score
                if sem_rank is not None and bm_rank is not None:
                    method = "hybrid (semantic + bm25)"
                elif sem_rank is not None:
                    method = "hybrid (semantic)"
                else:
                    method = "hybrid (bm25)"

            ranked_items.append(
                {
                    "chunk_id": cid,
                    "document_id": chunk["document_id"],
                    "document_name": chunk["document_name"],
                    "page_number": chunk["page_number"],
                    "chunk_index": chunk["chunk_index"],
                    "content": chunk["content"],
                    "score": round(score, 6),
                    "semantic_score": (
                        round(float(info["semantic_score"]), 6)
                        if info["semantic_score"] is not None
                        else None
                    ),
                    "semantic_rank": sem_rank,
                    "bm25_score": (
                        round(float(info["bm25_score"]), 6)
                        if info["bm25_score"] is not None
                        else None
                    ),
                    "bm25_rank": bm_rank,
                    "rrf_score": round(rrf_score, 6) if rrf_score is not None else None,
                    "retrieval_method": method,
                }
            )

        ranked_items.sort(key=lambda x: x["score"], reverse=True)
        return ranked_items[:k]


def select_context_chunks(
    results: list[dict[str, Any]],
    max_chunks: int | None = None,
    max_chars: int | None = None,
) -> list[dict[str, Any]]:
    """Apply configurable context budget before sending chunks to the LLM."""
    settings = get_settings()
    limit_chunks = max_chunks or settings.context_max_chunks
    limit_chars = max_chars or settings.context_max_chars

    selected: list[dict[str, Any]] = []
    total_chars = 0
    for item in results:
        if len(selected) >= limit_chunks:
            break
        content_len = len(item["content"])
        if selected and total_chars + content_len > limit_chars:
            break
        selected.append(item)
        total_chars += content_len
    return selected
