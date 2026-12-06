"""Measurable verification checks for Document Ingestion and Question Answering."""

from __future__ import annotations

from typing import Any

import numpy as np

from app.core.config import get_settings
from app.database import pipeline_repo as prepo
from app.database import repositories as repo
from app.services.embeddings.vector_store import get_vector_store
from app.services.retrieval.bm25_retriever import BM25Retriever, tokenize_for_bm25


def verify_chunk_integrity(
    *,
    job_id: str,
    stage_id: str,
    chunks: list[dict[str, Any]],
) -> bool:
    if not chunks:
        prepo.record_verification(
            job_id=job_id,
            stage_id=stage_id,
            category="Chunk integrity",
            check_name="non_empty_chunks",
            description="Verify at least one non-empty chunk is generated with unique IDs and page numbers.",
            actual_result="0 chunks",
            expected_result=">= 1 valid chunk",
            status="failed",
            failure_explanation="Chunking produced zero chunks.",
        )
        return False

    ids = [c["chunk_id"] for c in chunks]
    unique_ok = len(ids) == len(set(ids))
    non_empty_ok = all(bool(c.get("content", "").strip()) for c in chunks)
    pages_ok = all(int(c.get("page_number", 0)) >= 1 for c in chunks)
    passed = unique_ok and non_empty_ok and pages_ok

    prepo.record_verification(
        job_id=job_id,
        stage_id=stage_id,
        category="Chunk integrity",
        check_name="chunk_structure_and_ids",
        description="Verify chunk IDs are unique, content is non-empty, and page numbers are >= 1.",
        actual_result=f"{len(chunks)} chunks, unique_ids={unique_ok}, non_empty={non_empty_ok}, pages_ok={pages_ok}",
        expected_result="All chunks non-empty with unique IDs and valid page numbers",
        status="passed" if passed else "failed",
        failure_explanation=None if passed else "One or more chunks failed uniqueness, content, or page validation.",
    )
    return passed


def verify_embedding_integrity(
    *,
    job_id: str,
    stage_id: str,
    vectors: np.ndarray,
    expected_count: int,
) -> bool:
    settings = get_settings()
    expected_dim = settings.embedding_dimension
    count_ok = vectors.ndim == 2 and vectors.shape[0] == expected_count
    dim_ok = vectors.ndim == 2 and vectors.shape[1] == expected_dim
    finite_ok = bool(np.isfinite(vectors).all()) if vectors.size > 0 else False
    passed = count_ok and dim_ok and finite_ok

    prepo.record_verification(
        job_id=job_id,
        stage_id=stage_id,
        category="Embedding integrity",
        check_name="embedding_shape_and_finiteness",
        description="Verify embedding dimension, count match, and absence of NaN/Inf values.",
        actual_result=f"shape={tuple(vectors.shape)}, finite={finite_ok}",
        expected_result=f"shape=({expected_count}, {expected_dim}), finite=True",
        status="passed" if passed else "failed",
        failure_explanation=None if passed else "Embedding dimensions, count, or finiteness check failed.",
    )
    return passed


def verify_vector_index(
    *,
    job_id: str,
    stage_id: str,
    document_id: str,
    expected_count: int,
) -> bool:
    store = get_vector_store()
    stats = store.stats()
    doc_vec_count = sum(1 for d in store._document_ids if d == document_id)
    passed = doc_vec_count == expected_count and expected_count > 0

    prepo.record_verification(
        job_id=job_id,
        stage_id=stage_id,
        category="Vector index integrity",
        check_name="vector_persistence_check",
        description="Verify all document vectors are persisted in the local vector index.",
        actual_result=f"doc_vectors={doc_vec_count}, total_index_vectors={stats['vector_count']}",
        expected_result=f"doc_vectors={expected_count}",
        status="passed" if passed else "failed",
        failure_explanation=None if passed else "Persisted vector count does not match document chunk count.",
    )
    return passed


def verify_bm25_index(
    *,
    job_id: str,
    stage_id: str,
    document_id: str,
    chunks: list[dict[str, Any]],
) -> bool:
    sample_tokens = tokenize_for_bm25(chunks[0]["content"]) if chunks else []
    if not sample_tokens:
        prepo.record_verification(
            job_id=job_id,
            stage_id=stage_id,
            category="BM25 integrity",
            check_name="bm25_term_lookup",
            description="Verify BM25 index can retrieve a known term from indexed chunks.",
            actual_result="0 tokens available",
            expected_result=">= 1 token retrievable",
            status="failed",
            failure_explanation="No searchable tokens found in chunks.",
        )
        return False

    probe_term = sample_tokens[0]
    hits = BM25Retriever().search(probe_term, top_k=3, document_ids=[document_id])
    passed = len(hits) > 0

    prepo.record_verification(
        job_id=job_id,
        stage_id=stage_id,
        category="BM25 integrity",
        check_name="bm25_term_lookup",
        description="Verify BM25 index retrieves known document terms.",
        actual_result=f"term='{probe_term}', hits={len(hits)}",
        expected_result="hits >= 1",
        status="passed" if passed else "failed",
        failure_explanation=None if passed else f"BM25 returned no hits for probe term '{probe_term}'.",
    )
    return passed


def verify_system_consistency(
    *,
    job_id: str,
    stage_id: str,
    document_id: str,
) -> bool:
    doc = repo.get_document(document_id)
    sqlite_chunks = repo.list_chunks(document_ids=[document_id])
    store = get_vector_store()
    doc_vec_count = sum(1 for d in store._document_ids if d == document_id)

    doc_exists = doc is not None
    chunk_count = len(sqlite_chunks)
    passed = doc_exists and chunk_count > 0 and doc_vec_count == chunk_count

    prepo.record_verification(
        job_id=job_id,
        stage_id=stage_id,
        category="System consistency",
        check_name="cross_store_consistency",
        description="Verify SQLite document, SQLite chunks, and vector index counts match.",
        actual_result=f"doc_exists={doc_exists}, sqlite_chunks={chunk_count}, vectors={doc_vec_count}",
        expected_result="doc_exists=True, sqlite_chunks == vectors > 0",
        status="passed" if passed else "failed",
        failure_explanation=None if passed else "Mismatch between SQLite chunks and persisted vector index.",
    )
    return passed
