"""Search schemas."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    mode: Literal["hybrid", "semantic", "keyword"] = "hybrid"
    top_k: int = Field(default=8, ge=1, le=50)
    document_ids: list[str] | None = None


class SearchResultItem(BaseModel):
    chunk_id: str
    document_id: str
    document_name: str
    page_number: int
    chunk_index: int
    content: str
    score: float
    semantic_score: float | None = None
    semantic_rank: int | None = None
    bm25_score: float | None = None
    bm25_rank: int | None = None
    rrf_score: float | None = None
    retrieval_method: str


class SearchResponse(BaseModel):
    query: str
    mode: str
    total_results: int
    results: list[SearchResultItem]
