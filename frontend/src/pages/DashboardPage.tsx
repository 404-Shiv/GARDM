import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  Cpu,
  Database,
  FileText,
  HardDrive,
  Layers,
  MessageSquare,
  Upload,
} from 'lucide-react';
import { fetchDashboardStats, fetchSystemStatus } from '../services/api';
import {
  PipelineOutline,
  type PipelineStage,
} from '../components/pipeline/PipelineOutline';
import { PipelineOverview } from '../components/pipeline/PipelineOverview';
import type { DashboardStats, SystemStatus } from '../types';

function formatBytes(bytes: number): string {
  if (bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${(bytes / Math.pow(k, i)).toFixed(1)} ${sizes[i]}`;
}

export function DashboardPage() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const load = async () => {
      try {
        setLoading(true);
        const [d, s] = await Promise.all([
          fetchDashboardStats(),
          fetchSystemStatus(),
        ]);
        setStats(d);
        setStatus(s);
        setError(null);
      } catch (err) {
        setError('Unable to reach the GARDM backend. Ensure the FastAPI server is running.');
      } finally {
        setLoading(false);
      }
    };
    load();
  }, []);

  if (loading) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold text-neutral-950">Dashboard</h1>
        <p className="text-sm text-neutral-500">Loading workspace metrics...</p>
      </div>
    );
  }

  if (error || !stats) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold text-neutral-950">Dashboard</h1>
        <div className="p-4 bg-white border border-neutral-300 rounded-lg text-sm text-neutral-800">
          {error || 'No dashboard data available.'}
        </div>
      </div>
    );
  }

  const statCards = [
    { label: 'Uploaded Documents', value: stats.total_documents, icon: FileText },
    { label: 'Indexed Documents', value: stats.indexed_documents, icon: Database },
    { label: 'Extracted Pages', value: stats.total_pages, icon: Layers },
    { label: 'Indexed Chunks', value: stats.total_chunks, icon: Layers },
    { label: 'Questions Asked', value: stats.total_queries, icon: MessageSquare },
    { label: 'Local Storage', value: formatBytes(stats.storage_bytes), icon: HardDrive },
  ];

  return (
    <div className="space-y-8">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-neutral-950">
            Dashboard
          </h1>
          <p className="text-sm text-neutral-500 mt-1">
            Overview of local document indexing, retrieval corpus, and AI models.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <Link
            to="/documents"
            className="inline-flex items-center gap-2 px-4 py-2 text-sm font-medium rounded-md border border-neutral-300 bg-white text-neutral-900 hover:bg-neutral-100"
          >
            <Upload className="h-4 w-4" />
            Upload PDF
          </Link>
          <Link
            to="/ask"
            className="inline-flex items-center gap-2 px-4 py-2 text-sm font-medium rounded-md bg-neutral-900 text-white hover:bg-neutral-800"
          >
            <MessageSquare className="h-4 w-4" />
            Ask GARDM
          </Link>
        </div>
      </div>

      {/* Metrics Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {statCards.map(({ label, value, icon: Icon }) => (
          <div
            key={label}
            className="bg-white border border-neutral-200 rounded-lg p-5 flex items-start justify-between"
          >
            <div>
              <p className="text-xs font-medium text-neutral-500 uppercase tracking-wider">
                {label}
              </p>
              <p className="text-2xl font-semibold text-neutral-950 mt-2">
                {value}
              </p>
            </div>
            <Icon className="h-5 w-5 text-neutral-400" />
          </div>
        ))}
      </div>

      {/* Active Models */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="bg-white border border-neutral-200 rounded-lg p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-neutral-500 uppercase tracking-wider">
              Local LLM
            </span>
            <Cpu className="h-4 w-4 text-neutral-400" />
          </div>
          <p className="text-lg font-semibold text-neutral-950 mt-2 font-mono">
            {stats.llm_model}
          </p>
          <p className="text-xs text-neutral-600 mt-1">
            {status?.llm_model.message || 'Checking Ollama status...'}
          </p>
        </div>

        <div className="bg-white border border-neutral-200 rounded-lg p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-neutral-500 uppercase tracking-wider">
              Embedding Model
            </span>
            <Database className="h-4 w-4 text-neutral-400" />
          </div>
          <p className="text-lg font-semibold text-neutral-950 mt-2 font-mono">
            {stats.embedding_model}
          </p>
          <p className="text-xs text-neutral-600 mt-1">
            {status?.embedding_model.message || '384-dimensional CPU embeddings'}
          </p>
        </div>
      </div>

      {/* Automation Pipeline Outlines */}
      {(() => {
        const hasDocs = stats.indexed_documents > 0;
        const ingestionStages: PipelineStage[] = [
          {
            id: 'validate',
            label: 'PDF Validation',
            detail: `${stats.total_documents} uploaded`,
            status: stats.total_documents > 0 ? 'done' : 'idle',
          },
          {
            id: 'extract',
            label: 'PyMuPDF Extract',
            detail: `${stats.total_pages} pages preserved`,
            status: stats.total_pages > 0 ? 'done' : 'idle',
          },
          {
            id: 'chunk',
            label: 'Chunking',
            detail: `${stats.total_chunks} chunks (500/100)`,
            status: stats.total_chunks > 0 ? 'done' : 'idle',
          },
          {
            id: 'embed',
            label: 'BGE Embeddings',
            detail: status?.embedding_model.available ? '384-d ready' : 'Loads on demand',
            status: hasDocs ? 'done' : status?.embedding_model.available ? 'done' : 'idle',
          },
          {
            id: 'index',
            label: 'Local Index',
            detail: 'SQLite + NumPy + BM25',
            status: hasDocs ? 'done' : 'idle',
          },
        ];

        const ragStages: PipelineStage[] = [
          {
            id: 'query',
            label: 'Query Cleaning',
            detail: `${stats.total_queries} queries run`,
            status: stats.total_queries > 0 ? 'done' : 'idle',
          },
          {
            id: 'retrieve',
            label: 'Hybrid Retrieval',
            detail: 'BGE Cosine + BM25 + RRF',
            status: hasDocs ? 'done' : 'idle',
          },
          {
            id: 'gate',
            label: 'Confidence Gate',
            detail: 'Hallucination control',
            status: hasDocs ? 'done' : 'idle',
          },
          {
            id: 'llm',
            label: 'Qwen3 4B',
            detail: status?.llm_model.available ? 'Ollama ready' : 'Ollama offline',
            status: status?.llm_model.available ? 'done' : 'warning',
          },
          {
            id: 'cite',
            label: 'Citation Check',
            detail: 'Page-verified sources',
            status: stats.total_queries > 0 ? 'done' : 'idle',
          },
        ];

        return (
          <div className="space-y-4">
            <PipelineOverview />
            <PipelineOutline
              title="Document Ingestion Pipeline"
              subtitle="Automated local PDF processing from upload to persisted vector & keyword index"
              stages={ingestionStages}
            />
            <PipelineOutline
              title="Question Answering (RAG) Pipeline"
              subtitle="End-to-end grounded retrieval, generation, and citation verification flow"
              stages={ragStages}
            />
          </div>
        );
      })()}

      {/* Recent Documents & Recent Queries */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white border border-neutral-200 rounded-lg p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold text-neutral-950">
              Recent Documents
            </h2>
            <Link
              to="/documents"
              className="text-xs text-neutral-600 hover:text-neutral-950 inline-flex items-center gap-1"
            >
              View all <ArrowRight className="h-3 w-3" />
            </Link>
          </div>
          {stats.recent_documents.length === 0 ? (
            <p className="text-sm text-neutral-500 py-4">
              No documents uploaded yet. Upload a PDF to begin indexing.
            </p>
          ) : (
            <ul className="divide-y divide-neutral-100">
              {stats.recent_documents.map((doc) => (
                <li
                  key={doc.document_id}
                  className="py-3 flex items-center justify-between gap-4 text-sm"
                >
                  <div className="min-w-0">
                    <p className="font-medium text-neutral-900 truncate">
                      {doc.original_filename}
                    </p>
                    <p className="text-xs text-neutral-500">
                      {doc.page_count} pages · {doc.chunk_count} chunks
                    </p>
                  </div>
                  <span className="px-2 py-0.5 text-xs rounded border border-neutral-200 bg-neutral-50 text-neutral-700 shrink-0">
                    {doc.processing_status}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="bg-white border border-neutral-200 rounded-lg p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold text-neutral-950">
              Recent Questions
            </h2>
            <Link
              to="/ask"
              className="text-xs text-neutral-600 hover:text-neutral-950 inline-flex items-center gap-1"
            >
              Open chat <ArrowRight className="h-3 w-3" />
            </Link>
          </div>
          {stats.recent_queries.length === 0 ? (
            <p className="text-sm text-neutral-500 py-4">
              No questions asked yet.
            </p>
          ) : (
            <ul className="divide-y divide-neutral-100">
              {stats.recent_queries.map((q) => (
                <li key={q.query_id} className="py-3 text-sm">
                  <p className="font-medium text-neutral-900 line-clamp-1">
                    {q.question}
                  </p>
                  <p className="text-xs text-neutral-500 mt-0.5">
                    {q.citations.length} citations ·{' '}
                    {q.grounded ? 'Grounded' : 'Insufficient evidence'}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
