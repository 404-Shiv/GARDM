# GARDM — Local Document Intelligence and RAG System

## 1. Introduction
**GARDM** is a local-first AI document intelligence platform built around Retrieval-Augmented Generation (RAG). It enables users to upload PDF documents, extract page-preserving text, generate local CPU embeddings (`BAAI/bge-small-en-v1.5`), perform hybrid semantic + keyword retrieval (Reciprocal Rank Fusion), and ask natural-language questions answered by a local LLM (`qwen3:4b` via Ollama) with verifiable, backend-validated citations.

## 2. Problem Statement & Objectives
Standard LLM chatbots rely on parametric memory and often hallucinate facts or fabricate page references. GARDM solves this by grounding every response in locally indexed document chunks, preserving original PDF page numbers, enforcing retrieval confidence thresholds, and validating every citation against retrieved backend metadata.

**Core Objectives:**
- Operate 100% locally without paid cloud AI APIs.
- Run efficiently on CPU-only Windows laptops (~8 GB RAM).
- Separate retrieval quality from generation quality with measurable RAG evaluation.

## 3. Architecture
```
USER -> REACT FRONTEND (Vite + TypeScript + Tailwind)
          | HTTP / REST (/api/*)
          v
     FASTAPI BACKEND
       |-- Ingestion Pipeline: PDF Validation -> PyMuPDF Page Extraction -> Text Cleaning -> Token-Aware Chunking -> BGE Embeddings -> SQLite + Local Vector Store
       |-- Question Pipeline: Query Cleaning -> Hybrid Retrieval (BGE Cosine + BM25 + RRF) -> Confidence Gate -> Qwen3 4B (Ollama) -> Citation Validation
       '-- Evaluation Pipeline: Dataset Runner -> Precision@K, Recall@K, MRR, Hit Rate@K, Answer F1, Citation Precision/Recall, Groundedness
```

## 4. Technology Stack
- **Frontend**: React 18, Vite, TypeScript, Tailwind CSS, React Router, Axios, Lucide React, Recharts, Vitest
- **Backend**: Python 3.11, FastAPI, Uvicorn, Pydantic, PyMuPDF (`fitz`), NumPy, Scikit-learn, `rank-bm25`, Sentence Transformers, Requests, Pytest
- **Local LLM**: `qwen3:4b` via Ollama (`http://localhost:11434/api/chat`)
- **Embedding Model**: `BAAI/bge-small-en-v1.5` (384 dimensions, normalized, CPU)
- **Persistence**: SQLite (`data/database/gardm.db`), NumPy vector store (`data/indexes/`), local filesystem (`data/uploads/`, `data/extracted/`, `data/chunks/`)

## 5. Folder Structure
```
GARDM/
├── backend/
│   ├── app/
│   │   ├── api/routes/          # health, documents, search, chat, evaluation, settings
│   │   ├── core/                # config.py (HF_HOME, paths, runtime settings)
│   │   ├── database/            # db.py, repositories.py (SQLite schema & CRUD)
│   │   ├── evaluation/          # evaluator.py (retrieval + generation + citation metrics)
│   │   ├── schemas/             # Pydantic request/response models
│   │   ├── services/
│   │   │   ├── ingestion/       # validator.py, pipeline.py
│   │   │   ├── extraction/      # pdf_extractor.py (PyMuPDF, page-preserving)
│   │   │   ├── chunking/        # chunker.py (500 tokens / 100 overlap)
│   │   │   ├── embeddings/      # embedder.py (BGE singleton), vector_store.py
│   │   │   ├── retrieval/       # bm25_retriever.py, hybrid_retriever.py (RRF)
│   │   │   ├── generation/      # ollama_client.py, rag_service.py
│   │   │   └── citations/       # citation_engine.py
│   │   └── main.py
│   ├── tests/                   # Pytest unit & integration tests
│   ├── requirements.txt
│   └── .env.example
├── frontend/                    # React + Vite + TypeScript + Tailwind UI
├── data/                        # Local uploads, extracted JSON, chunks, indexes, SQLite DB
├── models/                      # Hugging Face model cache (HF_HOME)
├── evaluation/                  # datasets/ and results/
├── start_backend.bat
├── start_frontend.bat
└── start_gardm.bat
```

## 6. Setup & Installation

### 6.1 Python Backend
```powershell
cd D:\GAR\GARDM
.\venv\Scripts\activate
pip install -r backend\requirements.txt
```

### 6.2 Node Frontend
```powershell
cd D:\GAR\GARDM\frontend
npm install
```

### 6.3 Ollama & Qwen3 4B
1. Install Ollama for Windows and ensure the service is running (`ollama serve`).
2. Pull the configured model:
   ```powershell
   ollama pull qwen3:4b
   ```

### 6.4 Embedding Model (`BAAI/bge-small-en-v1.5`)
Set `HF_HOME=D:\GAR\GARDM\models` (handled automatically by `start_backend.bat` and `backend/app/core/config.py`). The model downloads once into `D:\GAR\GARDM\models` on first indexing or search, and is reused across restarts.

## 7. Running GARDM
Double-click `start_gardm.bat` or run from PowerShell:
```powershell
D:\GAR\GARDM\start_gardm.bat
```
- **Frontend**: http://localhost:5173
- **Backend**: http://localhost:8000
- **API Docs**: http://localhost:8000/docs

## 8. RAG Pipeline, Hybrid Retrieval & Citations
1. **Page-Preserving Extraction**: PyMuPDF extracts text per page (`1`-indexed), normalizes Unicode/whitespace, strips repeated headers/footers, and flags empty or image-only pages.
2. **Intelligent Chunking**: Splits at paragraph -> sentence -> clause -> word boundaries (default 500 tokens, 100 overlap) while preserving `document_id`, `document_name`, and `page_number`.
3. **Hybrid Retrieval (RRF)**: Combines dense cosine similarity (`BAAI/bge-small-en-v1.5`) with sparse keyword matching (`BM25Okapi`) using Reciprocal Rank Fusion: `RRF(d) = Σ 1 / (k + rank_i(d))`.
4. **Hallucination Control**: If retrieval returns no chunks or falls below `similarity_threshold`, GARDM returns `"I could not find sufficient supporting information in the uploaded documents to answer this question reliably."` without calling the LLM.
5. **Citation Validation**: Citations are constructed strictly from backend-retrieved chunk metadata and validated against retrieved pages.

## 9. Evaluation Methodology
Datasets live in `evaluation/datasets/*.json` with fields `question`, `expected_answer`, `expected_document`, `expected_pages`, and `relevant_chunk_ids`. The evaluator reports:
- **Retrieval**: `Precision@K`, `Recall@K`, `MRR`, `Hit Rate@K`
- **Generation & Citations**: `Answer Correctness` (token F1), `Citation Precision`, `Citation Recall`, `Groundedness`

## 10. Running Tests
```powershell
# Backend tests (mocked LLM & deterministic embedder)
D:\GAR\GARDM\venv\Scripts\python.exe -m pytest D:\GAR\GARDM\backend\tests -v

# Frontend tests
cd D:\GAR\GARDM\frontend
npm run test
```

## 11. Current Limitations & Future Enhancements
- **Scanned / Image-Only PDFs**: Detected and reported cleanly; OCR (e.g., Tesseract/PaddleOCR) is not included in the initial release. The extractor layer (`BaseExtractor`) is modular for future OCR integration.
- **CPU Inference Speed**: Large contexts on 8 GB RAM laptops may take several seconds per query depending on Ollama quantization.
