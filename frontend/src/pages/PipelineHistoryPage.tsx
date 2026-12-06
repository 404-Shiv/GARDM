import React, { useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { PipelineJobCard } from '../components/pipeline/PipelineJobCard';
import { fetchPipelineJobs } from '../services/api';
import type { PipelineJobRecord } from '../types';

export function PipelineHistoryPage() {
  const [jobs, setJobs] = useState<PipelineJobRecord[]>([]);
  const [typeFilter, setTypeFilter] = useState<string>('all');
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      const data = await fetchPipelineJobs({
        job_type: typeFilter === 'all' ? undefined : typeFilter,
        status: statusFilter === 'all' ? undefined : statusFilter,
        limit: 100,
      });
      setJobs(data);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [typeFilter, statusFilter]);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-neutral-950">
            Execution History
          </h1>
          <p className="text-sm text-neutral-500 mt-1">
            Persistent audit log of all document ingestion and Q&A pipeline jobs.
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

      <div className="flex flex-wrap items-center gap-3 text-xs">
        <div className="flex items-center gap-1.5">
          <span className="text-neutral-500 font-medium">Type:</span>
          {[
            { id: 'all', label: 'All' },
            { id: 'ingestion', label: 'Ingestion' },
            { id: 'qa', label: 'Q&A' },
          ].map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setTypeFilter(t.id)}
              className={`px-2.5 py-1 rounded border ${
                typeFilter === t.id
                  ? 'bg-neutral-900 text-white border-neutral-900'
                  : 'bg-white text-neutral-700 border-neutral-300 hover:bg-neutral-100'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-1.5">
          <span className="text-neutral-500 font-medium">Status:</span>
          {['all', 'Verified', 'Completed', 'Running', 'Failed', 'Cancelled'].map((s) => (
            <button
              key={s}
              type="button"
              onClick={() => setStatusFilter(s)}
              className={`px-2.5 py-1 rounded border capitalize ${
                statusFilter === s
                  ? 'bg-neutral-900 text-white border-neutral-900'
                  : 'bg-white text-neutral-700 border-neutral-300 hover:bg-neutral-100'
              }`}
            >
              {s}
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <p className="text-sm text-neutral-500">Loading execution history...</p>
      ) : jobs.length === 0 ? (
        <div className="bg-white border border-neutral-200 rounded-lg p-8 text-center text-sm text-neutral-500">
          No pipeline jobs match the selected filters.
        </div>
      ) : (
        <div className="space-y-3">
          {jobs.map((job) => (
            <PipelineJobCard key={job.job_id} job={job} onUpdated={load} />
          ))}
        </div>
      )}
    </div>
  );
}
