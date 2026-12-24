# Contributing to GARDM

Thank you for contributing to **GARDM** (Local Document Intelligence & Hybrid RAG System).

## Architecture Overview

- `backend/` — FastAPI ingestion pipeline (PyMuPDF extraction, chunking, `BAAI/bge-small-en-v1.5` embeddings, SQLite + vector store) and hybrid retrieval (`BGE` cosine + `BM25` + `RRF`) with `qwen3:4b` via Ollama.
- `frontend/` — React + Vite + TypeScript + Tailwind CSS UI.
- `evaluation/` — Dataset runner measuring Precision@K, Recall@K, MRR, Hit Rate@K, Answer F1, Citation Precision/Recall, and Groundedness.

## Pull Request Workflow

1. Create a focused branch from `main` (`feat/...`, `fix/...`, `docs/...`).
2. Keep changes scoped to one issue or task.
3. Verify ingestion, retrieval, and citation grounding locally if modifying `backend/` or `evaluation/`.
4. Open a pull request describing what changed, why, and how you tested it.
