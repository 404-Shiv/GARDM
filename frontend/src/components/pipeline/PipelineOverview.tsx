import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, RefreshCw } from 'lucide-react';
import { fetchActivePipelineJobs, fetchPipelineJobs } from '../../services/api';
import type { PipelineJobRecord } from '../../types';
import { PipelineJobCard } from './PipelineJobCard';

export function PipelineOverview() {
  const [activeJobs, setActiveJobs] = useState<PipelineJobRecord[]>([]);
  const [recentJobs, setRecentJobs] = useState<PipelineJobRecord[]>([]);
  const [loading, setLoading] = useState(true);

  const loadJobs = async () => {
    try {
      const [active, recent] = await Promise.all([
        fetchActivePipelineJobs(),
        fetchPipelineJobs({ limit: 4 }),
      ]);
      setActiveJobs(active);
      setRecentJobs(recent);
    } catch {
      // Backend may be momentarily unavailable
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadJobs();
    const timer = setInterval(loadJobs, 8000);
    return () => clearInterval(timer);
  }, []);

  return (
    <section className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-semibold text-neutral-950">
            LIVE PIPELINE MONITOR
          </h2>
          <p className="text-xs text-neutral-500">
            Real-time backend execution status for document ingestion and Q&A jobs ({activeJobs.length} active)
          </p>
        </div>
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={loadJobs}
            className="inline-flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded border border-neutral-300 bg-white hover:bg-neutral-100"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
          <Link
            to="/history"
            className="text-xs text-neutral-700 hover:text-neutral-950 inline-flex items-center gap-1"
          >
            Full History <ArrowRight className="h-3 w-3" />
          </Link>
        </div>
      </div>

      {loading ? (
        <div className="bg-white border border-neutral-200 rounded-lg p-4 text-xs text-neutral-500">
          Loading pipeline monitor...
        </div>
      ) : recentJobs.length === 0 ? (
        <div className="bg-white border border-neutral-200 rounded-lg p-6 text-center text-xs text-neutral-500">
          No pipeline jobs recorded yet. Upload a PDF or ask a question to observe live execution stages.
        </div>
      ) : (
        <div className="space-y-3">
          {recentJobs.map((job) => (
            <PipelineJobCard key={job.job_id} job={job} onUpdated={loadJobs} />
          ))}
        </div>
      )}
    </section>
  );
}
