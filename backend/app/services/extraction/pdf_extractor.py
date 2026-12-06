"""Page-preserving PDF text extraction and preprocessing."""

from __future__ import annotations

import json
import re
import unicodedata
from abc import ABC, abstractmethod
from collections import Counter
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF


class PDFExtractionError(RuntimeError):
    """Raised when PDF text extraction fails."""


@dataclass
class ExtractedPage:
    document_id: str
    document_name: str
    page_number: int
    content: str
    is_empty: bool = False
    image_only: bool = False
    char_count: int = 0


@dataclass
class ExtractedDocument:
    document_id: str
    document_name: str
    title: str | None
    page_count: int
    pages: list[ExtractedPage]
    metadata: dict[str, Any]
    has_text: bool
    image_only_pages: int


def clean_extracted_text(text: str) -> str:
    """Normalize unicode, remove control chars, and preserve paragraph boundaries."""
    if not text:
        return ""
    # Unicode normalization
    text = unicodedata.normalize("NFKC", text)
    # Remove control characters except newline and tab
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", "", text)
    # Normalize line endings
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Collapse spaces/tabs within lines
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    # Rejoin while preserving paragraph breaks (blank lines)
    cleaned_lines: list[str] = []
    blank_run = 0
    for line in lines:
        if not line:
            blank_run += 1
            if blank_run == 1 and cleaned_lines:
                cleaned_lines.append("")
        else:
            blank_run = 0
            cleaned_lines.append(line)
    return "\n".join(cleaned_lines).strip()


def _strip_repeated_headers_footers(page_texts: list[str]) -> list[str]:
    """Remove identical short header/footer lines appearing on >=60% of non-empty pages."""
    non_empty = [t for t in page_texts if t.strip()]
    if len(non_empty) < 3:
        return page_texts

    first_lines: Counter[str] = Counter()
    last_lines: Counter[str] = Counter()
    for text in non_empty:
        lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
        if len(lines) >= 2:
            if len(lines[0]) <= 100:
                first_lines[lines[0]] += 1
            if len(lines[-1]) <= 100:
                last_lines[lines[-1]] += 1

    threshold = max(3, int(len(non_empty) * 0.6))
    repeated_headers = {line for line, cnt in first_lines.items() if cnt >= threshold}
    repeated_footers = {line for line, cnt in last_lines.items() if cnt >= threshold}

    if not repeated_headers and not repeated_footers:
        return page_texts

    cleaned_pages: list[str] = []
    for text in page_texts:
        if not text.strip():
            cleaned_pages.append(text)
            continue
        lines = text.split("\n")
        if lines and lines[0].strip() in repeated_headers:
            lines = lines[1:]
        if lines and lines[-1].strip() in repeated_footers:
            lines = lines[:-1]
        cleaned_pages.append("\n".join(lines).strip())
    return cleaned_pages


class BaseExtractor(ABC):
    """Modular base class so OCR or alternative extractors can be plugged in later."""

    @abstractmethod
    def extract(self, pdf_path: Path, document_id: str, document_name: str) -> ExtractedDocument:
        raise NotImplementedError


class PyMuPDFExtractor(BaseExtractor):
    """Extract per-page text and metadata using PyMuPDF while preserving page numbers."""

    def extract(self, pdf_path: Path, document_id: str, document_name: str) -> ExtractedDocument:
        try:
            doc = fitz.open(str(pdf_path))
        except Exception as exc:
            raise PDFExtractionError(
                f"Document extraction failed for '{document_name}'. The PDF may be corrupted."
            ) from exc

        try:
            raw_meta = doc.metadata or {}
            title = (raw_meta.get("title") or "").strip() or None
            page_count = doc.page_count

            raw_texts: list[str] = []
            image_flags: list[bool] = []
            for page_idx in range(page_count):
                page = doc.load_page(page_idx)
                text = page.get_text("text") or ""
                cleaned = clean_extracted_text(text)
                has_images = len(page.get_images(full=False)) > 0
                raw_texts.append(cleaned)
                image_flags.append(len(cleaned) == 0 and has_images)

            normalized_texts = _strip_repeated_headers_footers(raw_texts)

            pages: list[ExtractedPage] = []
            image_only_pages = 0
            has_text = False
            for idx, text in enumerate(normalized_texts):
                is_empty = len(text.strip()) == 0
                is_img_only = image_flags[idx] and is_empty
                if is_img_only:
                    image_only_pages += 1
                if not is_empty:
                    has_text = True
                pages.append(
                    ExtractedPage(
                        document_id=document_id,
                        document_name=document_name,
                        page_number=idx + 1,
                        content=text,
                        is_empty=is_empty,
                        image_only=is_img_only,
                        char_count=len(text),
                    )
                )

            metadata = {
                "author": (raw_meta.get("author") or "").strip() or None,
                "subject": (raw_meta.get("subject") or "").strip() or None,
                "creator": (raw_meta.get("creator") or "").strip() or None,
                "producer": (raw_meta.get("producer") or "").strip() or None,
                "image_only_pages": image_only_pages,
                "ocr_available": False,
            }

            return ExtractedDocument(
                document_id=document_id,
                document_name=document_name,
                title=title,
                page_count=page_count,
                pages=pages,
                metadata=metadata,
                has_text=has_text,
                image_only_pages=image_only_pages,
            )
        finally:
            doc.close()


def save_extracted_document(extracted: ExtractedDocument, extracted_dir: Path) -> Path:
    """Persist extracted pages to JSON."""
    extracted_dir.mkdir(parents=True, exist_ok=True)
    out_path = extracted_dir / f"{extracted.document_id}.json"
    payload = {
        "document_id": extracted.document_id,
        "document_name": extracted.document_name,
        "title": extracted.title,
        "page_count": extracted.page_count,
        "has_text": extracted.has_text,
        "image_only_pages": extracted.image_only_pages,
        "metadata": extracted.metadata,
        "pages": [asdict(p) for p in extracted.pages],
    }
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path


def load_extracted_document(document_id: str, extracted_dir: Path) -> dict[str, Any] | None:
    path = extracted_dir / f"{document_id}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))
