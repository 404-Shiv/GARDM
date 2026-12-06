"""BM25 keyword retrieval using rank-bm25."""

from __future__ import annotations

import re
from typing import Any

from rank_bm25 import BM25Okapi

from app.database import repositories as repo


def tokenize_for_bm25(text: str) -> list[str]:
    """Lowercase alphanumeric tokenization for BM25 indexing and querying."""
    if not text:
        return []
    return re.findall(r"[a-z0-9]+", text.lower())


class BM25Retriever:
    """Keyword retriever over stored document chunks."""

    def search(
        self,
        query: str,
        top_k: int = 8,
        document_ids: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        query_tokens = tokenize_for_bm25(query)
        if not query_tokens:
            return []

        chunks = repo.list_chunks(document_ids=document_ids)
        if not chunks:
            return []

        corpus_tokens = [tokenize_for_bm25(c["content"]) for c in chunks]
        # Guard against all-empty tokenized corpus
        if not any(corpus_tokens):
            return []

        bm25 = BM25Okapi(corpus_tokens)
        scores = bm25.get_scores(query_tokens)

        scored_indices = [
            (idx, float(score))
            for idx, score in enumerate(scores)
            if float(score) > 0.0
        ]

        # On very small corpora (e.g. 1-2 chunks), BM25Okapi IDF can be 0.0
        # when df == N/2. Fall back to query-term match ratio in that case.
        if not scored_indices and len(chunks) <= 5:
            q_set = set(query_tokens)
            for idx, doc_tokens in enumerate(corpus_tokens):
                if not doc_tokens:
                    continue
                overlap = sum(1 for tok in doc_tokens if tok in q_set)
                if overlap > 0:
                    scored_indices.append((idx, float(overlap) / len(q_set)))

        scored_indices.sort(key=lambda item: item[1], reverse=True)
        top_items = scored_indices[:top_k]

        results: list[dict[str, Any]] = []
        for rank, (idx, score) in enumerate(top_items, start=1):
            chunk = chunks[idx]
            results.append(
                {
                    "chunk_id": chunk["chunk_id"],
                    "document_id": chunk["document_id"],
                    "bm25_score": score,
                    "bm25_rank": rank,
                }
            )
        return results
