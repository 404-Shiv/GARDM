import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  Check,
  ChevronDown,
  ChevronUp,
  Copy,
  Send,
  Trash2,
} from 'lucide-react';
import {
  askQuestionStream,
  clearChatHistory,
  fetchChatHistory,
  fetchDocuments,
} from '../services/api';
import {
  PipelineOutline,
  type PipelineStage,
} from '../components/pipeline/PipelineOutline';
import type { CitationItem, DocumentItem, RetrievedChunkDebug } from '../types';

interface ChatTurn {
  id: string;
  question: string;
  answer: string;
  grounded: boolean;
  confidence_score: number;
  citations: CitationItem[];
  retrieved_chunks?: RetrievedChunkDebug[];
  timestamp: string;
}

export function AskPage() {
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [question, setQuestion] = useState('');
  const [topK, setTopK] = useState(8);
  const [threshold, setThreshold] = useState(0.3);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expandedCitations, setExpandedCitations] = useState<Record<string, boolean>>({});
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [showPipeline, setShowPipeline] = useState(true);
  const [ragStages, setRagStages] = useState<PipelineStage[]>([
    { id: 'query', label: 'Query', detail: 'Clean & scope', status: 'idle' },
    { id: 'retrieving', label: 'Hybrid Retrieval', detail: 'BGE + BM25 + RRF', status: 'idle' },
    { id: 'context_check', label: 'Confidence Gate', detail: 'Threshold check', status: 'idle' },
    { id: 'generating', label: 'Qwen3 4B', detail: 'Local LLM', status: 'idle' },
    { id: 'citations', label: 'Citation Check', detail: 'Verify sources', status: 'idle' },
  ]);

  useEffect(() => {
    const init = async () => {
      try {
        const [docs, history] = await Promise.all([
          fetchDocuments('Indexed'),
          fetchChatHistory(30),
        ]);
        setDocuments(docs);
        setSelectedIds(docs.map((d) => d.document_id));
        const mapped: ChatTurn[] = history
          .slice()
          .reverse()
          .map((h) => ({
            id: h.answer_id,
            question: h.question,
            answer: h.answer_text,
            grounded: h.grounded,
            confidence_score: h.confidence_score,
            citations: h.citations,
            timestamp: h.timestamp,
          }));
        setTurns(mapped);
      } catch {
        setError('Unable to load documents or chat history.');
      }
    };
    init();
  }, []);

  const toggleDoc = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const handleSend = async () => {
    const q = question.trim();
    if (!q || loading) return;
    setError(null);
    setLoading(true);
    const tempId = `temp_${Date.now()}`;
    setQuestion('');

    setTurns((prev) => [
      ...prev,
      {
        id: tempId,
        question: q,
        answer: '',
        grounded: true,
        confidence_score: 0,
        citations: [],
        timestamp: new Date().toISOString(),
      },
    ]);

    setRagStages([
      { id: 'query', label: 'Query', detail: 'Normalized', status: 'done' },
      { id: 'retrieving', label: 'Hybrid Retrieval', detail: 'Searching...', status: 'active' },
      { id: 'context_check', label: 'Confidence Gate', detail: 'Pending', status: 'idle' },
      { id: 'generating', label: 'Qwen3 4B', detail: 'Pending', status: 'idle' },
      { id: 'citations', label: 'Citation Check', detail: 'Pending', status: 'idle' },
    ]);

    const stageOrder = ['query', 'retrieving', 'context_check', 'generating', 'citations'];

    try {
      await askQuestionStream(
        {
          question: q,
          document_ids: selectedIds.length > 0 ? selectedIds : undefined,
          top_k: topK,
          similarity_threshold: threshold,
        },
        (token) => {
          setTurns((prev) =>
            prev.map((t) =>
              t.id === tempId ? { ...t, answer: t.answer + token } : t
            )
          );
        },
        (meta) => {
          setTurns((prev) =>
            prev.map((t) =>
              t.id === tempId
                ? {
                    ...t,
                    id: meta.answer_id,
                    grounded: meta.grounded,
                    confidence_score: meta.confidence_score,
                    citations: meta.citations,
                    retrieved_chunks: meta.retrieved_chunks,
                    timestamp: meta.timestamp,
                  }
                : t
            )
          );
          setRagStages((prev) =>
            prev.map((s) => {
              if (!meta.grounded && (s.id === 'generating' || s.id === 'citations')) {
                return {
                  ...s,
                  status: 'warning',
                  detail: s.id === 'generating' ? 'Skipped (low context)' : '0 citations',
                };
              }
              return {
                ...s,
                status: 'done',
                detail:
                  s.id === 'citations'
                    ? `${meta.citations.length} verified`
                    : s.id === 'context_check'
                    ? `${Math.round(meta.confidence_score * 100)}% conf.`
                    : s.detail,
              };
            })
          );
        },
        (activeStage, detail) => {
          const activeIdx = stageOrder.indexOf(activeStage);
          setRagStages((prev) =>
            prev.map((s) => {
              const idx = stageOrder.indexOf(s.id);
              if (idx < activeIdx) {
                return { ...s, status: 'done' };
              }
              if (idx === activeIdx) {
                return { ...s, status: 'active', detail: detail || s.detail };
              }
              return { ...s, status: 'idle' };
            })
          );
        }
      );
    } catch (err: unknown) {
      setTurns((prev) => prev.filter((t) => t.id !== tempId));
      setRagStages((prev) =>
        prev.map((s) => (s.status === 'active' ? { ...s, status: 'error' } : s))
      );
      const detail =
        (err as { message?: string })?.message ||
        'Failed to generate response. Check Ollama and backend status.';
      setError(detail);
    } finally {
      setLoading(false);
    }
  };

  const handleClear = async () => {
    await clearChatHistory();
    setTurns([]);
  };

  const copyCitation = (cit: CitationItem) => {
    const text = `${cit.document_name} — Page ${cit.page_number}: "${cit.excerpt}"`;
    navigator.clipboard.writeText(text);
    setCopiedId(cit.citation_id);
    setTimeout(() => setCopiedId(null), 1500);
  };

  return (
    <div className="flex flex-col lg:flex-row gap-6 h-[calc(100vh-7rem)]">
      {/* Left Scope & Retrieval Panel */}
      <aside className="w-full lg:w-72 shrink-0 bg-white border border-neutral-200 rounded-lg p-4 flex flex-col justify-between overflow-y-auto">
        <div className="space-y-4">
          <div>
            <h2 className="text-sm font-semibold text-neutral-950">
              Document Scope
            </h2>
            <p className="text-xs text-neutral-500 mt-0.5">
              {selectedIds.length === 0
                ? 'No documents selected (all indexed documents will be searched).'
                : `${selectedIds.length} of ${documents.length} indexed documents selected.`}
            </p>
            <div className="flex items-center gap-2 mt-2">
              <button
                type="button"
                onClick={() => setSelectedIds(documents.map((d) => d.document_id))}
                className="text-xs px-2 py-1 rounded border border-neutral-300 hover:bg-neutral-100"
              >
                Select All
              </button>
              <button
                type="button"
                onClick={() => setSelectedIds([])}
                className="text-xs px-2 py-1 rounded border border-neutral-300 hover:bg-neutral-100"
              >
                Clear
              </button>
            </div>
          </div>

          <div className="space-y-1.5 max-h-60 overflow-y-auto pr-1">
            {documents.length === 0 ? (
              <p className="text-xs text-neutral-500">
                No indexed documents available.
              </p>
            ) : (
              documents.map((doc) => (
                <label
                  key={doc.document_id}
                  className="flex items-start gap-2 text-xs text-neutral-800 p-1.5 rounded hover:bg-neutral-50 cursor-pointer"
                >
                  <input
                    type="checkbox"
                    checked={selectedIds.includes(doc.document_id)}
                    onChange={() => toggleDoc(doc.document_id)}
                    className="mt-0.5 accent-neutral-900"
                  />
                  <span className="truncate">{doc.original_filename}</span>
                </label>
              ))
            )}
          </div>

          <div className="pt-4 border-t border-neutral-200 space-y-3">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-neutral-500">
              Retrieval Settings
            </h3>
            <div>
              <label className="flex justify-between text-xs text-neutral-700 mb-1">
                <span>Top-K Chunks</span>
                <span className="font-mono">{topK}</span>
              </label>
              <input
                type="range"
                min={1}
                max={20}
                value={topK}
                onChange={(e) => setTopK(Number(e.target.value))}
                className="w-full accent-neutral-900"
              />
            </div>
            <div>
              <label className="flex justify-between text-xs text-neutral-700 mb-1">
                <span>Similarity Threshold</span>
                <span className="font-mono">{threshold.toFixed(2)}</span>
              </label>
              <input
                type="range"
                min={0}
                max={0.8}
                step={0.05}
                value={threshold}
                onChange={(e) => setThreshold(Number(e.target.value))}
                className="w-full accent-neutral-900"
              />
            </div>
          </div>
        </div>

        <button
          type="button"
          onClick={handleClear}
          className="mt-4 w-full inline-flex items-center justify-center gap-2 px-3 py-2 text-xs font-medium rounded-md border border-neutral-300 text-neutral-700 hover:bg-neutral-100"
        >
          <Trash2 className="h-3.5 w-3.5" />
          Clear Conversation
        </button>
      </aside>

      {/* Main Chat Panel */}
      <section className="flex-1 bg-white border border-neutral-200 rounded-lg flex flex-col min-w-0">
        <div className="px-5 py-3.5 border-b border-neutral-200 flex items-center justify-between">
          <div>
            <h1 className="text-base font-semibold text-neutral-950">
              Ask GARDM
            </h1>
            <p className="text-xs text-neutral-500">
              Document-grounded answers via Qwen3 4B with verified citations
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setShowPipeline((p) => !p)}
              className="text-xs px-2.5 py-1 rounded border border-neutral-300 bg-white text-neutral-700 hover:bg-neutral-100"
            >
              {showPipeline ? 'Hide Pipeline' : 'Show Pipeline'}
            </button>
            <span className="text-xs px-2.5 py-1 rounded bg-neutral-100 text-neutral-700 border border-neutral-200">
              {selectedIds.length > 0
                ? `Scope: ${selectedIds.length} doc(s)`
                : 'Scope: All indexed docs'}
            </span>
          </div>
        </div>

        {showPipeline && (
          <div className="px-4 pt-3 pb-2 border-b border-neutral-200 bg-neutral-50/70">
            <PipelineOutline
              title="RAG Automation Pipeline"
              stages={ragStages}
              compact
            />
          </div>
        )}

        <div className="flex-1 overflow-y-auto p-5 space-y-6">
          {turns.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center max-w-md mx-auto">
              <p className="text-sm font-medium text-neutral-900">
                Ask a question about your uploaded documents
              </p>
              <p className="text-xs text-neutral-500 mt-1">
                Try summarizing a report, extracting numerical metrics, or comparing concepts across multiple PDFs.
              </p>
            </div>
          ) : (
            turns.map((turn) => (
              <div key={turn.id} className="space-y-3">
                <div className="flex justify-end">
                  <div className="bg-neutral-900 text-white text-sm px-4 py-2.5 rounded-lg max-w-2xl">
                    {turn.question}
                  </div>
                </div>

                <div className="bg-neutral-50 border border-neutral-200 rounded-lg p-4 space-y-3">
                  <div className="flex items-center justify-between text-xs text-neutral-500">
                    <span className="font-medium text-neutral-800">
                      GARDM · {turn.grounded ? 'Grounded Answer' : 'Insufficient Evidence'}
                    </span>
                    <span>Confidence: {(turn.confidence_score * 100).toFixed(0)}%</span>
                  </div>

                  <p className="text-sm text-neutral-900 whitespace-pre-wrap leading-relaxed">
                    {turn.answer}
                  </p>

                  {turn.citations.length > 0 && (
                    <div className="pt-3 border-t border-neutral-200 space-y-2">
                      <p className="text-xs font-semibold text-neutral-700">
                        Verified Sources ({turn.citations.length})
                      </p>
                      <div className="space-y-2">
                        {turn.citations.map((cit, idx) => {
                          const isExpanded = Boolean(expandedCitations[cit.citation_id]);
                          return (
                            <div
                              key={cit.citation_id}
                              className="bg-white border border-neutral-200 rounded p-2.5 text-xs"
                            >
                              <div className="flex items-center justify-between gap-2">
                                <button
                                  type="button"
                                  onClick={() =>
                                    setExpandedCitations((prev) => ({
                                      ...prev,
                                      [cit.citation_id]: !prev[cit.citation_id],
                                    }))
                                  }
                                  className="flex items-center gap-1.5 font-medium text-neutral-900 text-left"
                                >
                                  <span>
                                    {idx + 1}. {cit.document_name} — Page {cit.page_number}
                                  </span>
                                  {isExpanded ? (
                                    <ChevronUp className="h-3.5 w-3.5 text-neutral-500" />
                                  ) : (
                                    <ChevronDown className="h-3.5 w-3.5 text-neutral-500" />
                                  )}
                                </button>
                                <button
                                  type="button"
                                  onClick={() => copyCitation(cit)}
                                  className="inline-flex items-center gap-1 text-neutral-500 hover:text-neutral-900"
                                  title="Copy citation"
                                >
                                  {copiedId === cit.citation_id ? (
                                    <Check className="h-3.5 w-3.5" />
                                  ) : (
                                    <Copy className="h-3.5 w-3.5" />
                                  )}
                                </button>
                              </div>
                              {isExpanded && (
                                <p className="mt-2 text-neutral-600 leading-relaxed border-t border-neutral-100 pt-2">
                                  {cit.excerpt}
                                </p>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            ))
          )}

          {loading && (
            <div className="p-4 border border-neutral-200 rounded-lg bg-neutral-50 text-sm text-neutral-600">
              Retrieving relevant passages and generating grounded answer...
            </div>
          )}
        </div>

        {error && (
          <div className="mx-5 mb-3 p-3 rounded border border-neutral-400 bg-neutral-100 text-xs text-neutral-900 flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <div className="p-4 border-t border-neutral-200 flex items-end gap-3">
          <textarea
            rows={2}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                handleSend();
              }
            }}
            placeholder="Ask a question about the selected documents... (Enter to send, Shift+Enter for newline)"
            className="flex-1 resize-none px-3 py-2 text-sm border border-neutral-300 rounded-md focus:outline-none focus:border-neutral-900"
          />
          <button
            type="button"
            disabled={loading || !question.trim()}
            onClick={handleSend}
            className="inline-flex items-center gap-2 px-4 py-2.5 text-sm font-medium rounded-md bg-neutral-900 text-white hover:bg-neutral-800 disabled:opacity-50"
          >
            <Send className="h-4 w-4" />
            Send
          </button>
        </div>
      </section>
    </div>
  );
}
