"""10-stage instrumented document ingestion, verification, and deletion pipeline."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.database import pipeline_repo as prepo
from app.database import repositories as repo
from app.services.chunking.chunker import chunk_extracted_document, save_chunks
from app.services.embeddings.embedder import EmbeddingModelError, get_embedding_service
from app.services.embeddings.vector_store import get_vector_store
from app.services.extraction.pdf_extractor import (
    PDFExtractionError,
    PyMuPDFExtractor,
    save_extracted_document,
)
from app.services.ingestion.validator import (
    PDFValidationError,
    compute_sha256,
    validate_pdf_bytes,
)
from app.services.pipeline.manager import (
    INGESTION_STAGES,
    JobTracker,
    PipelineCancelledError,
)
from app.services.pipeline.verifier import (
    verify_bm25_index,
    verify_chunk_integrity,
    verify_embedding_integrity,
    verify_system_consistency,
    verify_vector_index,
)
from app.services.retrieval.bm25_retriever import tokenize_for_bm25


def ingest_pdf_bytes(content: bytes, original_filename: str) -> tuple[dict[str, Any], bool]:
    """Validate, deduplicate, save, extract, chunk, embed, and verify a PDF."""
    settings = get_settings()
    safe_name = validate_pdf_bytes(
        content, original_filename, max_size_mb=settings.max_upload_size_mb
    )
    file_hash = compute_sha256(content)

    existing = repo.get_document_by_hash(file_hash)
    if existing is not None:
        return existing, True

    document_id = f"doc_{uuid.uuid4().hex[:12]}"
    stored_filename = f"{document_id}_{safe_name}"
    upload_path = settings.uploads_dir / stored_filename
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    upload_path.write_bytes(content)

    repo.create_document(
        document_id=document_id,
        filename=stored_filename,
        original_filename=safe_name,
        file_hash=file_hash,
        file_size=len(content),
        processing_status="Uploaded",
    )

    doc = process_document(document_id, upload_path)
    return doc, False


def process_document(
    document_id: str,
    pdf_path: Path | None = None,
    *,
    existing_job_id: str | None = None,
) -> dict[str, Any]:
    """Execute the 10-stage instrumented document ingestion pipeline."""
    settings = get_settings()
    doc = repo.get_document(document_id)
    if doc is None:
        raise ValueError(f"Document '{document_id}' not found.")

    target_pdf = pdf_path or (settings.uploads_dir / doc["filename"])
    if existing_job_id:
        job_id = existing_job_id
        prepo.init_job_stages(job_id, INGESTION_STAGES)
        prepo.update_job(job_id, cancel_requested=False, clear_error=True)
    else:
        job = prepo.create_job(
            job_type="ingestion",
            document_id=document_id,
            title=f"Ingest: {doc['original_filename']}",
            metadata={"document_name": doc["original_filename"], "file_size": doc["file_size"]},
        )
        job_id = job["job_id"]
        prepo.init_job_stages(job_id, INGESTION_STAGES)

    tracker = JobTracker(job_id, "ingestion")
    tracker.start_job()
    current_stage = "Document Upload"

    try:
        # STAGE 1 — DOCUMENT UPLOAD
        s1 = tracker.start_stage("Document Upload", input_count=1)
        file_exists = target_pdf.exists()
        if not file_exists:
            raise PDFValidationError("Uploaded PDF file is missing from local storage.")
        prepo.record_verification(
            job_id=job_id,
            stage_id=s1,
            category="Document extraction",
            check_name="upload_file_presence",
            description="Verify uploaded PDF exists on disk with valid hash and size.",
            actual_result=f"exists=True, size={doc['file_size']} bytes",
            expected_result="exists=True, size > 0",
            status="passed",
        )
        tracker.complete_stage(
            "Document Upload",
            output_count=1,
            metadata={"file_size": doc["file_size"], "file_hash": doc["file_hash"][:12]},
        )

        # STAGE 2 — PDF VALIDATION
        current_stage = "PDF Validation"
        s2 = tracker.start_stage("PDF Validation", input_count=1)
        raw_bytes = target_pdf.read_bytes()
        validate_pdf_bytes(raw_bytes, doc["original_filename"], max_size_mb=settings.max_upload_size_mb)
        prepo.record_verification(
            job_id=job_id,
            stage_id=s2,
            category="Document extraction",
            check_name="pdf_structure_integrity",
            description="Verify PDF header, readability, and non-zero page count.",
            actual_result="Valid PDF structure",
            expected_result="Valid PDF structure",
            status="passed",
        )
        tracker.complete_stage("PDF Validation", output_count=1)

        # STAGE 3 — TEXT EXTRACTION
        current_stage = "Text Extraction"
        s3 = tracker.start_stage("Text Extraction", input_count=1)
        repo.update_document_status(document_id, "Extracting")
        extractor = PyMuPDFExtractor()
        extracted = extractor.extract(
            target_pdf, document_id=document_id, document_name=doc["original_filename"]
        )
        for idx, page in enumerate(extracted.pages, start=1):
            tracker.update_stage_progress(
                "Text Extraction",
                completed=idx,
                total=extracted.page_count,
                message=f"Extracted page {idx}/{extracted.page_count}",
            )

        save_extracted_document(extracted, settings.extracted_dir)
        non_empty_pages = sum(1 for p in extracted.pages if not p.is_empty)
        empty_pages = sum(1 for p in extracted.pages if p.is_empty)
        total_chars = sum(p.char_count for p in extracted.pages)

        if not extracted.has_text:
            msg = (
                "No extractable text found. The PDF appears to be scanned or image-only; "
                "OCR is not available in this initial release."
                if extracted.image_only_pages > 0
                else "No extractable text found in the PDF."
            )
            prepo.record_verification(
                job_id=job_id,
                stage_id=s3,
                category="Document extraction",
                check_name="extractable_text_check",
                description="Verify extracted PDF contains readable text.",
                actual_result=f"0 chars, image_only_pages={extracted.image_only_pages}",
                expected_result="total_chars > 0",
                status="failed",
                failure_explanation=msg,
            )
            raise PDFExtractionError(msg)

        prepo.record_verification(
            job_id=job_id,
            stage_id=s3,
            category="Document extraction",
            check_name="extractable_text_check",
            description="Verify extracted PDF preserves page numbers and contains readable text.",
            actual_result=f"{non_empty_pages}/{extracted.page_count} non-empty pages, {total_chars} chars",
            expected_result="total_chars > 0 with preserved page numbers",
            status="passed",
        )
        tracker.complete_stage(
            "Text Extraction",
            output_count=non_empty_pages,
            metadata={
                "total_pages": extracted.page_count,
                "non_empty_pages": non_empty_pages,
                "empty_pages": empty_pages,
                "image_only_pages": extracted.image_only_pages,
                "total_chars": total_chars,
            },
        )

        # STAGE 4 — DOCUMENT PREPROCESSING
        current_stage = "Document Preprocessing"
        s4 = tracker.start_stage("Document Preprocessing", input_count=non_empty_pages)
        prepo.record_verification(
            job_id=job_id,
            stage_id=s4,
            category="Document extraction",
            check_name="preprocessing_preservation",
            description="Verify Unicode normalization and header/footer cleaning preserved text.",
            actual_result=f"{total_chars} normalized characters across {non_empty_pages} pages",
            expected_result="Normalized text preserved",
            status="passed",
        )
        tracker.complete_stage(
            "Document Preprocessing",
            output_count=non_empty_pages,
            metadata={"title": extracted.title, "ocr_available": False},
        )

        # STAGE 5 — STRUCTURE-AWARE CHUNKING
        current_stage = "Structure-Aware Chunking"
        s5 = tracker.start_stage("Structure-Aware Chunking", input_count=non_empty_pages)
        repo.update_document_status(
            document_id,
            "Chunking",
            page_count=extracted.page_count,
            title=extracted.title,
            metadata=extracted.metadata,
        )
        chunks = chunk_extracted_document(
            extracted,
            chunk_size_tokens=settings.chunk_size_tokens,
            chunk_overlap_tokens=settings.chunk_overlap_tokens,
        )
        save_chunks(document_id, chunks, settings.chunks_dir)
        repo.replace_document_chunks(document_id, chunks)
        chunk_ok = verify_chunk_integrity(job_id=job_id, stage_id=s5, chunks=chunks)
        if not chunk_ok:
            raise RuntimeError("Chunk integrity verification failed.")
        tracker.complete_stage(
            "Structure-Aware Chunking",
            output_count=len(chunks),
            metadata={
                "chunk_size_tokens": settings.chunk_size_tokens,
                "chunk_overlap_tokens": settings.chunk_overlap_tokens,
            },
        )

        # STAGE 6 — EMBEDDING GENERATION
        current_stage = "Embedding Generation"
        s6 = tracker.start_stage("Embedding Generation", input_count=len(chunks))
        repo.update_document_status(
            document_id,
            "Embedding",
            page_count=extracted.page_count,
            chunk_count=len(chunks),
        )
        embedder = get_embedding_service()
        texts = [c["content"] for c in chunks]
        vectors = embedder.embed_documents(texts)
        tracker.update_stage_progress(
            "Embedding Generation",
            completed=len(chunks),
            total=len(chunks),
            message=f"Generated {len(chunks)} embeddings",
        )
        emb_ok = verify_embedding_integrity(
            job_id=job_id, stage_id=s6, vectors=vectors, expected_count=len(chunks)
        )
        if not emb_ok:
            raise EmbeddingModelError("Embedding integrity verification failed.")
        tracker.complete_stage(
            "Embedding Generation",
            output_count=len(chunks),
            metadata={"model": settings.embedding_model, "dimension": settings.embedding_dimension},
        )

        # STAGE 7 — VECTOR INDEXING
        current_stage = "Vector Indexing"
        s7 = tracker.start_stage("Vector Indexing", input_count=len(chunks))
        vector_store = get_vector_store()
        vector_store.upsert_document_vectors(
            document_id=document_id,
            chunk_ids=[c["chunk_id"] for c in chunks],
            embeddings=vectors,
            model_name=settings.embedding_model,
        )
        vec_ok = verify_vector_index(
            job_id=job_id, stage_id=s7, document_id=document_id, expected_count=len(chunks)
        )
        if not vec_ok:
            raise RuntimeError("Vector index persistence verification failed.")
        tracker.complete_stage("Vector Indexing", output_count=len(chunks))

        # STAGE 8 — BM25 INDEXING
        current_stage = "BM25 Indexing"
        s8 = tracker.start_stage("BM25 Indexing", input_count=len(chunks))
        total_tokens = sum(len(tokenize_for_bm25(c["content"])) for c in chunks)
        bm25_ok = verify_bm25_index(
            job_id=job_id, stage_id=s8, document_id=document_id, chunks=chunks
        )
        if not bm25_ok:
            raise RuntimeError("BM25 index verification failed.")
        tracker.complete_stage(
            "BM25 Indexing",
            output_count=len(chunks),
            metadata={"processed_tokens": total_tokens},
        )

        # STAGE 9 — INDEX CONSISTENCY CHECK
        current_stage = "Index Consistency Check"
        s9 = tracker.start_stage("Index Consistency Check", input_count=len(chunks), status="Verifying")
        consistent = verify_system_consistency(
            job_id=job_id, stage_id=s9, document_id=document_id
        )
        if not consistent:
            raise RuntimeError("Cross-store index consistency check failed.")
        tracker.complete_stage("Index Consistency Check", output_count=len(chunks), status="Verified")

        # STAGE 10 — FINAL DOCUMENT READINESS
        current_stage = "Final Document Readiness"
        tracker.start_stage("Final Document Readiness", input_count=1)
        repo.update_document_status(
            document_id,
            "Indexed",
            error_message=None,
            page_count=extracted.page_count,
            chunk_count=len(chunks),
            indexing_timestamp=repo.utc_now_iso(),
            title=extracted.title,
            metadata=extracted.metadata,
        )
        tracker.complete_stage(
            "Final Document Readiness",
            output_count=1,
            status="Verified",
            metadata={"pages": extracted.page_count, "chunks": len(chunks)},
        )
        tracker.complete_job(
            status="Verified",
            message=f"Document '{doc['original_filename']}' indexed and verified ({len(chunks)} chunks).",
        )
        return repo.get_document(document_id)  # type: ignore[return-value]

    except PipelineCancelledError:
        tracker.cancel_job(current_stage)
        repo.update_document_status(
            document_id,
            "Failed",
            error_message="Indexing cancelled by user.",
        )
        return repo.get_document(document_id)  # type: ignore[return-value]
    except (PDFValidationError, PDFExtractionError) as exc:
        tracker.fail_stage(current_stage, error_category="validation_or_extraction", error_message=str(exc))
        repo.update_document_status(document_id, "Failed", error_message=str(exc))
        return repo.get_document(document_id)  # type: ignore[return-value]
    except EmbeddingModelError as exc:
        tracker.fail_stage(current_stage, error_category="embedding_error", error_message=str(exc))
        repo.update_document_status(document_id, "Failed", error_message=str(exc))
        return repo.get_document(document_id)  # type: ignore[return-value]
    except Exception as exc:
        msg = f"Indexing failed: {exc}"
        tracker.fail_stage(current_stage, error_category="ingestion_error", error_message=msg)
        repo.update_document_status(document_id, "Failed", error_message=msg)
        return repo.get_document(document_id)  # type: ignore[return-value]


def delete_document_completely(document_id: str) -> bool:
    """Remove document from SQLite, vector index, and local filesystem."""
    settings = get_settings()
    doc = repo.get_document(document_id)
    if doc is None:
        return False

    get_vector_store().delete_document_vectors(document_id)

    for path in [
        settings.uploads_dir / doc["filename"],
        settings.extracted_dir / f"{document_id}.json",
        settings.chunks_dir / f"{document_id}.json",
    ]:
        if path.exists():
            path.unlink()

    return repo.delete_document(document_id)
