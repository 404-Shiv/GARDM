"""Evaluation and Settings schemas."""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class EvaluationCase(BaseModel):
    question: str
    expected_answer: str
    expected_document: str
    expected_pages: list[int] = []
    relevant_chunk_ids: list[str] = []


class EvaluationRunRequest(BaseModel):
    dataset_name: str = Field(default="default_dataset.json")
    top_k: int = Field(default=5, ge=1, le=20)
    use_llm: bool = True


class EvaluationRunResponse(BaseModel):
    run_id: str
    test_dataset: str
    total_questions: int
    correct_answers: int
    incorrect_answers: int
    retrieval_failures: int
    citation_failures: int
    overall_score: float
    metrics: dict[str, float]
    details: list[dict[str, Any]]
    config: dict[str, Any]
    timestamp: str


class SettingsUpdateRequest(BaseModel):
    ollama_base_url: str | None = None
    llm_model: str | None = None
    llm_timeout_seconds: int | None = Field(default=None, ge=10, le=600)
    llm_temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    llm_max_tokens: int | None = Field(default=None, ge=64, le=8192)
    embedding_model: str | None = None
    confirm_embedding_model_change: bool = False
    chunk_size_tokens: int | None = Field(default=None, ge=100, le=2000)
    chunk_overlap_tokens: int | None = Field(default=None, ge=0, le=500)
    retrieval_top_k: int | None = Field(default=None, ge=1, le=50)
    rrf_constant: int | None = Field(default=None, ge=1, le=200)
    context_max_chunks: int | None = Field(default=None, ge=1, le=20)
    context_max_chars: int | None = Field(default=None, ge=500, le=32000)
    similarity_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    max_upload_size_mb: int | None = Field(default=None, ge=1, le=500)
