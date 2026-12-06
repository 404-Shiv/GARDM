"""Comprehensive backend tests for GARDM."""

from __future__ import annotations

import json
from pathlib import Path

import fitz
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.database import repositories as repo
from app.services.chunking.chunker import chunk_extracted_document, split_page_into_chunks
from app.services.citations.citation_engine import construct_citations, validate_citations
from app.services.embeddings.vector_store import LocalVectorStore, set_vector_store
from app.services.extraction.pdf_extractor import PyMuPDFExtractor, clean_extracted_text
from app.services.generation.ollama_client import set_ollama_service
from app.services.ingestion.validator import (
    PDFValidationError,
    sanitize_filename,
    validate_pdf_bytes,
)
from tests.conftest import MockOllamaService, make_sample_pdf_bytes


def test_filename_sanitization_blocks_traversal() -> None:
    assert sanitize_filename("../../etc/passwd.pdf") == "passwd.pdf"
    assert sanitize_filename("C:\\secret\\report final.pdf") == "report_final.pdf"
    with pytest.raises(PDFValidationError):
        sanitize_filename("script.exe")


def test_invalid_and_corrupted_pdf_rejected() -> None:
    with pytest.raises(PDFValidationError):
        validate_pdf_bytes(b"not a pdf", "bad.pdf")
    with pytest.raises(PDFValidationError):
        validate_pdf_bytes(b"%PDF-1.4\ncorrupted-bytes", "corrupt.pdf")


def test_pdf_extraction_preserves_pages_and_cleans_text(tmp_path: Path) -> None:
    pdf_bytes = make_sample_pdf_bytes(
        [
            "GARDM Header\nPage one introduces local document intelligence.\nFooter 2026",
            "GARDM Header\nPage two explains hybrid retrieval with BM25 and BGE.\nFooter 2026",
            "GARDM Header\nPage three covers citation verification.\nFooter 2026",
        ],
        title="Architecture Guide",
    )
    pdf_path = tmp_path / "arch.pdf"
    pdf_path.write_bytes(pdf_bytes)

    extractor = PyMuPDFExtractor()
    extracted = extractor.extract(pdf_path, "doc_test", "arch.pdf")

    assert extracted.title == "Architecture Guide"
    assert extracted.page_count == 3
    assert extracted.pages[0].page_number == 1
    assert extracted.pages[1].page_number == 2
    assert extracted.pages[2].page_number == 3
    # Repeated headers/footers stripped
    assert "GARDM Header" not in extracted.pages[0].content
    assert "Footer 2026" not in extracted.pages[1].content
    assert "hybrid retrieval" in extracted.pages[1].content


def test_text_cleaning_preserves_paragraphs() -> None:
    raw = "Line   one\x00.\r\n\r\nLine\t\ttwo."
    cleaned = clean_extracted_text(raw)
    assert cleaned == "Line one.\n\nLine two."


def test_chunking_preserves_metadata_and_overlap() -> None:
    long_text = "\n\n".join(
        [f"Paragraph {i}. " + ("word " * 80) for i in range(6)]
    )
    chunks = split_page_into_chunks(long_text, chunk_size_tokens=200, chunk_overlap_tokens=50)
    assert len(chunks) >= 3

    pdf_doc = fitz.open()
    page = pdf_doc.new_page()
    page.insert_text((72, 72), "Short page content for chunk metadata test.")
    pdf_bytes = pdf_doc.tobytes()
    pdf_doc.close()

    from pathlib import Path
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "meta.pdf"
        p.write_bytes(pdf_bytes)
        extracted = PyMuPDFExtractor().extract(p, "doc_meta", "meta.pdf")
        doc_chunks = chunk_extracted_document(extracted, chunk_size_tokens=500, chunk_overlap_tokens=100)
        assert len(doc_chunks) == 1
        assert doc_chunks[0]["document_id"] == "doc_meta"
        assert doc_chunks[0]["document_name"] == "meta.pdf"
        assert doc_chunks[0]["page_number"] == 1


