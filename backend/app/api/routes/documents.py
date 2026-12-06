"""Document upload, listing, inspection, reindexing, and deletion routes."""

from __future__ import annotations

from fastapi import APIRouter, File, HTTPException, Query, UploadFile, status

from app.core.config import get_settings
from app.database import repositories as repo
from app.schemas.documents import (
    DocumentPageResponse,
    DocumentPagesResponse,
    DocumentResponse,
    DocumentUploadResponse,
)
from app.services.extraction.pdf_extractor import load_extracted_document
from app.services.ingestion.pipeline import (
    delete_document_completely,
    ingest_pdf_bytes,
    process_document,
)
from app.services.ingestion.validator import PDFValidationError

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.post("/upload", response_model=DocumentUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_documents(files: list[UploadFile] = File(...)) -> DocumentUploadResponse:
    if not files:
        raise HTTPException(status_code=400, detail="No files provided.")

    uploaded_docs: list[DocumentResponse] = []
    skipped_duplicates: list[dict[str, str]] = []
    errors: list[dict[str, str]] = []

    for upload in files:
        filename = upload.filename or "unnamed.pdf"
        try:
            content = await upload.read()
            doc, is_duplicate = ingest_pdf_bytes(content, filename)
            if is_duplicate:
                skipped_duplicates.append(
                    {
                        "filename": filename,
                        "existing_document_id": doc["document_id"],
                        "message": f"Duplicate of already uploaded file '{doc['original_filename']}'.",
                    }
                )
            else:
                uploaded_docs.append(DocumentResponse(**doc))
        except PDFValidationError as exc:
            errors.append({"filename": filename, "error": str(exc)})
        except Exception as exc:
            errors.append({"filename": filename, "error": f"Upload failed: {exc}"})

    if not uploaded_docs and not skipped_duplicates and errors:
        raise HTTPException(status_code=400, detail=errors[0]["error"])

    return DocumentUploadResponse(
        documents=uploaded_docs,
        skipped_duplicates=skipped_duplicates,
        errors=errors,
    )


@router.get("", response_model=list[DocumentResponse])
def get_documents(
    status_filter: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None),
) -> list[DocumentResponse]:
    docs = repo.list_documents(status=status_filter, search=search)
    return [DocumentResponse(**d) for d in docs]


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document_detail(document_id: str) -> DocumentResponse:
    doc = repo.get_document(document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return DocumentResponse(**doc)


@router.delete("/{document_id}")
def delete_document(document_id: str) -> dict[str, str]:
    deleted = delete_document_completely(document_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Document not found.")
    return {"status": "deleted", "document_id": document_id}


@router.post("/{document_id}/reindex", response_model=DocumentResponse)
def reindex_document(document_id: str) -> DocumentResponse:
    doc = repo.get_document(document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    updated = process_document(document_id)
    return DocumentResponse(**updated)


@router.get("/{document_id}/pages", response_model=DocumentPagesResponse)
def get_document_pages(document_id: str) -> DocumentPagesResponse:
    doc = repo.get_document(document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")

    extracted = load_extracted_document(document_id, get_settings().extracted_dir)
    if extracted is None:
        raise HTTPException(
            status_code=404,
            detail="Extracted page data is not available for this document.",
        )

    pages = [
        DocumentPageResponse(
            document_id=p["document_id"],
            document_name=p["document_name"],
            page_number=p["page_number"],
            content=p["content"],
            is_empty=p.get("is_empty", False),
            image_only=p.get("image_only", False),
        )
        for p in extracted.get("pages", [])
    ]
    return DocumentPagesResponse(
        document_id=document_id,
        document_name=doc["original_filename"],
        total_pages=len(pages),
        pages=pages,
    )
