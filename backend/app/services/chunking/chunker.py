"""Page-aware intelligent chunking engine."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from app.services.extraction.pdf_extractor import ExtractedDocument


def estimate_tokens(text: str) -> int:
    """Fast deterministic token estimator (~1.3x whitespace word count)."""
    if not text or not text.strip():
        return 0
    words = len(text.split())
    return max(1, int(round(words * 1.3)))


def _split_sentences(text: str) -> list[str]:
    """Split text on sentence boundaries without dropping punctuation."""
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def _split_long_unit(unit: str, max_tokens: int) -> list[str]:
    """Fallback splitter for a single oversized paragraph/sentence."""
    if estimate_tokens(unit) <= max_tokens:
        return [unit]

    # Try newline or clause boundaries first
    sub_parts = re.split(r"\n+|(?<=[,;:])\s+", unit)
    if len(sub_parts) > 1:
        merged: list[str] = []
        buf = ""
        for part in sub_parts:
            candidate = f"{buf} {part}".strip() if buf else part
            if estimate_tokens(candidate) <= max_tokens:
                buf = candidate
            else:
                if buf:
                    merged.append(buf)
                if estimate_tokens(part) <= max_tokens:
                    buf = part
                else:
                    merged.extend(_split_by_words(part, max_tokens))
                    buf = ""
        if buf:
            merged.append(buf)
        return merged

    return _split_by_words(unit, max_tokens)


def _split_by_words(text: str, max_tokens: int) -> list[str]:
    words = text.split()
    if not words:
        return []
    max_words = max(1, int(max_tokens / 1.3))
    out: list[str] = []
    for i in range(0, len(words), max_words):
        out.append(" ".join(words[i : i + max_words]))
    return out


def split_page_into_chunks(
    text: str,
    chunk_size_tokens: int = 500,
    chunk_overlap_tokens: int = 100,
) -> list[str]:
    """Split a single page's text into coherent overlapping chunks."""
    if not text or not text.strip():
        return []

    if estimate_tokens(text) <= chunk_size_tokens:
        return [text.strip()]

    # 1. Paragraph boundaries
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    units: list[str] = []
    for para in paragraphs:
        if estimate_tokens(para) <= chunk_size_tokens:
            units.append(para)
        else:
            # 2. Sentence boundaries
            for sent in _split_sentences(para):
                if estimate_tokens(sent) <= chunk_size_tokens:
                    units.append(sent)
                else:
                    # 3 & 4. Clause / word boundaries
                    units.extend(_split_long_unit(sent, chunk_size_tokens))

    chunks: list[str] = []
    current_units: list[str] = []
    current_tokens = 0

    for unit in units:
        unit_tokens = estimate_tokens(unit)
        if current_units and current_tokens + unit_tokens > chunk_size_tokens:
            chunk_text = "\n\n".join(current_units).strip()
            if chunk_text:
                chunks.append(chunk_text)

            # Build overlap tail from the end of current_units
            overlap_units: list[str] = []
            overlap_tokens = 0
            if chunk_overlap_tokens > 0:
                for prev in reversed(current_units):
                    pt = estimate_tokens(prev)
                    if overlap_tokens + pt <= chunk_overlap_tokens:
                        overlap_units.insert(0, prev)
                        overlap_tokens += pt
                    else:
                        break
            current_units = overlap_units + [unit]
            current_tokens = sum(estimate_tokens(u) for u in current_units)
        else:
            current_units.append(unit)
            current_tokens += unit_tokens

    if current_units:
        final_text = "\n\n".join(current_units).strip()
        if final_text:
            chunks.append(final_text)

    return chunks


def chunk_extracted_document(
    extracted: ExtractedDocument,
    chunk_size_tokens: int = 500,
    chunk_overlap_tokens: int = 100,
) -> list[dict[str, Any]]:
    """Generate structured chunks preserving document_id, name, and page_number."""
    all_chunks: list[dict[str, Any]] = []
    global_index = 0

    for page in extracted.pages:
        if page.is_empty or not page.content.strip():
            continue

        page_chunks = split_page_into_chunks(
            page.content,
            chunk_size_tokens=chunk_size_tokens,
            chunk_overlap_tokens=chunk_overlap_tokens,
        )
        for local_idx, content in enumerate(page_chunks):
            chunk_id = f"{extracted.document_id}_p{page.page_number}_c{global_index}"
            all_chunks.append(
                {
                    "chunk_id": chunk_id,
                    "document_id": extracted.document_id,
                    "document_name": extracted.document_name,
                    "page_number": page.page_number,
                    "chunk_index": global_index,
                    "content": content,
                    "token_count": estimate_tokens(content),
                    "metadata": {
                        "page_chunk_index": local_idx,
                        "title": extracted.title,
                    },
                }
            )
            global_index += 1

    return all_chunks


def save_chunks(document_id: str, chunks: list[dict[str, Any]], chunks_dir: Path) -> Path:
    chunks_dir.mkdir(parents=True, exist_ok=True)
    out_path = chunks_dir / f"{document_id}.json"
    out_path.write_text(json.dumps(chunks, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path
