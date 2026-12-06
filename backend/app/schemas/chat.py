"""Chat / RAG schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=4000)
    document_ids: list[str] | None = None
    top_k: int | None = Field(default=None, ge=1, le=50)
    similarity_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)


class CitationItem(BaseModel):
    citation_id: str
    document_id: str
    document_name: str
    chunk_id: str
    page_number: int
    excerpt: str
    score: float
    verified: bool = True


class RetrievedChunkDebug(BaseModel):
    chunk_id: str
    document_id: str
    document_name: str
    page_number: int
    content: str
    score: float
    semantic_rank: int | None = None
    bm25_rank: int | None = None
    retrieval_method: str


class ChatResponse(BaseModel):
    query_id: str
    answer_id: str
    question: str
    answer: str
    model_name: str
    grounded: bool
    confidence_score: float
    citations: list[CitationItem]
    retrieved_chunks: list[RetrievedChunkDebug] = []
    timestamp: str
