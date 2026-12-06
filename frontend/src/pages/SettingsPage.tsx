import React, { useEffect, useState } from 'react';
import { Save } from 'lucide-react';
import { fetchSettings, updateSettings } from '../services/api';
import type { AppSettings } from '../types';

export function SettingsPage() {
  const [form, setForm] = useState<AppSettings | null>(null);
  const [originalEmbeddingModel, setOriginalEmbeddingModel] = useState('');
  const [confirmModelChange, setConfirmModelChange] = useState(false);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchSettings()
      .then((data) => {
        setForm(data);
        setOriginalEmbeddingModel(data.embedding_model);
      })
      .catch(() => setError('Failed to load settings.'));
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form) return;
    setSaving(true);
    setMessage(null);
    setError(null);
    try {
      const updated = await updateSettings({
        ollama_base_url: form.ollama_base_url,
        llm_model: form.llm_model,
        llm_timeout_seconds: form.llm_timeout_seconds,
        llm_temperature: form.llm_temperature,
        llm_max_tokens: form.llm_max_tokens,
        embedding_model: form.embedding_model,
        confirm_embedding_model_change: confirmModelChange,
        chunk_size_tokens: form.chunk_size_tokens,
        chunk_overlap_tokens: form.chunk_overlap_tokens,
        retrieval_top_k: form.retrieval_top_k,
        rrf_constant: form.rrf_constant,
        context_max_chunks: form.context_max_chunks,
        context_max_chars: form.context_max_chars,
        similarity_threshold: form.similarity_threshold,
        max_upload_size_mb: form.max_upload_size_mb,
      });
      setForm(updated);
      setOriginalEmbeddingModel(updated.embedding_model);
      setConfirmModelChange(false);
      setMessage('Settings saved and persisted.');
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        'Failed to save settings.';
      setError(detail);
    } finally {
      setSaving(false);
    }
  };

  if (!form) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold text-neutral-950">Settings</h1>
        <p className="text-sm text-neutral-500">{error || 'Loading settings...'}</p>
      </div>
    );
  }

  const embeddingChanged = form.embedding_model !== originalEmbeddingModel;

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-neutral-950">
          Settings
        </h1>
        <p className="text-sm text-neutral-500 mt-1">
          Configure local Ollama inference, embedding model, chunking, and hybrid retrieval parameters.
        </p>
      </div>

      {message && (
        <div className="p-3 rounded border border-neutral-300 bg-white text-sm text-neutral-800">
          {message}
        </div>
      )}
      {error && (
        <div className="p-3 rounded border border-neutral-400 bg-neutral-100 text-sm text-neutral-900">
          {error}
        </div>
      )}

      <form onSubmit={handleSave} className="space-y-6">
        <div className="bg-white border border-neutral-200 rounded-lg p-5 space-y-4">
          <h2 className="text-sm font-semibold text-neutral-950">Local LLM (Ollama)</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
            <label className="space-y-1">
              <span className="text-xs text-neutral-600">Ollama Endpoint</span>
              <input
                type="text"
                value={form.ollama_base_url}
                onChange={(e) => setForm({ ...form, ollama_base_url: e.target.value })}
                className="w-full px-3 py-2 border border-neutral-300 rounded-md"
              />
            </label>
            <label className="space-y-1">
              <span className="text-xs text-neutral-600">LLM Model Identifier</span>
              <input
                type="text"
                value={form.llm_model}
                onChange={(e) => setForm({ ...form, llm_model: e.target.value })}
                className="w-full px-3 py-2 border border-neutral-300 rounded-md font-mono"
              />
            </label>
            <label className="space-y-1">
              <span className="text-xs text-neutral-600">Temperature</span>
              <input
                type="number"
                step="0.05"
                min="0"
                max="2"
                value={form.llm_temperature}
                onChange={(e) => setForm({ ...form, llm_temperature: Number(e.target.value) })}
                className="w-full px-3 py-2 border border-neutral-300 rounded-md"
              />
            </label>
            <label className="space-y-1">
              <span className="text-xs text-neutral-600">Max Tokens</span>
              <input
                type="number"
                min="64"
                max="8192"
                value={form.llm_max_tokens}
                onChange={(e) => setForm({ ...form, llm_max_tokens: Number(e.target.value) })}
                className="w-full px-3 py-2 border border-neutral-300 rounded-md"
              />
            </label>
          </div>
        </div>

        <div className="bg-white border border-neutral-200 rounded-lg p-5 space-y-4">
          <h2 className="text-sm font-semibold text-neutral-950">
            Embeddings & Chunking
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
            <label className="space-y-1">
              <span className="text-xs text-neutral-600">Embedding Model</span>
              <input
                type="text"
                value={form.embedding_model}
                onChange={(e) => setForm({ ...form, embedding_model: e.target.value })}
                className="w-full px-3 py-2 border border-neutral-300 rounded-md font-mono"
              />
            </label>
            <label className="space-y-1">
              <span className="text-xs text-neutral-600">Max Upload Size (MB)</span>
              <input
                type="number"
                min="1"
                max="500"
                value={form.max_upload_size_mb}
                onChange={(e) => setForm({ ...form, max_upload_size_mb: Number(e.target.value) })}
                className="w-full px-3 py-2 border border-neutral-300 rounded-md"
              />
            </label>
            <label className="space-y-1">
              <span className="text-xs text-neutral-600">Chunk Size (Tokens)</span>
              <input
                type="number"
                min="100"
                max="2000"
                value={form.chunk_size_tokens}
                onChange={(e) => setForm({ ...form, chunk_size_tokens: Number(e.target.value) })}
                className="w-full px-3 py-2 border border-neutral-300 rounded-md"
              />
            </label>
            <label className="space-y-1">
              <span className="text-xs text-neutral-600">Chunk Overlap (Tokens)</span>
              <input
                type="number"
                min="0"
                max="500"
                value={form.chunk_overlap_tokens}
                onChange={(e) => setForm({ ...form, chunk_overlap_tokens: Number(e.target.value) })}
                className="w-full px-3 py-2 border border-neutral-300 rounded-md"
              />
            </label>
          </div>
          {embeddingChanged && (
            <label className="flex items-center gap-2 text-xs text-neutral-900 bg-neutral-100 p-3 rounded border border-neutral-300">
              <input
                type="checkbox"
                checked={confirmModelChange}
                onChange={(e) => setConfirmModelChange(e.target.checked)}
                className="accent-neutral-900"
              />
              <span>
                Confirm embedding model change (existing vector index will be cleared and documents must be re-indexed).
              </span>
            </label>
          )}
        </div>

        <div className="bg-white border border-neutral-200 rounded-lg p-5 space-y-4">
          <h2 className="text-sm font-semibold text-neutral-950">
            Hybrid Retrieval & Context Budget
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
            <label className="space-y-1">
              <span className="text-xs text-neutral-600">Retrieval Top-K</span>
              <input
                type="number"
                min="1"
                max="50"
                value={form.retrieval_top_k}
                onChange={(e) => setForm({ ...form, retrieval_top_k: Number(e.target.value) })}
                className="w-full px-3 py-2 border border-neutral-300 rounded-md"
              />
            </label>
            <label className="space-y-1">
              <span className="text-xs text-neutral-600">RRF Constant (k)</span>
              <input
                type="number"
                min="1"
                max="200"
                value={form.rrf_constant}
                onChange={(e) => setForm({ ...form, rrf_constant: Number(e.target.value) })}
                className="w-full px-3 py-2 border border-neutral-300 rounded-md"
              />
            </label>
            <label className="space-y-1">
              <span className="text-xs text-neutral-600">Similarity Threshold</span>
              <input
                type="number"
                step="0.05"
                min="0"
                max="1"
                value={form.similarity_threshold}
                onChange={(e) => setForm({ ...form, similarity_threshold: Number(e.target.value) })}
                className="w-full px-3 py-2 border border-neutral-300 rounded-md"
              />
            </label>
            <label className="space-y-1">
              <span className="text-xs text-neutral-600">Context Max Chunks</span>
              <input
                type="number"
                min="1"
                max="20"
                value={form.context_max_chunks}
                onChange={(e) => setForm({ ...form, context_max_chunks: Number(e.target.value) })}
                className="w-full px-3 py-2 border border-neutral-300 rounded-md"
              />
            </label>
            <label className="space-y-1">
              <span className="text-xs text-neutral-600">Context Max Chars</span>
              <input
                type="number"
                min="500"
                max="32000"
                value={form.context_max_chars}
                onChange={(e) => setForm({ ...form, context_max_chars: Number(e.target.value) })}
                className="w-full px-3 py-2 border border-neutral-300 rounded-md"
              />
            </label>
          </div>
        </div>

        <button
          type="submit"
          disabled={saving}
          className="inline-flex items-center gap-2 px-5 py-2.5 text-sm font-medium rounded-md bg-neutral-900 text-white hover:bg-neutral-800 disabled:opacity-50"
        >
          <Save className="h-4 w-4" />
          {saving ? 'Saving...' : 'Save Settings'}
        </button>
      </form>
    </div>
  );
}
