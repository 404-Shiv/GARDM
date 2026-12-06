"""Search routes (hybrid, semantic, keyword)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas.search import SearchRequest, SearchResponse, SearchResultItem
from app.services.embeddings.embedder import EmbeddingModelError
from app.services.retrieval.hybrid_retriever import HybridRetriever

router = APIRouter(prefix="/api/search", tags=["search"])


@router.post("", response_model=SearchResponse)
def search_documents(payload: SearchRequest) -> SearchResponse:
    retriever = HybridRetriever()
    try:
        results = retriever.retrieve(
            payload.query,
            mode=payload.mode,
            top_k=payload.top_k,
            document_ids=payload.document_ids,
        )
    except EmbeddingModelError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return SearchResponse(
        query=payload.query,
        mode=payload.mode,
        total_results=len(results),
        results=[SearchResultItem(**r) for r in results],
    )
