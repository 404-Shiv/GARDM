"""PDF file validation, sanitization, and hashing."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import fitz  # PyMuPDF


class PDFValidationError(ValueError):
    """Raised when an uploaded file fails PDF validation."""


def sanitize_filename(filename: str) -> str:
    """Return a safe basename without path traversal or unsafe characters."""
    if not filename:
        raise PDFValidationError("Filename cannot be empty.")
    # Strip any directory components (both / and \)
    base = Path(filename.replace("\\", "/")).name
    # Remove null bytes and control chars
    base = re.sub(r"[\x00-\x1f\x7f]", "", base).strip()
    # Replace unsafe characters with underscore
    base = re.sub(r"[^A-Za-z0-9._\- ]+", "_", base)
    base = re.sub(r"\s+", "_", base)
    if not base or base in {".", ".."}:
        raise PDFValidationError("Invalid filename.")
    if not base.lower().endswith(".pdf"):
        raise PDFValidationError("Only PDF files (.pdf) are supported.")
    return base


def compute_sha256(content: bytes) -> str:
    """Compute SHA-256 hex digest of file bytes."""
    return hashlib.sha256(content).hexdigest()


def validate_pdf_bytes(content: bytes, filename: str, max_size_mb: int = 50) -> str:
    """Validate filename, size, magic header, and PyMuPDF readability."""
    safe_name = sanitize_filename(filename)

    if not content:
        raise PDFValidationError(f"Uploaded file '{safe_name}' is empty.")

    max_bytes = max_size_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise PDFValidationError(
            f"File '{safe_name}' exceeds the maximum allowed size of {max_size_mb} MB."
        )

    if not content.lstrip().startswith(b"%PDF-"):
        raise PDFValidationError(
            f"File '{safe_name}' does not have a valid PDF header."
        )

    try:
        doc = fitz.open(stream=content, filetype="pdf")
        page_count = doc.page_count
        doc.close()
    except Exception as exc:
        raise PDFValidationError(
            f"Document extraction failed. '{safe_name}' may be corrupted or unsupported."
        ) from exc

    if page_count <= 0:
        raise PDFValidationError(f"PDF '{safe_name}' contains zero pages.")

    return safe_name
