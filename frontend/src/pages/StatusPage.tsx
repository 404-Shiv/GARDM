import React, { useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { fetchSystemStatus } from '../services/api';
import type { SystemStatus } from '../types';

export function StatusPage() {
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchSystemStatus();
      setStatus(data);
    } catch {
      setError('Cannot connect to GARDM FastAPI backend.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const entries = status
    ? [
        { name: 'FastAPI Backend', data: status.backend },
        { name: 'Ollama Service', data: status.ollama },
        { name: 'Local LLM (Qwen3 4B)', data: status.llm_model },
        { name: 'BGE Embedding Model', data: status.embedding_model },
        { name: 'SQLite Database', data: status.database },
        { name: 'Vector Index', data: status.index },
        { name: 'Local Storage', data: status.storage },
      ]
    : [];

  return (
    <div className="space-y-6 max-w-4xl">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-neutral-950">
            System Status
          </h1>
          <p className="text-sm text-neutral-500 mt-1">
            Health and readiness of local inference, embedding, database, and storage services.
          </p>
        </div>
        <button
          type="button"
          onClick={load}
          disabled={loading}
          className="inline-flex items-center gap-2 px-3 py-2 text-sm rounded-md border border-neutral-300 bg-white hover:bg-neutral-100"
        >
          <RefreshCw className="h-4 w-4" />
          Refresh
        </button>
      </div>

      {error && (
        <div className="p-4 rounded-lg border border-neutral-400 bg-neutral-100 text-sm text-neutral-900">
          {error}
        </div>
      )}

      {status && status.backend.details && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          <div className="bg-white border border-neutral-200 rounded-lg p-4">
            <p className="text-xs text-neutral-500 uppercase">CPU Usage</p>
            <p className="text-xl font-semibold text-neutral-950 mt-1">
              {String(status.backend.details.cpu_percent ?? '—')}%
            </p>
          </div>
          <div className="bg-white border border-neutral-200 rounded-lg p-4">
            <p className="text-xs text-neutral-500 uppercase">RAM Usage</p>
            <p className="text-xl font-semibold text-neutral-950 mt-1">
              {String(status.backend.details.ram_percent ?? '—')}%
            </p>
            <p className="text-[11px] text-neutral-500">
              {String(status.backend.details.ram_used_mb ?? 0)} /{' '}
              {String(status.backend.details.ram_total_mb ?? 0)} MB
            </p>
          </div>
          <div className="bg-white border border-neutral-200 rounded-lg p-4">
            <p className="text-xs text-neutral-500 uppercase">Disk Free</p>
            <p className="text-xl font-semibold text-neutral-950 mt-1">
              {String(status.backend.details.disk_free_gb ?? '—')} GB
            </p>
          </div>
          <div className="bg-white border border-neutral-200 rounded-lg p-4">
            <p className="text-xs text-neutral-500 uppercase">Active / Queued Jobs</p>
            <p className="text-xl font-semibold text-neutral-950 mt-1">
              {String(status.backend.details.active_jobs ?? 0)} /{' '}
              {String(status.backend.details.queued_jobs ?? 0)}
            </p>
          </div>
        </div>
      )}

      <div className="space-y-3">
        {entries.map(({ name, data }) => (
          <div
            key={name}
            className="bg-white border border-neutral-200 rounded-lg p-4 flex items-start justify-between gap-4"
          >
            <div>
              <h2 className="text-sm font-semibold text-neutral-950">{name}</h2>
              <p className="text-xs text-neutral-600 mt-1">{data.message}</p>
            </div>
            <span
              className={`px-2.5 py-0.5 text-xs font-medium rounded border shrink-0 ${
                data.available
                  ? 'bg-neutral-900 text-white border-neutral-900'
                  : 'bg-neutral-100 text-neutral-700 border-neutral-300'
              }`}
            >
              {data.available ? 'Available' : 'Unavailable'}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
