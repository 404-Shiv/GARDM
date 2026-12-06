import React, { useEffect, useState } from 'react';
import { Search } from 'lucide-react';
import { fetchDocuments, searchDocuments } from '../services/api';
import type { DocumentItem, SearchResult } from '../types';

export function SearchPage() {
  const [query, setQuery] = useState('');
  const [mode, setMode] = useState<'hybrid' | 'semantic' | 'keyword'>('hybrid');
  const [topK, setTopK] = useState(8);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [selectedDocId, setSelectedDocId] = useState<string>('');
  const [results, setResults] = useState<SearchResult[]>([]);
  const [loading, setLoading] = useState(false);
  const [searched, setSearched] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchDocuments('Indexed').then(setDocuments).catch(() => {});
  }, []);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const res = await searchDocuments({
        query: query.trim(),
        mode,
        top_k: topK,
        document_ids: selectedDocId ? [selectedDocId] : undefined,
      });
      setResults(res.results);
      setSearched(true);
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        'Search failed.';
      setError(detail);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-neutral-950">
          Retrieval & Search Inspector
        </h1>
        <p className="text-sm text-neutral-500 mt-1">
          Inspect semantic (BGE), keyword (BM25), and Reciprocal Rank Fusion (RRF) rankings across indexed chunks.
        </p>
      </div>

      <form
        onSubmit={handleSearch}
        className="bg-white border border-neutral-200 rounded-lg p-4 space-y-4"
      >
        <div className="flex flex-col sm:flex-row gap-3">
          <div className="relative flex-1">
            <Search className="h-4 w-4 text-neutral-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Enter search query..."
              className="w-full pl-9 pr-3 py-2 text-sm border border-neutral-300 rounded-md focus:outline-none focus:border-neutral-900"
            />
          </div>
          <button
            type="submit"
            disabled={loading || !query.trim()}
            className="px-5 py-2 text-sm font-medium rounded-md bg-neutral-900 text-white hover:bg-neutral-800 disabled:opacity-50"
          >
            {loading ? 'Searching...' : 'Search'}
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-4 text-xs">
          <div className="flex items-center gap-1.5">
            <span className="text-neutral-500 font-medium">Mode:</span>
            {(['hybrid', 'semantic', 'keyword'] as const).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => setMode(m)}
                className={`px-2.5 py-1 rounded border capitalize ${
                  mode === m
                    ? 'bg-neutral-900 text-white border-neutral-900'
                    : 'bg-white text-neutral-700 border-neutral-300 hover:bg-neutral-100'
                }`}
              >
                {m}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2">
            <span className="text-neutral-500 font-medium">Document:</span>
            <select
              value={selectedDocId}
              onChange={(e) => setSelectedDocId(e.target.value)}
              className="px-2.5 py-1 border border-neutral-300 rounded bg-white text-neutral-800"
            >
              <option value="">All indexed documents</option>
              {documents.map((d) => (
                <option key={d.document_id} value={d.document_id}>
                  {d.original_filename}
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center gap-2">
            <span className="text-neutral-500 font-medium">Top-K:</span>
            <input
              type="number"
              min={1}
              max={50}
              value={topK}
              onChange={(e) => setTopK(Number(e.target.value))}
              className="w-16 px-2 py-1 border border-neutral-300 rounded text-neutral-800"
            />
          </div>
        </div>
      </form>

      {error && (
        <div className="p-3 rounded border border-neutral-400 bg-neutral-100 text-sm text-neutral-900">
          {error}
        </div>
      )}

      {searched && results.length === 0 && (
        <div className="p-8 bg-white border border-neutral-200 rounded-lg text-center text-sm text-neutral-500">
          No matching chunks found.
        </div>
      )}

      <div className="space-y-3">
        {results.map((r, idx) => (
          <div
            key={r.chunk_id}
            className="bg-white border border-neutral-200 rounded-lg p-4 space-y-2"
          >
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="font-medium text-neutral-950">
                #{idx + 1} · {r.document_name} — Page {r.page_number}
              </div>
              <div className="flex flex-wrap items-center gap-2 font-mono text-neutral-600">
                <span className="px-2 py-0.5 rounded bg-neutral-100 border border-neutral-200">
                  {r.retrieval_method}
                </span>
                <span>Score: {r.score.toFixed(4)}</span>
                {r.semantic_rank != null && <span>Sem #{r.semantic_rank}</span>}
                {r.bm25_rank != null && <span>BM25 #{r.bm25_rank}</span>}
              </div>
            </div>
            <p className="text-sm text-neutral-800 whitespace-pre-wrap leading-relaxed">
              {r.content}
            </p>
          </div>
        ))}
      </div>
    </div>
  );
}