def test_upload_search_chat_persistence_and_deletion(
    client: TestClient, isolated_env: Settings
) -> None:
    pdf_bytes = make_sample_pdf_bytes(
        [
            "GARDM is a local AI document intelligence system built with FastAPI and React.",
            "Hybrid retrieval combines BAAI/bge-small-en-v1.5 semantic embeddings with BM25 keyword search.",
        ],
        title="GARDM Overview",
    )

    # 1. Upload
    resp = client.post(
        "/api/documents/upload",
        files=[("files", ("research.pdf", pdf_bytes, "application/pdf"))],
    )
    assert resp.status_code == 201
    data = resp.json()
    assert len(data["documents"]) == 1
    doc = data["documents"][0]
    doc_id = doc["document_id"]
    assert doc["processing_status"] == "Indexed"
    assert doc["page_count"] == 2
    assert doc["chunk_count"] >= 2

    # 2. Duplicate upload skipped
    dup_resp = client.post(
        "/api/documents/upload",
        files=[("files", ("research_copy.pdf", pdf_bytes, "application/pdf"))],
    )
    assert dup_resp.status_code == 201
    assert len(dup_resp.json()["skipped_duplicates"]) == 1

    # 3. Pages endpoint
    pages_resp = client.get(f"/api/documents/{doc_id}/pages")
    assert pages_resp.status_code == 200
    assert pages_resp.json()["total_pages"] == 2

    # 4. Search: semantic, keyword, hybrid + document filter
    for mode in ("semantic", "keyword", "hybrid"):
        s_resp = client.post(
            "/api/search",
            json={"query": "BM25 keyword search", "mode": mode, "top_k": 5, "document_ids": [doc_id]},
        )
        assert s_resp.status_code == 200
        s_data = s_resp.json()
        assert s_data["total_results"] >= 1
        assert s_data["results"][0]["document_id"] == doc_id

    # Filter with non-existent document returns 0 results
    empty_filter = client.post(
        "/api/search",
        json={"query": "BM25", "mode": "hybrid", "document_ids": ["doc_nonexistent"]},
    )
    assert empty_filter.status_code == 200
    assert empty_filter.json()["total_results"] == 0

    # 5. Chat with grounded answer & validated citations
    c_resp = client.post(
        "/api/chat",
        json={"question": "How does hybrid retrieval work in GARDM?", "document_ids": [doc_id]},
    )
    assert c_resp.status_code == 200
    c_data = c_resp.json()
    assert c_data["grounded"] is True
    assert len(c_data["citations"]) >= 1
    assert c_data["citations"][0]["document_name"] == "research.pdf"
    assert c_data["citations"][0]["verified"] is True

    # 6. Simulate restart: reload vector store from disk
    reloaded_store = LocalVectorStore(isolated_env.indexes_dir)
    reloaded_store.load()
    set_vector_store(reloaded_store)
    assert reloaded_store.stats()["vector_count"] >= 2

    # 7. Dashboard & History
    dash = client.get("/api/dashboard").json()
    assert dash["total_documents"] == 1
    assert dash["indexed_documents"] == 1
    assert dash["total_queries"] >= 1

    # 8. Delete document & verify cleanup
    del_resp = client.delete(f"/api/documents/{doc_id}")
    assert del_resp.status_code == 200
    assert repo.get_document(doc_id) is None
    assert reloaded_store.stats()["vector_count"] == 0


def test_empty_context_returns_insufficient_evidence(client: TestClient) -> None:
    resp = client.post(
        "/api/chat",
        json={"question": "What is the capital of Mars?"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["grounded"] is False
    assert "could not find sufficient supporting information" in data["answer"].lower()
    assert data["citations"] == []


def test_ollama_unavailable_returns_503(client: TestClient) -> None:
    pdf_bytes = make_sample_pdf_bytes(["Quantum computing uses qubits for computation."])
    up = client.post(
        "/api/documents/upload",
        files=[("files", ("quantum.pdf", pdf_bytes, "application/pdf"))],
    )
    doc_id = up.json()["documents"][0]["document_id"]

    set_ollama_service(MockOllamaService(available=False))
    resp = client.post(
        "/api/chat",
        json={"question": "What does quantum computing use?", "document_ids": [doc_id]},
    )
    assert resp.status_code == 503
    assert "Ollama is not running" in resp.json()["detail"]


def test_citation_validation_flags_unretrieved_page() -> None:
    retrieved = [
        {
            "chunk_id": "c1",
            "document_id": "d1",
            "document_name": "report.pdf",
            "page_number": 3,
            "content": "Revenue grew 15 percent.",
            "score": 0.9,
        }
    ]
    cits = construct_citations(retrieved)
    verified, warnings = validate_citations(
        "Revenue grew 15 percent (report.pdf, Page 3 and Page 99).", cits, retrieved
    )
    assert len(verified) == 1
    assert verified[0]["verified"] is True
    assert len(warnings) == 1
    assert "Page 99" in warnings[0]


def test_evaluation_pipeline_and_settings_protection(
    client: TestClient, isolated_env: Settings
) -> None:
    pdf_bytes = make_sample_pdf_bytes(
        ["GARDM is a local RAG platform using Qwen3 4B and BGE embeddings."]
    )
    client.post(
        "/api/documents/upload",
        files=[("files", ("gardm_overview.pdf", pdf_bytes, "application/pdf"))],
    )

    dataset = [
        {
            "question": "What is GARDM?",
            "expected_answer": "GARDM is a local RAG platform using Qwen3 4B and BGE embeddings.",
            "expected_document": "gardm_overview.pdf",
            "expected_pages": [1],
            "relevant_chunk_ids": [],
        }
    ]
    (isolated_env.datasets_dir / "test_ds.json").write_text(
        json.dumps(dataset), encoding="utf-8"
    )

    eval_resp = client.post(
        "/api/evaluation/run",
        json={"dataset_name": "test_ds.json", "top_k": 5, "use_llm": True},
    )
    assert eval_resp.status_code == 200
    ev = eval_resp.json()
    assert ev["total_questions"] == 1
    assert ev["metrics"]["hit_rate_at_k"] == 1.0

    # Settings protection when changing embedding model with existing vectors
    put_resp = client.put(
        "/api/settings",
        json={"embedding_model": "BAAI/bge-base-en-v1.5"},
    )
    assert put_resp.status_code == 409
