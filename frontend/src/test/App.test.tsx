import { describe, expect, it, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import App from '../App';
import { AskPage } from '../pages/AskPage';
import { DocumentsPage } from '../pages/DocumentsPage';
import { SearchPage } from '../pages/SearchPage';
import * as api from '../services/api';

vi.mock('../services/api', () => ({
  fetchSystemStatus: vi.fn().mockResolvedValue({
    backend: { available: true, message: 'FastAPI backend is running.', details: {} },
    ollama: { available: true, message: 'Ollama daemon is reachable.', details: {} },
    llm_model: { available: true, message: 'qwen3:4b ready', details: {} },
    embedding_model: { available: true, message: 'BGE ready', details: {} },
    database: { available: true, message: 'SQLite ready', details: {} },
    index: { available: true, message: 'Index ready', details: {} },
    storage: { available: true, message: 'Storage ready', details: {} },
  }),
  fetchDashboardStats: vi.fn().mockResolvedValue({
    total_documents: 3,
    indexed_documents: 3,
    failed_documents: 0,
    total_pages: 24,
    total_chunks: 48,
    total_queries: 5,
    llm_model: 'qwen3:4b',
    embedding_model: 'BAAI/bge-small-en-v1.5',
    storage_bytes: 1048576,
    recent_documents: [],
    recent_queries: [],
  }),
  fetchDocuments: vi.fn().mockResolvedValue([
    {
      document_id: 'doc_1',
      filename: 'doc_1_research.pdf',
      original_filename: 'research.pdf',
      file_hash: 'abc123',
      file_size: 2048,
      upload_timestamp: '2026-12-06T10:00:00Z',
      processing_status: 'Indexed',
      page_count: 5,
      chunk_count: 10,
      metadata: {},
    },
  ]),
  fetchChatHistory: vi.fn().mockResolvedValue([]),
  askQuestion: vi.fn().mockResolvedValue({
    query_id: 'qry_1',
    answer_id: 'ans_1',
    question: 'What is GARDM?',
    answer: 'GARDM is a local document intelligence system.',
    model_name: 'qwen3:4b',
    grounded: true,
    confidence_score: 0.88,
    citations: [
      {
        citation_id: 'cit_1',
        document_id: 'doc_1',
        document_name: 'research.pdf',
        chunk_id: 'doc_1_p1_c0',
        page_number: 1,
        excerpt: 'GARDM is a local document intelligence system.',
        score: 0.88,
        verified: true,
      },
    ],
    retrieved_chunks: [],
    timestamp: '2026-12-06T10:01:00Z',
  }),
  askQuestionStream: vi.fn().mockImplementation(async (_payload, onToken, onDone) => {
    onToken('GARDM is a local document intelligence system.');
    onDone({
      query_id: 'qry_1',
      answer_id: 'ans_1',
      timestamp: '2026-12-06T10:01:00Z',
      grounded: true,
      confidence_score: 0.88,
      citations: [
        {
          citation_id: 'cit_1',
          document_id: 'doc_1',
          document_name: 'research.pdf',
          chunk_id: 'doc_1_p1_c0',
          page_number: 1,
          excerpt: 'GARDM is a local document intelligence system.',
          score: 0.88,
          verified: true,
        },
      ],
      retrieved_chunks: [],
    });
  }),
  searchDocuments: vi.fn().mockResolvedValue({
    query: 'hybrid',
    mode: 'hybrid',
    total_results: 1,
    results: [
      {
        chunk_id: 'doc_1_p2_c1',
        document_id: 'doc_1',
        document_name: 'research.pdf',
        page_number: 2,
        chunk_index: 1,
        content: 'Hybrid retrieval combines BGE and BM25 using RRF.',
        score: 0.032,
        semantic_rank: 1,
        bm25_rank: 1,
        retrieval_method: 'hybrid (semantic + bm25)',
      },
    ],
  }),
  clearChatHistory: vi.fn().mockResolvedValue(undefined),
  deleteDocument: vi.fn().mockResolvedValue(undefined),
  reindexDocument: vi.fn().mockResolvedValue(undefined),
  fetchDocumentPages: vi.fn().mockResolvedValue({
    document_id: 'doc_1',
    document_name: 'research.pdf',
    total_pages: 1,
    pages: [{ document_id: 'doc_1', document_name: 'research.pdf', page_number: 1, content: 'Page 1 text', is_empty: false, image_only: false }],
  }),
  uploadDocuments: vi.fn().mockResolvedValue({ documents: [], skipped_duplicates: [], errors: [] }),
  fetchActivePipelineJobs: vi.fn().mockResolvedValue([]),
  fetchPipelineJobs: vi.fn().mockResolvedValue([]),
  fetchVerificationSummary: vi.fn().mockResolvedValue({
    total_checks: 4,
    passed: 4,
    failed: 0,
    warnings: 0,
    pending: 0,
    by_category: {},
    recent_checks: [],
  }),
}));

describe('GARDM Frontend', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders navigation sidebar and real dashboard metrics', async () => {
    render(<App />);
    expect(screen.getAllByText('GARDM').length).toBeGreaterThan(0);
    await waitFor(() => {
      expect(screen.getByText('Uploaded Documents')).toBeInTheDocument();
      expect(screen.getByText('24')).toBeInTheDocument();
      expect(screen.getAllByText('qwen3:4b').length).toBeGreaterThanOrEqual(1);
      expect(screen.getByText('LIVE PIPELINE MONITOR')).toBeInTheDocument();
      expect(screen.getByText('Document Ingestion Pipeline')).toBeInTheDocument();
      expect(screen.getByText('Question Answering (RAG) Pipeline')).toBeInTheDocument();
    });
  });

  it('renders Documents page and lists indexed documents', async () => {
    render(
      <MemoryRouter>
        <DocumentsPage />
      </MemoryRouter>
    );
    await waitFor(() => {
      expect(screen.getByText('research.pdf')).toBeInTheDocument();
      expect(screen.getAllByText('Indexed').length).toBeGreaterThanOrEqual(2);
    });
  });

  it('submits a question in Ask GARDM and displays verified citations', async () => {
    render(
      <MemoryRouter>
        <AskPage />
      </MemoryRouter>
    );
    await waitFor(() => {
      expect(screen.getByText('research.pdf')).toBeInTheDocument();
    });

    const input = screen.getByPlaceholderText(/Ask a question/i);
    fireEvent.change(input, { target: { value: 'What is GARDM?' } });
    fireEvent.click(screen.getByRole('button', { name: /Send/i }));

    await waitFor(() => {
      expect(screen.getByText('GARDM is a local document intelligence system.')).toBeInTheDocument();
      expect(screen.getByText(/research\.pdf — Page 1/i)).toBeInTheDocument();
    });
    expect(api.askQuestionStream).toHaveBeenCalledTimes(1);
  });

  it('runs hybrid search and displays rank breakdown', async () => {
    render(
      <MemoryRouter>
        <Routes>
          <Route path="/" element={<SearchPage />} />
        </Routes>
      </MemoryRouter>
    );
    const input = screen.getByPlaceholderText(/Enter search query/i);
    fireEvent.change(input, { target: { value: 'hybrid' } });
    fireEvent.click(screen.getByRole('button', { name: /^Search$/i }));

    await waitFor(() => {
      expect(screen.getByText(/Hybrid retrieval combines BGE and BM25/i)).toBeInTheDocument();
      expect(screen.getByText(/Sem #1/i)).toBeInTheDocument();
      expect(screen.getByText(/BM25 #1/i)).toBeInTheDocument();
    });
  });
});
