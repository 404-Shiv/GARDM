"""Document schemas."""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel


class DocumentResponse(BaseModel):
    document_id: str
    filename: str
    original_filename: str
    file_hash: str
    file_size: int
    upload_timestamp: str
    processing_status: str
    error_message: str | None = None
    page_count: int = 0
    chunk_count: int = 0
    indexing_timestamp: str | None = None
    title: str | None = None
    metadata: dict[str, Any] = {}


class DocumentUploadResponse(BaseModel):
    documents: list[DocumentResponse]
    skipped_duplicates: list[dict[str, str]] = []
    errors: list[dict[str, str]] = []


class DocumentPageResponse(BaseModel):
    document_id: str
    document_name: str
    page_number: int
    content: str
    is_empty: bool = False
    image_only: bool = False


class DocumentPagesResponse(BaseModel):
    document_id: str
    document_name: str
    total_pages: int
    pages: list[DocumentPageResponse]
