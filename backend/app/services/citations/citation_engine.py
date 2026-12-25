"""Citation construction and validation backed strictly by retrieval metadata."""

from __future__ import annotations

import re
import uuid
from typing import Any


def build_excerpt(content: str, max_len: int = 280) -> str:
    text = re.sub(r"\s+", " ", content or "").strip()
    if max_len <= 0:
        return ""
    if len(text) <= max_len:
        return text
    if max_len <= 3:
        return text[:max_len]
    return text[: max_len - 3].rstrip() + "..."


def construct_citations(context_chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Create verified citations directly from retrieved backend chunks."""
    citations: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, int, str]] = set()

    for chunk in context_chunks:
        key = (chunk["document_id"], int(chunk["page_number"]), chunk["chunk_id"])
        if key in seen_keys:
            continue
        seen_keys.add(key)
        citations.append(
            {
                "citation_id": f"cit_{uuid.uuid4().hex[:12]}",
                "document_id": chunk["document_id"],
                "document_name": chunk["document_name"],
                "chunk_id": chunk["chunk_id"],
                "page_number": int(chunk["page_number"]),
                "excerpt": build_excerpt(chunk["content"]),
                "score": float(chunk.get("score", 0.0)),
                "verified": True,
            }
        )
    return citations


def validate_citations(
    answer_text: str,
    citations: list[dict[str, Any]],
    retrieved_chunks: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Verify citations against retrieved chunks and flag any unverified page claims."""
    valid_chunk_ids = {c["chunk_id"] for c in retrieved_chunks}
    valid_pages = {(c["document_name"].lower(), int(c["page_number"])) for c in retrieved_chunks}
    valid_page_numbers = {int(c["page_number"]) for c in retrieved_chunks}

    verified_citations: list[dict[str, Any]] = []
    for cit in citations:
        is_valid = (
            cit["chunk_id"] in valid_chunk_ids
            and (cit["document_name"].lower(), int(cit["page_number"])) in valid_pages
        )
        if is_valid:
            verified_citations.append({**cit, "verified": True})

    # Detect page numbers mentioned in LLM output that are not in retrieved chunks
    warnings: list[str] = []
    seen_warned_pages: set[int] = set()
    mentioned_pages = re.findall(r"\bpage\s+(\d+)\b", answer_text or "", flags=re.IGNORECASE)
    for p_str in mentioned_pages:
        p_num = int(p_str)
        if p_num not in valid_page_numbers and p_num not in seen_warned_pages:
            seen_warned_pages.add(p_num)
            warnings.append(
                f"Answer referenced Page {p_num}, which was not among the retrieved source pages."
            )

    return verified_citations, warnings
