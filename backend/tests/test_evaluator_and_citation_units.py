"""Fast unit tests for GARDM evaluator, citations, and retrieval helpers."""

from __future__ import annotations

import pytest

from app.evaluation.evaluator import _is_chunk_relevant, compute_token_f1
from app.services.citations.citation_engine import build_excerpt, construct_citations
from app.services.retrieval.bm25_retriever import tokenize_for_bm25
from app.services.retrieval.hybrid_retriever import clean_query, select_context_chunks


def test_compute_token_f1_variants() -> None:
    assert compute_token_f1("Hybrid RAG uses BM25", "hybrid rag uses bm25!") == pytest.approx(1.0)
    assert compute_token_f1("", "reference answer") == 0.0
    assert compute_token_f1("alpha beta", "gamma delta") == 0.0
    score = compute_token_f1("alpha beta gamma", "alpha beta delta")
    assert 0.6 < score < 0.7


def test_is_chunk_relevant_by_id_and_metadata() -> None:
    chunk = {"chunk_id": "c1", "document_name": "Guide.pdf", "page_number": 4}

    assert _is_chunk_relevant(chunk, {"relevant_chunk_ids": ["c1", "c2"]}) is True
    assert _is_chunk_relevant(chunk, {"relevant_chunk_ids": ["c9"]}) is False
    assert _is_chunk_relevant(chunk, {"expected_document": "guide.pdf", "expected_pages": [4]}) is True
    assert _is_chunk_relevant(chunk, {"expected_document": "guide.pdf", "expected_pages": [5]}) is False
    assert _is_chunk_relevant(chunk, {"expected_document": "other.pdf", "expected_pages": [4]}) is False


def test_build_excerpt_collapses_whitespace_and_truncates() -> None:
    assert build_excerpt("  one   two\n\nthree  ", max_len=50) == "one two three"
    truncated = build_excerpt("word " * 80, max_len=40)
    assert len(truncated) <= 40
    assert truncated.endswith("...")


def test_construct_citations_deduplicates_chunk_keys() -> None:
    chunk = {
        "document_id": "d1",
        "document_name": "arch.pdf",
        "chunk_id": "c1",
        "page_number": 2,
        "content": "Grounded retrieval context.",
        "score": 0.75,
    }
    citations = construct_citations([chunk, dict(chunk)])
    assert len(citations) == 1
    assert citations[0]["verified"] is True
    assert citations[0]["page_number"] == 2


def test_tokenize_for_bm25_and_clean_query() -> None:
    assert tokenize_for_bm25("BAAI/bge-small-en-v1.5 + BM25!") == [
        "baai",
        "bge",
        "small",
        "en",
        "v1",
        "5",
        "bm25",
    ]
    assert tokenize_for_bm25("") == []
    assert clean_query("  hybrid   search\n\tquery ") == "hybrid search query"


def test_select_context_chunks_respects_budget() -> None:
    chunks = [
        {"chunk_id": "c1", "content": "a" * 60},
        {"chunk_id": "c2", "content": "b" * 60},
        {"chunk_id": "c3", "content": "c" * 60},
    ]
    assert [c["chunk_id"] for c in select_context_chunks(chunks, max_chunks=2, max_chars=500)] == [
        "c1",
        "c2",
    ]
    assert [c["chunk_id"] for c in select_context_chunks(chunks, max_chunks=5, max_chars=100)] == [
        "c1"
    ]
    oversized = [{"chunk_id": "big", "content": "x" * 200}]
    assert [c["chunk_id"] for c in select_context_chunks(oversized, max_chunks=3, max_chars=50)] == [
        "big"
    ]
